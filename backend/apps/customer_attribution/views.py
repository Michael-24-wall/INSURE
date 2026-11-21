from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.audit.services import log_action
from apps.broker_network.permissions import broker_for_user
from apps.common.models import is_platform_admin, user_org_ids
from apps.common.permissions import IsPlatformAdmin
from apps.insurance.models import Insurer
from apps.notifications.services import notify, notify_many
from apps.organizations.permissions import has_org_permission

from .models import (
    AttributionChangeRequest,
    BrokerReferralCode,
    CustomerAttribution,
    CustomerReferral,
    ReferralValidationAttempt,
    WorkflowAttribution,
)
from .serializers import (
    AdminCustomerReferralSerializer,
    AttributionChangeRequestCreateSerializer,
    AttributionChangeRequestSerializer,
    BrokerReferralCodeCreateSerializer,
    BrokerReferralCodeSerializer,
    ChangeRequestReviewSerializer,
    CustomerAttributionSerializer,
    CustomerReferralSerializer,
    PublicReferralSerializer,
    ReferralValidationAttemptSerializer,
    WorkflowAttributionSerializer,
)
from .services import (
    GENERIC_REFERRAL_ERROR,
    create_broker_referral_code,
    create_pending_referral_for_change,
    review_change_request,
    rotate_referral_code,
    set_referral_code_status,
    validate_referral_code,
    withdraw_change_request,
)
from .throttling import ReferralAnonThrottle, ReferralUserThrottle


class PublicReferralDetailView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ReferralAnonThrottle, ReferralUserThrottle]

    def get(self, request, code):
        insurer = request.query_params.get("insurer")
        try:
            referral_code, _ = validate_referral_code(
                code,
                insurer=insurer,
                request=request,
                endpoint="public-referral-lookup",
            )
        except (ValidationError, PermissionDenied):
            raise NotFound(GENERIC_REFERRAL_ERROR)

        return Response(
            PublicReferralSerializer(
                {
                    "broker_name": referral_code.broker.display_name,
                    "insurer_name": referral_code.insurer.display_name,
                    "label": referral_code.label,
                    "expires_at": referral_code.expires_at,
                }
            ).data
        )


