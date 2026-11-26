from django.conf import settings
from django.core.cache import cache
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.audit.services import log_action
from apps.common.models import is_platform_admin, user_org_ids
from apps.common.permissions import IsCustomer, IsPlatformAdmin
from apps.organizations.models import Organization

from .adapters import safe_test
from .kra_auth import KraAuthenticationError, KraAuthService, KraInvalidResponse, KraNotConfigured, KraUnavailable
from .kra_pin import KraPinFormatError, KraPinService
from .kra_pin_by_id import KraByIdFormatError, KraPinByIdService
from .models import Integration, IntegrationLog, KraPinByIdLookup, KraPinVerification, WebhookEvent
from .serializers import (
    IntegrationLogSerializer,
    IntegrationSerializer,
    KraPinByIdLookupResultSerializer,
    KraPinByIdLookupSerializer,
    KraPinVerificationResultSerializer,
    KraPinVerifySerializer,
    KraVerifyIdentitySerializer,
    WebhookEventSerializer,
)
from .services import (
    kra_identity_response,
    record_kra_identity_verification,
    verify_kra_identity,
)


class KraThrottle(UserRateThrottle):
    scope = "kra"


class IntegrationViewSet(viewsets.ModelViewSet):
    serializer_class = IntegrationSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["provider_type", "status", "is_enabled", "organization"]
    search_fields = ["name", "base_url", "organization__name"]

    def get_queryset(self):
        if self.request.user.role not in {
            User.Role.PROVIDER_ADMIN,
            User.Role.PROVIDER_STAFF,
            User.Role.ADMIN,
            User.Role.SUPER_ADMIN,
        }:
            raise PermissionDenied("Only provider staff can access integrations.")
        qs = Integration.objects.select_related("organization")
        if is_platform_admin(self.request.user):
            return qs
        return qs.filter(organization_id__in=user_org_ids(self.request.user))

    def _assert_manager(self, organization):
        if is_platform_admin(self.request.user):
            return
        if self.request.user.role != User.Role.PROVIDER_ADMIN:
            raise PermissionDenied("Only provider administrators can manage integrations.")
        if organization.id not in user_org_ids(self.request.user):
            raise PermissionDenied("Not allowed for this organization.")

    def perform_create(self, serializer):
        self._assert_manager(serializer.validated_data["organization"])
        org = serializer.validated_data["organization"]
        if org.organization_type != Organization.Type.INSURER:
            raise ValidationError({"organization": "Integrations are only available for insurer organizations."})
        integration = serializer.save()
        log_action(self.request.user, "integration.created", integration)

    def perform_update(self, serializer):
        self._assert_manager(serializer.instance.organization)
        integration = serializer.save()
        log_action(self.request.user, "integration.updated", integration)

    def perform_destroy(self, instance):
        self._assert_manager(instance.organization)
        log_action(self.request.user, "integration.deleted", instance)
        instance.delete()

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        integration = self.get_object()
        self._assert_manager(integration.organization)
        ok, result = safe_test(integration)
        log_action(request.user, "integration.tested", integration, changes={"ok": ok})
        return Response(
            {"success": ok, "result": result, "status": integration.status},
            status=200 if ok else 400,
        )

    @action(detail=True, methods=["get"], url_path="logs")
    def logs(self, request, pk=None):
        integration = self.get_object()
        qs = integration.logs.all()[:200]
        return Response(IntegrationLogSerializer(qs, many=True).data)


class WebhookEventViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = WebhookEventSerializer
    permission_classes = [IsPlatformAdmin]
    queryset = WebhookEvent.objects.all().order_by("-created_at")
    filterset_fields = ["provider", "processed", "signature_valid"]


