from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.audit.services import log_action
from apps.common.models import is_platform_admin
from apps.insurance.models import Application, Insurer
from apps.notifications.services import notify
from apps.organizations.models import Membership

from .models import (
    ApplicationDocumentRequest,
    CommunicationEvent,
    CustomerNote,
)
from .permissions import (
    ASSIGNABLE_ROLES,
    assert_can_manage_assignments,
    can_assign_to,
    can_manage_assignments,
    can_manage_notes,
    insurer_ids_for_permission,
    is_manager,
)
from .serializers import (
    ApplicationAssignmentHistorySerializer,
    ApplicationCRMDetailSerializer,
    ApplicationCRMListSerializer,
    ApplicationDocumentRequestUpdateSerializer,
    ApplicationStatusHistorySerializer,
    AssignApplicationSerializer,
    CommunicationEventSerializer,
    CreateDocumentRequestSerializer,
    CustomerDocumentRequestSerializer,
    CustomerJourneySerializer,
    CustomerNoteSerializer,
    DocumentRequestSerializer,
    EscalateApplicationSerializer,
    SubmitCustomerDocumentSerializer,
    TransitionApplicationSerializer,
    UnassignApplicationSerializer,
    UserBriefSerializer,
)
from .services import (
    ALLOWED_TRANSITIONS,
    application_insurer,
    assign_application,
    escalate_application,
    record_customer_communication,
    record_status_change,
    request_document,
    transition_application,
    unassign_application,
    update_document_request,
)


def accessible_insurers(user, write=False):
    return Insurer.objects.filter(
        id__in=insurer_ids_for_permission(user, "applications", write=write)
    )


def requested_insurer(request, write=False):
    insurers = accessible_insurers(request.user, write=write)
    insurer_id = request.query_params.get("insurer_id") or (
        request.data.get("insurer_id") if hasattr(request, "data") else None
    )
    if not insurer_id:
        return None, insurers
    try:
        insurer = insurers.get(pk=insurer_id)
    except (Insurer.DoesNotExist, ValueError, ValidationError):
        raise PermissionDenied("You are not authorized for this insurer.")
    return insurer, insurers.filter(pk=insurer.pk)


def application_queryset(user, write=False):
    return (
        Application.objects.filter(
            quotation__insurer_id__in=insurer_ids_for_permission(user, "applications", write=write)
        )
        .select_related(
            "customer",
            "quotation__insurer",
            "quotation__product",
            "crm_assignment__assigned_to",
        )
        .prefetch_related(
            "crm_status_history__actor",
            "assignment_history__from_assignee",
            "assignment_history__to_assignee",
            "assignment_history__actor",
            "communication_events__actor",
            "document_requests",
            "customer_notes__author",
        )
    )


class ApplicationCRMViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ApplicationCRMListSerializer

    def get_queryset(self):
        queryset = application_queryset(self.request.user)
        insurer, _ = requested_insurer(self.request)
        if insurer:
            queryset = queryset.filter(quotation__insurer=insurer)
        status_value = self.request.query_params.get("status")
        if status_value:
            queryset = queryset.filter(status=status_value)
        assignee = self.request.query_params.get("assigned_to")
        if assignee:
            queryset = queryset.filter(crm_assignment__assigned_to_id=assignee)
        if self.request.query_params.get("unassigned") in {"1", "true", "True"}:
            queryset = queryset.filter(
                Q(crm_assignment__isnull=True) | Q(crm_assignment__assigned_to__isnull=True)
            )
        if self.request.query_params.get("mine") in {"1", "true", "True"}:
            queryset = queryset.filter(crm_assignment__assigned_to=self.request.user)
        if self.request.query_params.get("include_draft") not in {"1", "true", "True"}:
            queryset = queryset.exclude(status=Application.Status.DRAFT)
        customer = self.request.query_params.get("customer")
        if customer:
            queryset = queryset.filter(customer_id=customer)
        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(
                Q(application_number__icontains=search)
                | Q(customer__email__icontains=search)
                | Q(customer__first_name__icontains=search)
                | Q(customer__last_name__icontains=search)
            )
        ordering = self.request.query_params.get("ordering", "-submitted_at")
        allowed_ordering = {
            "submitted_at",
            "-submitted_at",
            "created_at",
            "-created_at",
            "updated_at",
            "-updated_at",
        }
        return queryset.order_by(ordering if ordering in allowed_ordering else "-submitted_at")

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ApplicationCRMDetailSerializer
        return ApplicationCRMListSerializer

    def get_object(self):
        return get_object_or_404(self.get_queryset(), pk=self.kwargs["pk"])

    @action(detail=True, methods=["post"], url_path="assign")
    def assign(self, request, pk=None):
        application = self.get_object()
        serializer = AssignApplicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        assignee = get_object_or_404(User, pk=serializer.validated_data["user_id"])
        assignment = assign_application(
            application, assignee, request.user, serializer.validated_data["reason"]
        )
        return Response(
            {
                "detail": "Application assigned.",
                "assignment": {"id": str(assignment.id), "assigned_to": assignee.email},
            }
        )

    @action(detail=True, methods=["post"], url_path="unassign")
    def unassign(self, request, pk=None):
        application = self.get_object()
        serializer = UnassignApplicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        unassign_application(application, request.user, serializer.validated_data["reason"])
        return Response({"detail": "Application unassigned."})

    @action(detail=True, methods=["post"], url_path="transition")
    def transition(self, request, pk=None):
        application = self.get_object()
        serializer = TransitionApplicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = transition_application(
            application,
            serializer.validated_data["status"],
            request.user,
            serializer.validated_data["reason"],
        )
        return Response(ApplicationCRMDetailSerializer(application, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="escalate")
    def escalate(self, request, pk=None):
        application = self.get_object()
        serializer = EscalateApplicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target = None
        if serializer.validated_data.get("user_id"):
            target = get_object_or_404(User, pk=serializer.validated_data["user_id"])
        assignment = escalate_application(
            application, request.user, serializer.validated_data["reason"], target
        )
        return Response({"detail": "Application escalated.", "assignee": assignment.assigned_to_id})

    @action(detail=True, methods=["get"], url_path="history")
    def history(self, request, pk=None):
        application = self.get_object()
        return Response(
            {
                "status_history": ApplicationStatusHistorySerializer(
                    application.crm_status_history.all(), many=True
                ).data,
                "assignment_history": ApplicationAssignmentHistorySerializer(
                    application.assignment_history.all(), many=True
                ).data,
            }
        )

    @action(detail=True, methods=["get", "post"], url_path="notes")
    def notes(self, request, pk=None):
        application = self.get_object()
        insurer = application_insurer(application)
        if not can_manage_notes(request.user, insurer):
            raise PermissionDenied("You are not authorized for these notes.")
        if request.method == "GET":
            notes = application.customer_notes.select_related("author").all()
            return Response(CustomerNoteSerializer(notes, many=True).data)
        serializer = CustomerNoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        note = serializer.save(
            insurer=insurer,
            customer=application.customer,
            application=application,
            author=request.user,
        )
        log_action(request.user, "crm.note.created", note, changes={"application": str(application.pk)})
        return Response(CustomerNoteSerializer(note).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get", "post"], url_path="document-requests")
    def document_requests(self, request, pk=None):
        application = self.get_object()
        insurer = application_insurer(application)
        if request.method == "GET":
            documents = application.document_requests.select_related("requested_by").all()
            return Response(DocumentRequestSerializer(documents, many=True).data)
        serializer = CreateDocumentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = request_document(
            application,
            serializer.validated_data["name"],
            serializer.validated_data["description"],
            serializer.validated_data.get("due_at"),
            request.user,
        )
        return Response(DocumentRequestSerializer(document).data, status=status.HTTP_201_CREATED)


class ApplicationDocumentRequestViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DocumentRequestSerializer

    def get_queryset(self):
        return (
            ApplicationDocumentRequest.objects.filter(
                insurer_id__in=insurer_ids_for_permission(self.request.user, "applications")
            )
            .select_related("requested_by", "application", "customer")
            .order_by("-created_at")
        )

    @action(detail=True, methods=["post"], url_path="status")
    def update_status(self, request, pk=None):
        document = self.get_object()
        serializer = ApplicationDocumentRequestUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = update_document_request(
            document,
            serializer.validated_data["status"],
            request.user,
            serializer.validated_data["reference"],
            serializer.validated_data["reviewer_note"],
        )
        return Response(DocumentRequestSerializer(document).data)


class DashboardView(APIView):
    def get(self, request):
        insurer, insurers = requested_insurer(request)
        queryset = application_queryset(request.user)
        if insurer:
            queryset = queryset.filter(quotation__insurer=insurer)
        counts = dict(queryset.values_list("status").annotate(total=Count("id")))
        insurer_ids = list(insurers.values_list("id", flat=True))
        return Response(
            {
                "insurer": (
                    {"id": str(insurer.id), "name": insurer.display_name} if insurer else None
                ),
                "insurers": [
                    {"id": str(item.id), "name": item.display_name} for item in insurers
                ],
                "role": (
                    "platform_admin"
                    if is_platform_admin(request.user)
                    else (
                        Membership.objects.filter(
                            user=request.user,
                            organization_id__in=list(
                                Insurer.objects.filter(id__in=insurer_ids).values_list(
                                    "organization_id", flat=True
                                )
                            ),
                            is_active=True,
                            status=Membership.Status.ACTIVE,
                        )
                        .values_list("role", flat=True)
                        .first()
                        or "none"
                    )
                ),
                "permissions": {
                    "can_assign": any(
                        can_manage_assignments(request.user, item) for item in insurers
                    ),
                    "can_manage": any(can_manage_notes(request.user, item) for item in insurers),
                },
                "totals": {
                    "applications": sum(counts.values()),
                    "submitted": counts.get(Application.Status.SUBMITTED, 0),
                    "under_review": counts.get(Application.Status.UNDER_REVIEW, 0),
                    "more_info": counts.get(Application.Status.MORE_INFO, 0),
                    "approved": counts.get(Application.Status.APPROVED, 0),
                    "rejected": counts.get(Application.Status.REJECTED, 0),
                    "policy_issued": counts.get(Application.Status.POLICY_ISSUED, 0),
                    "unassigned": queryset.filter(
                        Q(crm_assignment__isnull=True)
                        | Q(crm_assignment__assigned_to__isnull=True)
                    ).count(),
                    "assigned_to_me": queryset.filter(
                        crm_assignment__assigned_to=request.user
                    ).count(),
                    "documents_requested": ApplicationDocumentRequest.objects.filter(
                        insurer_id__in=insurer_ids,
                        status=ApplicationDocumentRequest.Status.REQUESTED,
                    ).count(),
                },
                "status_breakdown": [
                    {"status": value, "label": label, "count": counts.get(value, 0)}
                    for value, label in Application.Status.choices
                ],
            }
        )


class CustomersView(APIView):
    def get(self, request):
        queryset = application_queryset(request.user)
        insurer, _ = requested_insurer(request)
        if insurer:
            queryset = queryset.filter(quotation__insurer=insurer)
        customer_ids = list(dict.fromkeys(queryset.values_list("customer_id", flat=True)))
        customers = User.objects.filter(pk__in=customer_ids).order_by("email")
        search = request.query_params.get("search")
        if search:
            customers = customers.filter(
                Q(email__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(phone__icontains=search)
            )
        results = []
        for customer in customers:
            customer_apps = queryset.filter(customer=customer)
            latest = customer_apps.first()
            results.append(
                {
                    "id": str(customer.id),
                    "email": customer.email,
                    "full_name": customer.full_name,
                    "phone": customer.phone,
                    "applications": customer_apps.count(),
                    "latest_application": (
                        {
                            "id": str(latest.id),
                            "application_number": latest.application_number,
                            "status": latest.status,
                            "submitted_at": latest.submitted_at,
                        }
                        if latest
                        else None
                    ),
                }
            )
        return Response(results)


class CustomerDetailView(APIView):
    def get(self, request, pk):
        queryset = application_queryset(request.user)
        insurer, _ = requested_insurer(request)
        if insurer:
            queryset = queryset.filter(quotation__insurer=insurer)
        customer = get_object_or_404(User, pk=pk)
        applications = queryset.filter(customer=customer)
        if not applications.exists():
            raise PermissionDenied("This customer is not in your insurer workspace.")
        notes = (
            CustomerNote.objects.filter(
                customer=customer,
                insurer_id__in=insurer_ids_for_permission(request.user, "applications", write=True),
            )
            .select_related("author", "application")
            .order_by("-created_at")[:100]
        )
        return Response(
            {
                "customer": UserBriefSerializer(customer).data,
                "phone": customer.phone,
                "applications": ApplicationCRMListSerializer(applications, many=True).data,
                "notes": CustomerNoteSerializer(notes, many=True).data,
            }
        )


class AssignableEmployeesView(APIView):
    def get(self, request):
        insurer, insurers = requested_insurer(request)
        if insurer is None:
            insurer = insurers.first()
        if insurer is None:
            return Response([])
        memberships = (
            Membership.objects.filter(
                organization=insurer.organization,
                is_active=True,
                status=Membership.Status.ACTIVE,
                role__in=ASSIGNABLE_ROLES,
            )
            .select_related("user")
            .order_by("user__first_name", "user__email")
        )
        results = []
        for membership in memberships:
            if can_assign_to(membership.user, insurer):
                payload = UserBriefSerializer(membership.user).data
                payload["role"] = membership.role
                results.append(payload)
        return Response(results)


class TeamWorkloadView(APIView):
    def get(self, request):
        queryset = application_queryset(request.user)
        insurer, _ = requested_insurer(request)
        if insurer:
            queryset = queryset.filter(quotation__insurer=insurer)
        rows = {}
        for application in queryset.filter(crm_assignment__assigned_to__isnull=False):
            user = application.crm_assignment.assigned_to
            row = rows.setdefault(
                user.id,
                {
                    "user": UserBriefSerializer(user).data,
                    "active": 0,
                    "under_review": 0,
                    "more_info": 0,
                    "approved": 0,
                },
            )
            row["active"] += 1
            if application.status == Application.Status.UNDER_REVIEW:
                row["under_review"] += 1
            elif application.status == Application.Status.MORE_INFO:
                row["more_info"] += 1
            elif application.status == Application.Status.APPROVED:
                row["approved"] += 1
        return Response(sorted(rows.values(), key=lambda item: item["user"]["email"]))


class MyWorkView(APIView):
    def get(self, request):
        queryset = application_queryset(request.user).filter(
            crm_assignment__assigned_to=request.user
        )
        insurer, _ = requested_insurer(request)
        if insurer:
            queryset = queryset.filter(quotation__insurer=insurer)
        return Response(ApplicationCRMListSerializer(queryset, many=True).data)


class CustomerJourneyView(APIView):
    def get(self, request, pk):
        application = get_object_or_404(
            Application.objects.filter(customer=request.user)
            .select_related(
                "quotation__insurer",
                "quotation__product",
                "policy",
            )
            .prefetch_related(
                "crm_status_history__actor",
                "communication_events__actor",
                "document_requests",
            ),
            pk=pk,
        )
        return Response(CustomerJourneySerializer(application).data)


class CustomerDocumentRequestListView(APIView):
    def get(self, request):
        documents = (
            ApplicationDocumentRequest.objects.filter(customer=request.user)
            .select_related("application", "requested_by")
            .order_by("-created_at")
        )
        return Response(CustomerDocumentRequestSerializer(documents, many=True).data)

    def post(self, request):
        application = get_object_or_404(
            Application.objects.filter(customer=request.user),
            pk=request.data.get("application_id"),
        )
        if application.status in {Application.Status.DRAFT, Application.Status.POLICY_ISSUED}:
            raise ValidationError(
                "Documents cannot be added to this application at its current status."
            )
        serializer = CreateDocumentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = ApplicationDocumentRequest.objects.create(
            insurer=application_insurer(application),
            application=application,
            customer=request.user,
            name=serializer.validated_data["name"],
            description=serializer.validated_data["description"],
            due_at=serializer.validated_data["due_at"],
        )
        record_customer_communication(
            application,
            "document_submitted_by_customer",
            "Document submitted",
            f"Submitted {document.name} for application {application.application_number}.",
            actor=request.user,
            channel=CommunicationEvent.Channel.IN_APP,
        )
        log_action(request.user, "crm.document.customer_submitted", document)
        notify(
            application.reviewed_by,
            "Document submitted by customer",
            f"{document.name} was submitted for application {application.application_number}.",
            link=f"/app/applications/{application.id}",
        )
        return Response(CustomerDocumentRequestSerializer(document).data, status=status.HTTP_201_CREATED)


class CustomerDocumentRequestDetailView(APIView):
    def post(self, request, pk):
        document = get_object_or_404(ApplicationDocumentRequest, pk=pk, customer=request.user)
        serializer = SubmitCustomerDocumentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = update_document_request(
            document,
            ApplicationDocumentRequest.Status.SUBMITTED,
            request.user,
            serializer.validated_data["reference"],
            is_customer=True,
        )
        return Response(CustomerDocumentRequestSerializer(document).data)
