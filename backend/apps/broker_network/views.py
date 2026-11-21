from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.services import log_action
from apps.common.files import protected_file_response
from apps.common.models import is_platform_admin, user_org_ids
from apps.customer_attribution.services import broker_referral_counts
from apps.insurance.models import Insurer
from apps.organizations.permissions import has_org_permission

from .models import BrokerApplication, BrokerDocument, BrokerProfile, InsurerBrokerAppointment
from .permissions import broker_for_user, can_access_insurer
from .serializers import (
    AppointmentActionSerializer,
    BrokerApplicationActionSerializer,
    BrokerApplicationCreateSerializer,
    BrokerApplicationSerializer,
    BrokerDocumentCreateSerializer,
    BrokerDocumentReviewSerializer,
    BrokerDocumentSerializer,
    BrokerProfileSerializer,
    BrokerProfileUpdateSerializer,
    BrokerVerificationSerializer,
    InsurerBrokerAppointmentSerializer,
    InsurerDirectorySerializer,
)
from .services import (
    approve_application,
    assert_broker_can_operate,
    assert_broker_can_refer,
    expire_appointment,
    expire_due_appointments,
    renew_appointment,
    request_application_info,
    reject_application,
    review_document,
    submit_application,
    suspend_appointment,
    verify_broker,
    withdraw_application,
    withdraw_appointment,
)


def _insurer_org_ids_for(user):
    return [org_id for org_id in user_org_ids(user) if has_org_permission(user, org_id, "brokers")]


def _assert_insurer_manager(user, insurer):
    if not can_access_insurer(user, insurer, write=True):
        raise PermissionDenied("You do not have permission to manage brokers for this insurer.")


def _assert_broker_or_insurer_manager(user, appointment):
    if appointment.broker.user_id == user.id:
        return
    _assert_insurer_manager(user, appointment.insurer)


