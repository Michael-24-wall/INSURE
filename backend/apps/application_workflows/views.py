from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.files import protected_file_response
from apps.common.models import is_platform_admin
from apps.dynamic_quotation.permissions import assert_quote_owner
from apps.insurer_crm.permissions import insurer_ids_for_permission

from .categories import application_schema_catalog
from .models import ApplicationCategoryData, ApplicationDocument, ApplicationWorkflow, WorkflowStatus
from .permissions import (
    assert_application_access,
    assert_assignable_user,
    assert_insurer_action,
    assert_sensitive_document_access,
    broker_profile,
    can_view_internal_application_data,
    can_view_legacy_motor,
    can_view_sensitive_document,
)
from .serializers import (
    ApplicationDocumentRequirementSerializer,
    ApplicationDocumentSerializer,
    ApplicationDocumentSummarySerializer,
    ApplicationFormUpdateSerializer,
    ApplicationIssuanceHandoffSerializer,
    ApplicationNoteSerializer,
    ApplicationWorkflowDetailSerializer,
    ApplicationWorkflowEventSerializer,
    ApplicationWorkflowEventSummarySerializer,
    ApplicationWorkflowSerializer,
    AssignmentSerializer,
    CreateApplicationSerializer,
    DecisionSerializer,
    DocumentRequestSerializer,
    DocumentReviewSerializer,
    DocumentUploadSerializer,
    InformationSerializer,
    LegacyMotorApplicationSerializer,
    NoteSerializer,
    WorkflowStatusSerializer,
)
from .services import (
    add_note,
    assign_application,
    create_application_from_quotation,
    ensure_underwriting_case,
    expire_application,
    expire_due_workflows,
    generate_document_requirements,
    mark_ready_for_issuance,
    note_queryset_for,
    record_application_decision,
    request_documents,
    request_information,
    review_document,
    send_for_decision,
    start_underwriting_review,
    submit_application,
    submit_document,
    submit_information,
    update_application_details,
    withdraw_application,
)
from .services import legacy_motor_queryset


def document_serializer_class(user, workflow):
    if can_view_internal_application_data(user, workflow):
        return ApplicationDocumentSerializer
    return ApplicationDocumentSummarySerializer


class CreateApplicationView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CreateApplicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        quotation = serializer.validated_data["quotation"]
        assert_quote_owner(request.user, quotation)
        workflow = create_application_from_quotation(
            quotation,
            request.user,
            notes=serializer.validated_data.get("notes", ""),
            request=request,
        )
        return Response(ApplicationWorkflowSerializer(workflow).data, status=status.HTTP_201_CREATED)


class CategoryStructuresView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(application_schema_catalog())


class WorkflowStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(WorkflowStatusSerializer({}).data)


class ApplicationWorkflowViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ApplicationWorkflowSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["status", "category_code", "application__insurer", "assigned_to", "application__customer"]
    ordering_fields = ["created_at", "updated_at", "submitted_at", "last_transition_at"]
    ordering = ["-created_at"]

    def get_queryset(self):
        queryset = ApplicationWorkflow.objects.select_related(
            "application",
            "application__insurer",
            "application__product",
            "application__product__category_profile",
            "category_profile",
            "attribution",
            "assigned_to",
        ).prefetch_related("decisions", "document_requirements")
        user = self.request.user
        if is_platform_admin(user):
            return queryset
        insurer_ids = insurer_ids_for_permission(user, "applications", write=False)
        filters_by_q = queryset.filter(application__customer=user)
        if insurer_ids:
            filters_by_q = filters_by_q | queryset.filter(application__insurer_id__in=insurer_ids)
        profile = broker_profile(user)
        if profile:
            from apps.broker_network.models import InsurerBrokerAppointment
            from apps.customer_attribution.models import CustomerAttribution

            attributed = CustomerAttribution.objects.filter(
                broker=profile,
                status=CustomerAttribution.Status.ACTIVE,
                consent_granted=True,
            )
            insurers = list(attributed.values_list("insurer_id", flat=True))
            customers = list(attributed.values_list("customer_id", flat=True))
            appointed_insurers = [
                appointment.insurer_id
                for appointment in InsurerBrokerAppointment.objects.filter(
                    broker=profile,
                    status=InsurerBrokerAppointment.Status.ACTIVE,
                ).select_related("broker")
                if appointment.can_create_referrals
            ]
            filters_by_q = filters_by_q | queryset.filter(
                application__customer_id__in=customers,
                application__insurer_id__in=set(insurers) & set(appointed_insurers),
            )
        return filters_by_q.distinct()

    def get_serializer_class(self):
        if self.action in {"retrieve", "details", "submit", "decision", "issuance_handoff"}:
            return ApplicationWorkflowDetailSerializer
        return ApplicationWorkflowSerializer

    def get_object(self):
        return get_object_or_404(self.get_queryset(), pk=self.kwargs["pk"])

    @action(detail=True, methods=["get", "patch"], url_path="details")
    def details(self, request, pk=None):
        workflow = self.get_object()
        if request.method == "GET":
            category_data = getattr(workflow, "category_data", None)
            if category_data is None:
                category_data = ApplicationCategoryData.objects.create(
                    workflow=workflow,
                    schema_code=workflow.category_code,
                    schema_version=workflow.application_schema_version,
                    data={},
                )
            from .serializers import ApplicationCategoryDataSerializer

            return Response(ApplicationCategoryDataSerializer(category_data, context={"request": request}).data)
        assert_application_access(request.user, workflow, write=True, action="update_details")
        serializer = ApplicationFormUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category_data = update_application_details(workflow, serializer.validated_data["data"], request.user, request=request)
        from .serializers import ApplicationCategoryDataSerializer

        return Response(ApplicationCategoryDataSerializer(category_data, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        workflow = self.get_object()
        assert_application_access(request.user, workflow, write=True, action="submit")
        submit_application(workflow, request.user, request=request)
        return Response(self.get_serializer(workflow).data)

    @action(detail=True, methods=["get", "post"], url_path="requirements")
    def requirements(self, request, pk=None):
        workflow = self.get_object()
        if request.method == "GET":
            return Response(
                ApplicationDocumentRequirementSerializer(workflow.document_requirements.all(), many=True, context={"request": request}).data
            )
        assert_insurer_action(request.user, workflow)
        serializer = DocumentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        created = request_documents(
            workflow,
            [dict(item) for item in serializer.validated_data["items"]],
            request.user,
            due_at=serializer.validated_data.get("due_at"),
            request=request,
        )
        return Response(ApplicationDocumentRequirementSerializer(created, many=True, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="refresh-requirements")
    def refresh_requirements(self, request, pk=None):
        workflow = self.get_object()
        assert_insurer_action(request.user, workflow)
        created = generate_document_requirements(workflow, actor=request.user, request=request)
        return Response(ApplicationDocumentRequirementSerializer(created, many=True, context={"request": request}).data)

    @action(detail=True, methods=["get", "post"], url_path="documents")
    def documents(self, request, pk=None):
        workflow = self.get_object()
        if request.method == "GET":
            documents = workflow.documents.filter(is_current=True).select_related("requirement", "uploaded_by")
            if not can_view_sensitive_document(request.user, workflow):
                documents = documents.exclude(sensitivity="sensitive")
            serializer = document_serializer_class(request.user, workflow)
            return Response(serializer(documents, many=True, context={"request": request}).data)
        assert_application_access(request.user, workflow, write=True, action="upload_document")
        serializer = DocumentUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        requirement = serializer.validated_data["requirement"]
        document = submit_document(
            workflow,
            requirement,
            serializer.validated_data["file"],
            request.user,
            request=request,
        )
        serializer = document_serializer_class(request.user, workflow)
        return Response(serializer(document, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path=r"documents/(?P<document_pk>[^/.]+)/download")
    def document_download(self, request, pk=None, document_pk=None):
        workflow = self.get_object()
        document = get_object_or_404(ApplicationDocument, pk=document_pk, workflow=workflow)
        assert_sensitive_document_access(request.user, workflow, document)
        response = protected_file_response(document.file, document.original_name)
        if response is None:
            raise ValidationError("This document has no stored file")
        return response

    @action(detail=True, methods=["post"], url_path=r"documents/(?P<document_pk>[^/.]+)/review")
    def document_review(self, request, pk=None, document_pk=None):
        workflow = self.get_object()
        assert_insurer_action(request.user, workflow)
        document = get_object_or_404(ApplicationDocument, pk=document_pk, workflow=workflow)
        serializer = DocumentReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = review_document(
            workflow,
            document,
            serializer.validated_data["verified"],
            serializer.validated_data.get("note", ""),
            request.user,
            request=request,
        )
        serializer = document_serializer_class(request.user, workflow)
        return Response(serializer(document, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        workflow = self.get_object()
        serializer = AssignmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        assert_assignable_user(request.user, workflow, serializer.validated_data["user"])
        assign_application(
            workflow,
            serializer.validated_data["user"],
            request.user,
            reason=serializer.validated_data.get("reason", ""),
            request=request,
        )
        return Response(self.get_serializer(workflow).data)

    @action(detail=True, methods=["post"], url_path="start-review")
    def start_review(self, request, pk=None):
        workflow = self.get_object()
        assert_insurer_action(request.user, workflow)
        start_underwriting_review(workflow, request.user, request=request)
        return Response(self.get_serializer(workflow).data)

    @action(detail=True, methods=["post"], url_path="send-for-decision")
    def send_for_decision(self, request, pk=None):
        workflow = self.get_object()
        assert_insurer_action(request.user, workflow)
        send_for_decision(workflow, request.user, request=request)
        return Response(self.get_serializer(workflow).data)

    @action(detail=True, methods=["post"], url_path="request-information")
    def request_information(self, request, pk=None):
        workflow = self.get_object()
        assert_insurer_action(request.user, workflow)
        serializer = InformationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request_information(workflow, request.user, serializer.validated_data["reason"], request=request)
        return Response(self.get_serializer(workflow).data)

    @action(detail=True, methods=["post"], url_path="information-submitted")
    def information_submitted(self, request, pk=None):
        workflow = self.get_object()
        assert_application_access(request.user, workflow, write=True, action="update_details")
        serializer = InformationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        submit_information(
            workflow,
            request.user,
            reason=serializer.validated_data["reason"],
            request=request,
        )
        return Response(self.get_serializer(workflow).data)

    @action(detail=True, methods=["post"])
    def decision(self, request, pk=None):
        workflow = self.get_object()
        assert_insurer_action(request.user, workflow)
        serializer = DecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        record_application_decision(
            workflow,
            serializer.validated_data["outcome"],
            request.user,
            reason=serializer.validated_data.get("reason", ""),
            notes=serializer.validated_data.get("notes", ""),
            conditions=serializer.validated_data.get("conditions"),
            request=request,
        )
        return Response(self.get_serializer(workflow).data)

    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        workflow = self.get_object()
        assert_application_access(request.user, workflow, write=True, action="withdraw")
        withdraw_application(workflow, request.user, request=request)
        return Response(self.get_serializer(workflow).data)

    @action(detail=True, methods=["post"])
    def expire(self, request, pk=None):
        if not is_platform_admin(request.user):
            raise PermissionDenied("Platform administrator access is required")
        workflow = self.get_object()
        expire_application(workflow, request.user, request=request)
        return Response(self.get_serializer(workflow).data)

    @action(detail=False, methods=["post"], url_path="expire-due")
    def expire_due(self, request):
        if not is_platform_admin(request.user):
            raise PermissionDenied("Platform administrator access is required")
        return Response({"expired": expire_due_workflows(request.user, request=request)})

    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        workflow = self.get_object()
        serializer = (
            ApplicationWorkflowEventSerializer
            if can_view_internal_application_data(request.user, workflow)
            else ApplicationWorkflowEventSummarySerializer
        )
        return Response(serializer(workflow.events.all(), many=True, context={"request": request}).data)

    @action(detail=True, methods=["get", "post"])
    def notes(self, request, pk=None):
        workflow = self.get_object()
        if request.method == "GET":
            return Response(ApplicationNoteSerializer(note_queryset_for(workflow, request.user), many=True, context={"request": request}).data)
        assert_application_access(request.user, workflow, write=True, action="add_note")
        serializer = NoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        note = add_note(
            workflow,
            request.user,
            serializer.validated_data["body"],
            visibility=serializer.validated_data["visibility"],
            request=request,
        )
        return Response(ApplicationNoteSerializer(note, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="issuance-handoff")
    def issuance_handoff(self, request, pk=None):
        workflow = self.get_object()
        assert_insurer_action(request.user, workflow)
        handoff = mark_ready_for_issuance(workflow, request.user, request=request)
        return Response(ApplicationIssuanceHandoffSerializer(handoff).data)

    @action(detail=True, methods=["post"], url_path="issue-policy")
    def issue_policy(self, request, pk=None):
        from apps.policy_issuance.serializers import MultilinePolicySerializer, PolicyIssueSerializer
        from apps.policy_issuance.services import issue_policy

        workflow = self.get_object()
        assert_insurer_action(request.user, workflow)
        serializer = PolicyIssueSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        policy = issue_policy(
            workflow,
            request.user,
            serializer.validated_data["start_date"],
            serializer.validated_data["end_date"],
            provider_reference=serializer.validated_data.get("provider_reference", ""),
            request=request,
        )
        return Response(MultilinePolicySerializer(policy, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="ensure-underwriting-case")
    def ensure_underwriting_case(self, request, pk=None):
        workflow = self.get_object()
        assert_insurer_action(request.user, workflow)
        case = ensure_underwriting_case(workflow, request.user, request=request)
        return Response({"reference": case.reference, "status": case.status})


class LegacyMotorApplicationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = LegacyMotorApplicationSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ["submitted_at", "created_at"]
    ordering = ["-submitted_at"]

    def get_queryset(self):
        queryset = legacy_motor_queryset()
        user = self.request.user
        if is_platform_admin(user):
            return queryset
        insurer_ids = insurer_ids_for_permission(user, "applications", write=False)
        visible = queryset.filter(customer=user) | queryset.filter(quotation__insurer_id__in=insurer_ids)
        profile = broker_profile(user)
        if profile:
            from apps.broker_network.models import InsurerBrokerAppointment
            from apps.customer_attribution.models import CustomerAttribution

            attributed = CustomerAttribution.objects.filter(
                broker=profile,
                status=CustomerAttribution.Status.ACTIVE,
                consent_granted=True,
            )
            appointed = [
                appointment.insurer_id
                for appointment in InsurerBrokerAppointment.objects.filter(
                    broker=profile,
                    status=InsurerBrokerAppointment.Status.ACTIVE,
                ).select_related("broker")
                if appointment.can_create_referrals
            ]
            visible = visible | queryset.filter(
                customer_id__in=attributed.values_list("customer_id", flat=True),
                quotation__insurer_id__in=set(attributed.values_list("insurer_id", flat=True)) & set(appointed),
            )
        ids = [item.id for item in visible.distinct() if can_view_legacy_motor(user, item)]
        return queryset.filter(id__in=ids)