class KraTestAuthView(APIView):
    permission_classes = [IsPlatformAdmin]
    throttle_classes = [KraThrottle]

    def post(self, request):
        try:
            result = KraAuthService().test_authentication()
        except KraNotConfigured:
            log_action(request.user, "kra.auth_failed", entity_type="KraAuth", entity_id="sandbox")
            return Response(
                {"success": False, "detail": "KRA authentication is not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except KraAuthenticationError:
            log_action(request.user, "kra.auth_failed", entity_type="KraAuth", entity_id="sandbox")
            return Response(
                {"success": False, "detail": "KRA authentication failed."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        except KraInvalidResponse:
            log_action(request.user, "kra.auth_failed", entity_type="KraAuth", entity_id="sandbox")
            return Response(
                {"success": False, "detail": "KRA returned an invalid authentication response."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        except KraUnavailable:
            log_action(request.user, "kra.auth_failed", entity_type="KraAuth", entity_id="sandbox")
            return Response(
                {"success": False, "detail": "KRA service is temporarily unavailable."},
                status=status.HTTP_504_GATEWAY_TIMEOUT,
            )
        log_action(
            request.user,
            "kra.auth_tested",
            entity_type="KraAuth",
            entity_id="sandbox",
            changes={"expires_in": result["expires_in"]},
        )
        return Response(result)


class KraPinVerifyView(APIView):
    permission_classes = [IsAuthenticated, IsCustomer]
    throttle_classes = [KraThrottle]

    def post(self, request):
        serializer = KraPinVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pin = serializer.validated_data["kra_pin"]
        purpose = serializer.validated_data["purpose"]
        service = KraPinService()
        fingerprint = service.pin_fingerprint(pin)
        lock_key = f"gavaconnect:verify:{request.user.pk}:{fingerprint}"
        lock_timeout = max(5, int(getattr(settings, "GAVACONNECT_VERIFY_LOCK_TIMEOUT_SECONDS", 30)))
        if not cache.add(lock_key, "1", lock_timeout):
            return Response(
                {"detail": "A verification for this PIN is already in progress."},
                status=status.HTTP_409_CONFLICT,
            )

        log_action(
            request.user,
            "kra.pin_check_consented",
            entity_type="KraPinVerification",
            entity_id="pending",
            changes={
                "purpose": purpose,
                "consent": True,
                "pin_fingerprint": fingerprint,
            },
        )

        try:
            result = service.verify(pin)
            record = self._record(request, fingerprint, purpose, result)
            payload = KraPinVerificationResultSerializer(result).data
            payload["verification_id"] = str(record.pk)
            return Response(payload)
        except KraPinFormatError as exc:
            self._record(request, fingerprint, purpose, {"status": "error", "response_code": ""})
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except KraNotConfigured:
            self._record(request, fingerprint, purpose, {"status": "unavailable", "response_code": ""})
            return Response(
                {"detail": "KRA PIN verification is not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except KraAuthenticationError:
            self._record(request, fingerprint, purpose, {"status": "error", "response_code": ""})
            return Response(
                {"detail": "KRA authentication failed."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        except KraUnavailable:
            self._record(request, fingerprint, purpose, {"status": "unavailable", "response_code": ""})
            return Response(
                {"detail": "KRA service is temporarily unavailable."},
                status=status.HTTP_504_GATEWAY_TIMEOUT,
            )
        except KraInvalidResponse:
            self._record(request, fingerprint, purpose, {"status": "error", "response_code": ""})
            return Response(
                {"detail": "KRA returned an unexpected response."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        finally:
            cache.delete(lock_key)

    def _record(self, request, fingerprint, purpose, result):
        record = KraPinVerification.objects.create(
            user=request.user,
            purpose=purpose,
            pin_fingerprint=fingerprint,
            status=result.get("status", "error"),
            response_code=result.get("response_code", ""),
            pin_status=result.get("pin_status", ""),
            taxpayer_type=result.get("taxpayer_type", ""),
            transaction_id=result.get("transaction_id", ""),
        )
        log_action(
            request.user,
            "kra.pin_checked",
            record,
            changes={
                "status": record.status,
                "response_code": record.response_code,
                "purpose": purpose,
                "pin_fingerprint": fingerprint,
            },
        )
        return record


class KraPinByIdLookupView(APIView):
    permission_classes = [IsAuthenticated, IsCustomer]
    throttle_classes = [KraThrottle]

    def post(self, request):
        serializer = KraPinByIdLookupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        taxpayer_type = serializer.validated_data["taxpayer_type"]
        taxpayer_id = serializer.validated_data["taxpayer_id"]
        purpose = serializer.validated_data["purpose"]
        consent = serializer.validated_data["consent"]
        service = KraPinByIdService()
        fingerprint = service.identity_fingerprint(taxpayer_type, taxpayer_id)
        lock_key = f"gavaconnect:lookup-by-id:{request.user.pk}:{fingerprint}"
        lock_timeout = max(5, int(getattr(settings, "GAVACONNECT_VERIFY_LOCK_TIMEOUT_SECONDS", 30)))
        if not cache.add(lock_key, "1", lock_timeout):
            return Response(
                {"detail": "A lookup for this identity is already in progress."},
                status=status.HTTP_409_CONFLICT,
            )

        try:
            result = service.lookup(taxpayer_type, taxpayer_id)
            record = self._record(request, fingerprint, purpose, consent, result)
            payload = KraPinByIdLookupResultSerializer(result).data
            payload["verification_id"] = str(record.pk)
            return Response(payload)
        except KraByIdFormatError as exc:
            self._record(request, fingerprint, purpose, consent, {"status": "error", "response_code": ""})
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except KraNotConfigured:
            self._record(request, fingerprint, purpose, consent, {"status": "unavailable", "response_code": ""})
            return Response(
                {"detail": "KRA PIN lookup by ID is not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except KraAuthenticationError:
            self._record(request, fingerprint, purpose, consent, {"status": "error", "response_code": ""})
            return Response(
                {"detail": "KRA authentication failed."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        except KraUnavailable:
            self._record(request, fingerprint, purpose, consent, {"status": "unavailable", "response_code": ""})
            return Response(
                {"detail": "KRA service is temporarily unavailable."},
                status=status.HTTP_504_GATEWAY_TIMEOUT,
            )
        except KraInvalidResponse:
            self._record(request, fingerprint, purpose, consent, {"status": "error", "response_code": ""})
            return Response(
                {"detail": "KRA returned an unexpected response."},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        finally:
            cache.delete(lock_key)

    def _record(self, request, fingerprint, purpose, consent, result):
        record = KraPinByIdLookup.objects.create(
            user=request.user,
            purpose=purpose,
            consent=consent,
            identity_fingerprint=fingerprint,
            status=result.get("status", "error"),
            response_code=result.get("response_code", ""),
            taxpayer_type=result.get("taxpayer_type", ""),
            request_id=result.get("request_id", ""),
        )
        log_action(
            request.user,
            "kra.pin_lookup_by_id",
            record,
            changes={
                "status": record.status,
                "response_code": record.response_code,
                "purpose": purpose,
                "consent": consent,
                "identity_fingerprint": fingerprint,
            },
        )
        return record


class KraVerifyIdentityView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [KraThrottle]

    def post(self, request):
        serializer = KraVerifyIdentitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = verify_kra_identity(
            kra_pin=serializer.validated_data.get("kra_pin"),
            national_id=serializer.validated_data.get("national_id"),
            taxpayer_type=serializer.validated_data.get("taxpayer_type"),
        )
        record_kra_identity_verification(
            request.user,
            result,
            purpose="post_registration",
        )
        return Response(kra_identity_response(result), status=status.HTTP_200_OK)