class BrokerProfileViewSet(viewsets.ModelViewSet):
    serializer_class = BrokerProfileSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        if is_platform_admin(self.request.user):
            return BrokerProfile.objects.select_related("user", "organization")
        return BrokerProfile.objects.filter(user=self.request.user).select_related("user", "organization")

    def get_serializer_class(self):
        if self.action in {"partial_update", "update"}:
            return BrokerProfileUpdateSerializer
        return BrokerProfileSerializer

    @action(detail=False, methods=["get"], url_path="me")
    def me(self, request):
        broker = broker_for_user(request.user)
        if not broker:
            raise PermissionDenied("This account is not a broker profile.")
        return Response(BrokerProfileSerializer(broker, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="verify")
    def verify(self, request, pk=None):
        if not is_platform_admin(request.user):
            raise PermissionDenied("Only platform administrators can verify brokers.")
        broker = self.get_object()
        serializer = BrokerVerificationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        broker = verify_broker(
            broker,
            request.user,
            serializer.validated_data["verified"],
            serializer.validated_data.get("notes", ""),
        )
        return Response(BrokerProfileSerializer(broker, context={"request": request}).data)


class BrokerDocumentViewSet(viewsets.ModelViewSet):
    serializer_class = BrokerDocumentSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_fields = ["document_type", "status"]
    search_fields = ["title", "original_name"]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        if is_platform_admin(self.request.user):
            return BrokerDocument.objects.select_related("broker", "reviewed_by")
        broker = broker_for_user(self.request.user)
        if not broker:
            return BrokerDocument.objects.none()
        return BrokerDocument.objects.filter(broker=broker).select_related("broker", "reviewed_by")

    def get_serializer_class(self):
        if self.action == "create":
            return BrokerDocumentCreateSerializer
        return BrokerDocumentSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        broker = broker_for_user(request.user)
        if not broker:
            raise PermissionDenied("This account is not a broker profile.")
        uploaded = serializer.validated_data["file"]
        document = serializer.save(
            broker=broker,
            uploaded_by=request.user,
            original_name=getattr(uploaded, "name", ""),
            content_type=getattr(uploaded, "content_type", "") or "",
            size=getattr(uploaded, "size", 0) or 0,
        )
        log_action(request.user, "BROKER_DOCUMENT_UPLOADED", entity=document)
        return Response(
            BrokerDocumentSerializer(document, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    def perform_destroy(self, instance):
        log_action(self.request.user, "BROKER_DOCUMENT_DELETED", entity=instance)
        instance.delete()

    @action(detail=True, methods=["get"], url_path="download")
    def download(self, request, pk=None):
        document = self.get_object()
        response = protected_file_response(document.file, document.original_name or document.file.name)
        if response is None:
            return Response({"detail": "Document file is unavailable."}, status=status.HTTP_404_NOT_FOUND)
        return response

    @action(detail=True, methods=["post"], url_path="review")
    def review(self, request, pk=None):
        if not is_platform_admin(request.user):
            raise PermissionDenied("Only platform administrators can review broker documents.")
        document = self.get_object()
        serializer = BrokerDocumentReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = review_document(
            document,
            request.user,
            serializer.validated_data["verified"],
            serializer.validated_data.get("notes", ""),
        )
        return Response(BrokerDocumentSerializer(document, context={"request": request}).data)


class BrokerInsurerViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = InsurerDirectorySerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["organization__county"]
    search_fields = ["display_name", "organization__name"]

    def get_queryset(self):
        return Insurer.objects.filter(
            is_active=True,
            organization__status="verified",
        ).select_related("organization")

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["broker"] = broker_for_user(self.request.user)
        return context


class BrokerApplicationViewSet(viewsets.ModelViewSet):
    serializer_class = BrokerApplicationSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "insurer"]
    search_fields = ["application_number", "broker__display_name", "insurer__display_name"]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        queryset = BrokerApplication.objects.select_related(
            "broker", "insurer", "insurer__organization", "reviewed_by"
        ).prefetch_related("documents", "history")
        if is_platform_admin(self.request.user):
            return queryset
        filters = Q(broker__user=self.request.user)
        insurer_org_ids = _insurer_org_ids_for(self.request.user)
        if insurer_org_ids:
            filters |= Q(insurer__organization_id__in=insurer_org_ids)
        return queryset.filter(filters)

    def get_serializer_class(self):
        if self.action == "create":
            return BrokerApplicationCreateSerializer
        return BrokerApplicationSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["broker"] = broker_for_user(self.request.user)
        return context

    def create(self, request, *args, **kwargs):
        broker = broker_for_user(request.user)
        if not broker:
            raise PermissionDenied("This account is not a broker profile.")
        assert_broker_can_operate(broker)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = serializer.save(broker=broker)
        log_action(request.user, "BROKER_APPLICATION_CREATED", entity=application)
        return Response(
            BrokerApplicationSerializer(application, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path="submit")
    def submit(self, request, pk=None):
        application = self.get_object()
        serializer = BrokerApplicationActionSerializer(data=request.data, context={"action": "submit"})
        serializer.is_valid(raise_exception=True)
        application = submit_application(
            application, request.user, serializer.validated_data.get("notes", "")
        )
        return Response(BrokerApplicationSerializer(application, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="withdraw")
    def withdraw(self, request, pk=None):
        application = self.get_object()
        serializer = BrokerApplicationActionSerializer(data=request.data, context={"action": "withdraw"})
        serializer.is_valid(raise_exception=True)
        application = withdraw_application(
            application, request.user, serializer.validated_data.get("notes", "")
        )
        return Response(BrokerApplicationSerializer(application, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="request-info")
    def request_info(self, request, pk=None):
        application = self.get_object()
        _assert_insurer_manager(request.user, application.insurer)
        serializer = BrokerApplicationActionSerializer(
            data=request.data, context={"action": "request-info"}
        )
        serializer.is_valid(raise_exception=True)
        application = request_application_info(
            application, request.user, serializer.validated_data["notes"]
        )
        return Response(BrokerApplicationSerializer(application, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, pk=None):
        application = self.get_object()
        _assert_insurer_manager(request.user, application.insurer)
        serializer = BrokerApplicationActionSerializer(data=request.data, context={"action": "reject"})
        serializer.is_valid(raise_exception=True)
        application = reject_application(application, request.user, serializer.validated_data["notes"])
        return Response(BrokerApplicationSerializer(application, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        application = self.get_object()
        _assert_insurer_manager(request.user, application.insurer)
        serializer = BrokerApplicationActionSerializer(
            data=request.data, context={"action": "approve"}
        )
        serializer.is_valid(raise_exception=True)
        appointment = approve_application(
            application,
            request.user,
            notes=serializer.validated_data.get("notes", ""),
            expires_at=serializer.validated_data.get("expires_at"),
        )
        return Response(
            InsurerBrokerAppointmentSerializer(appointment, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"], url_path="documents")
    def documents(self, request, pk=None):
        application = self.get_object()
        documents = application.documents.select_related("broker", "reviewed_by")
        return Response(
            BrokerDocumentSerializer(documents, many=True, context={"request": request}).data
        )


class InsurerBrokerAppointmentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = InsurerBrokerAppointmentSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "insurer", "broker"]
    search_fields = ["appointment_number", "broker__display_name", "insurer__display_name"]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        expire_due_appointments()
        queryset = InsurerBrokerAppointment.objects.select_related(
            "broker", "insurer", "insurer__organization", "application", "renewal_of"
        ).prefetch_related("history")
        if is_platform_admin(self.request.user):
            return queryset
        filters = Q(broker__user=self.request.user)
        insurer_org_ids = _insurer_org_ids_for(self.request.user)
        if insurer_org_ids:
            filters |= Q(insurer__organization_id__in=insurer_org_ids)
        return queryset.filter(filters)

    @action(detail=True, methods=["post"], url_path="suspend")
    def suspend(self, request, pk=None):
        appointment = self.get_object()
        _assert_insurer_manager(request.user, appointment.insurer)
        serializer = AppointmentActionSerializer(data=request.data, context={"action": "suspend"})
        serializer.is_valid(raise_exception=True)
        appointment = suspend_appointment(appointment, request.user, serializer.validated_data["reason"])
        return Response(self.get_serializer(appointment).data)

    @action(detail=True, methods=["post"], url_path="expire")
    def expire(self, request, pk=None):
        appointment = self.get_object()
        _assert_insurer_manager(request.user, appointment.insurer)
        serializer = AppointmentActionSerializer(data=request.data, context={"action": "expire"})
        serializer.is_valid(raise_exception=True)
        appointment = expire_appointment(
            appointment, request.user, serializer.validated_data.get("notes", "Expired by insurer")
        )
        return Response(self.get_serializer(appointment).data)

    @action(detail=True, methods=["post"], url_path="withdraw")
    def withdraw(self, request, pk=None):
        appointment = self.get_object()
        _assert_broker_or_insurer_manager(request.user, appointment)
        serializer = AppointmentActionSerializer(data=request.data, context={"action": "withdraw"})
        serializer.is_valid(raise_exception=True)
        appointment = withdraw_appointment(
            appointment, request.user, serializer.validated_data.get("notes", "")
        )
        return Response(self.get_serializer(appointment).data)

    @action(detail=True, methods=["post"], url_path="renew")
    def renew(self, request, pk=None):
        appointment = self.get_object()
        _assert_broker_or_insurer_manager(request.user, appointment)
        serializer = AppointmentActionSerializer(data=request.data, context={"action": "renew"})
        serializer.is_valid(raise_exception=True)
        renewal = renew_appointment(
            appointment,
            request.user,
            serializer.validated_data["expires_at"],
            serializer.validated_data.get("notes", ""),
        )
        return Response(self.get_serializer(renewal).data, status=status.HTTP_201_CREATED)


class BrokerDashboardView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        broker = broker_for_user(request.user)
        if broker:
            expire_due_appointments()
            appointments = list(
                broker.appointments.select_related("insurer", "insurer__organization").prefetch_related("history")
            )
            applications = broker.applications.select_related("insurer")
            documents = broker.documents.all()
            active = [appointment for appointment in appointments if appointment.can_create_referrals]
            return Response(
                {
                    "role": "broker",
                    "broker": {
                        "id": str(broker.id),
                        "broker_number": broker.broker_number,
                        "display_name": broker.display_name,
                        "status": broker.status,
                    },
                    "can_operate": broker.can_operate,
                    "can_create_referrals": bool(active),
                    "counts": {
                        "applications": applications.count(),
                        "pending_applications": applications.filter(
                            status__in=[
                                BrokerApplication.Status.SUBMITTED,
                                BrokerApplication.Status.MORE_INFO,
                            ]
                        ).count(),
                        "appointments": len(appointments),
                        "active_appointments": len(active),
                        "documents": documents.count(),
                        "verified_documents": documents.filter(
                            status=BrokerDocument.Status.VERIFIED
                        ).count(),
                        **broker_referral_counts(broker),
                    },
                    "active_insurers": [
                        {
                            "id": str(appointment.insurer_id),
                            "name": appointment.insurer.display_name,
                            "appointment_number": appointment.appointment_number,
                        }
                        for appointment in active
                    ],
                }
            )

        insurer_org_ids = _insurer_org_ids_for(request.user)
        if insurer_org_ids:
            insurers = Insurer.objects.filter(organization_id__in=insurer_org_ids)
            insurer_ids = list(insurers.values_list("id", flat=True))
            applications = BrokerApplication.objects.filter(insurer_id__in=insurer_ids)
            appointments = InsurerBrokerAppointment.objects.filter(insurer_id__in=insurer_ids)
            return Response(
                {
                    "role": "insurer",
                    "counts": {
                        "pending_applications": applications.filter(
                            status__in=[
                                BrokerApplication.Status.SUBMITTED,
                                BrokerApplication.Status.MORE_INFO,
                            ]
                        ).count(),
                        "approved_applications": applications.filter(
                            status=BrokerApplication.Status.APPROVED
                        ).count(),
                        "active_appointments": appointments.filter(
                            status=InsurerBrokerAppointment.Status.ACTIVE
                        ).count(),
                        "brokers": appointments.values("broker_id").distinct().count(),
                    },
                }
            )

        if is_platform_admin(request.user):
            return Response(
                {
                    "role": "platform",
                    "counts": {
                        "pending_brokers": BrokerProfile.objects.filter(
                            status=BrokerProfile.Status.PENDING
                        ).count(),
                        "pending_documents": BrokerDocument.objects.filter(
                            status=BrokerDocument.Status.PENDING
                        ).count(),
                        "pending_applications": BrokerApplication.objects.filter(
                            status=BrokerApplication.Status.SUBMITTED
                        ).count(),
                        "active_appointments": InsurerBrokerAppointment.objects.filter(
                            status=InsurerBrokerAppointment.Status.ACTIVE
                        ).count(),
                    },
                }
            )

        return Response({"role": "none", "counts": {}})


class BrokerReferralEligibilityView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        broker = broker_for_user(request.user)
        if not broker:
            raise PermissionDenied("This account is not a broker profile.")
        assert_broker_can_refer(broker)
        expire_due_appointments()
        appointments = broker.appointments.filter(
            status=InsurerBrokerAppointment.Status.ACTIVE
        ).select_related("insurer")
        return Response(
            {
                "eligible": True,
                "appointments": [
                    {
                        "id": str(appointment.id),
                        "appointment_number": appointment.appointment_number,
                        "insurer": appointment.insurer.display_name,
                    }
                    for appointment in appointments
                    if appointment.can_create_referrals
                ],
            }
        )