class BrokerReferralCodeViewSet(viewsets.ModelViewSet):
    serializer_class = BrokerReferralCodeSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ["status", "insurer", "broker"]
    search_fields = ["code", "reference", "label"]

    def get_queryset(self):
        broker = broker_for_user(self.request.user)
        if not broker:
            return BrokerReferralCode.objects.none()
        return BrokerReferralCode.objects.filter(broker=broker).select_related("broker", "insurer")

    def get_serializer_class(self):
        if self.action == "create":
            return BrokerReferralCodeCreateSerializer
        return BrokerReferralCodeSerializer

    def create(self, request, *args, **kwargs):
        broker = broker_for_user(request.user)
        if not broker:
            raise PermissionDenied("This account is not a broker profile.")
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        code = create_broker_referral_code(
            broker,
            serializer.validated_data["insurer"],
            request.user,
            serializer.validated_data.get("label", ""),
            serializer.validated_data.get("expires_at"),
        )
        return Response(
            BrokerReferralCodeSerializer(code, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path="rotate")
    def rotate(self, request, pk=None):
        code = self.get_object()
        rotated = rotate_referral_code(code, request.user)
        return Response(BrokerReferralCodeSerializer(rotated, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="disable")
    def disable(self, request, pk=None):
        code = self.get_object()
        disabled = set_referral_code_status(code, BrokerReferralCode.Status.DISABLED, request.user)
        return Response(BrokerReferralCodeSerializer(disabled, context={"request": request}).data)


class BrokerCustomerReferralViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CustomerReferralSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "insurer", "source"]
    search_fields = ["reference", "customer__first_name", "customer__last_name"]

    def get_queryset(self):
        broker = broker_for_user(self.request.user)
        if not broker:
            return CustomerReferral.objects.none()
        return CustomerReferral.objects.filter(broker=broker).select_related(
            "broker", "insurer", "customer", "appointment"
        ).prefetch_related("workflow_attributions")


class CustomerAttributionView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != User.Role.CUSTOMER:
            raise PermissionDenied("This endpoint is available to customers only.")
        rows = CustomerAttribution.objects.filter(customer=request.user).select_related(
            "broker", "insurer", "referral"
        ).prefetch_related("history")
        return Response(CustomerAttributionSerializer(rows, many=True, context={"request": request}).data)


class AttributionChangeRequestViewSet(viewsets.ModelViewSet):
    serializer_class = AttributionChangeRequestSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = AttributionChangeRequest.objects.select_related(
            "customer", "attribution", "attribution__broker", "new_referral", "new_referral__broker", "reviewed_by"
        )
        if is_platform_admin(self.request.user):
            return queryset
        if self.request.user.role != User.Role.CUSTOMER:
            return AttributionChangeRequest.objects.none()
        return queryset.filter(customer=self.request.user)

    def get_serializer_class(self):
        if self.action == "create":
            return AttributionChangeRequestCreateSerializer
        return AttributionChangeRequestSerializer

    def create(self, request, *args, **kwargs):
        if request.user.role != User.Role.CUSTOMER:
            raise PermissionDenied("Only customers can submit attribution change requests.")
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        attribution = data["attribution"]
        if attribution.customer_id != request.user.id:
            raise PermissionDenied("This attribution does not belong to you.")

        new_referral = None
        if data["action"] == AttributionChangeRequest.Action.REPLACE:
            new_referral = create_pending_referral_for_change(
                request.user,
                data["referral_code"],
                request=request,
            )
            if new_referral.insurer_id != attribution.insurer_id:
                raise ValidationError({"referral_code": "The replacement broker must cover the same insurer."})

        change_request = AttributionChangeRequest.objects.create(
            customer=request.user,
            attribution=attribution,
            requested_by=request.user,
            action=data["action"],
            reason=data.get("reason", ""),
            new_referral=new_referral,
            customer_confirmed=True,
            customer_confirmed_at=timezone.now(),
            customer_confirmation_method="authenticated_dashboard",
        )
        log_action(request.user, "CUSTOMER_ATTRIBUTION_CHANGE_REQUESTED", entity=change_request)
        notify(
            request.user,
            "Attribution change request submitted",
            f"Request {change_request.reference} is awaiting authorized review.",
            "account",
            "/app",
        )
        notify_many(
            User.objects.filter(role__in=[User.Role.ADMIN, User.Role.SUPER_ADMIN], is_active=True),
            "Broker attribution change request",
            f"{request.user.full_name} submitted {change_request.reference} for review.",
            "system",
            "/admin/attribution",
        )
        return Response(
            AttributionChangeRequestSerializer(change_request, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        if not is_platform_admin(request.user):
            raise PermissionDenied("Only platform administrators can review attribution changes.")
        change_request = self.get_object()
        serializer = ChangeRequestReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        change_request = review_change_request(
            change_request,
            request.user,
            True,
            serializer.validated_data.get("notes", ""),
        )
        return Response(
            AttributionChangeRequestSerializer(change_request, context={"request": request}).data
        )

    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, pk=None):
        if not is_platform_admin(request.user):
            raise PermissionDenied("Only platform administrators can review attribution changes.")
        change_request = self.get_object()
        serializer = ChangeRequestReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        change_request = review_change_request(
            change_request,
            request.user,
            False,
            serializer.validated_data.get("notes", ""),
        )
        return Response(
            AttributionChangeRequestSerializer(change_request, context={"request": request}).data
        )

    @action(detail=True, methods=["post"], url_path="withdraw")
    def withdraw(self, request, pk=None):
        change_request = self.get_object()
        withdrawn = withdraw_change_request(change_request, request.user)
        return Response(
            AttributionChangeRequestSerializer(withdrawn, context={"request": request}).data
        )


def _insurer_ids_for_permission(user, permission):
    if is_platform_admin(user):
        return list(Insurer.objects.values_list("id", flat=True))
    org_ids = [org_id for org_id in user_org_ids(user) if has_org_permission(user, org_id, permission)]
    return list(Insurer.objects.filter(organization_id__in=org_ids).values_list("id", flat=True))


class WorkflowAttributionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = WorkflowAttributionSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["source", "insurer", "customer", "broker"]
    search_fields = [
        "customer__email",
        "customer__first_name",
        "customer__last_name",
        "quotation_request__request_number",
        "application__application_number",
    ]

    def get_queryset(self):
        queryset = WorkflowAttribution.objects.select_related(
            "customer",
            "insurer",
            "broker",
            "referral",
            "attribution",
            "quotation_request",
            "application",
        )
        user = self.request.user
        if is_platform_admin(user):
            return queryset
        if user.role == User.Role.CUSTOMER:
            return queryset.filter(customer=user)
        broker = broker_for_user(user)
        if broker:
            return queryset.filter(broker=broker)
        if user.role in {User.Role.PROVIDER_ADMIN, User.Role.PROVIDER_STAFF}:
            return queryset.filter(insurer_id__in=_insurer_ids_for_permission(user, "applications"))
        return WorkflowAttribution.objects.none()


class AdminCustomerReferralViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AdminCustomerReferralSerializer
    permission_classes = [IsPlatformAdmin]
    filterset_fields = ["status", "source", "insurer", "broker"]
    search_fields = ["reference", "customer__email", "broker__display_name"]

    def get_queryset(self):
        return CustomerReferral.objects.select_related(
            "broker", "insurer", "customer", "appointment", "code"
        ).prefetch_related("workflow_attributions")


class AdminAttributionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CustomerAttributionSerializer
    permission_classes = [IsPlatformAdmin]
    filterset_fields = ["status", "source", "insurer", "broker"]
    search_fields = ["reference", "customer__email", "broker__display_name"]

    def get_queryset(self):
        return CustomerAttribution.objects.select_related(
            "customer", "broker", "insurer", "referral"
        ).prefetch_related("history")


class AdminChangeRequestViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AttributionChangeRequestSerializer
    permission_classes = [IsPlatformAdmin]
    filterset_fields = ["status", "action"]
    search_fields = ["reference", "customer__email"]

    def get_queryset(self):
        return AttributionChangeRequest.objects.select_related(
            "customer", "attribution", "attribution__broker", "new_referral", "reviewed_by"
        )


class AdminValidationAttemptViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ReferralValidationAttemptSerializer
    permission_classes = [IsPlatformAdmin]
    filterset_fields = ["reason", "endpoint"]
    search_fields = ["code_fingerprint"]

    def get_queryset(self):
        return ReferralValidationAttempt.objects.all()
