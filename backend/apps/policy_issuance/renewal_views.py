from django.db import transaction
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import User
from apps.audit.services import log_action
from apps.common.models import is_platform_admin
from apps.common.scoping import user_insurer_ids
from apps.insurance.models import Insurer
from apps.organizations.permissions import has_insurer_permission, membership_for

from .renewal_models import MultilineRenewalCase
from .renewal_serializers import (
    MultilineRenewalCaseCompleteSerializer,
    MultilineRenewalCaseCreateSerializer,
    MultilineRenewalCaseSerializer,
    MultilineRenewalStartSerializer,
)
from .renewal_services import create_renewal_case, start_renewal, validate_completion


PROVIDER_ROLES = {User.Role.PROVIDER_ADMIN, User.Role.PROVIDER_STAFF}
PATCH_FIELDS = {"due_date", "requested_start_date", "requested_end_date", "notes", "context_snapshot"}
RESOLVED_STATUSES = {MultilineRenewalCase.Status.COMPLETED, MultilineRenewalCase.Status.CLOSED}


def queue_insurer_ids(user, write=False):
    if is_platform_admin(user):
        return None
    if user.role not in PROVIDER_ROLES:
        return set()
    insurers = Insurer.objects.filter(id__in=user_insurer_ids(user)).select_related("organization")
    return {
        insurer.id
        for insurer in insurers
        if has_insurer_permission(user, insurer, "policies", write=write)
        or has_insurer_permission(user, insurer, "analytics", write=write)
    }


def assert_queue_access(user, insurer, write=False):
    if is_platform_admin(user):
        return
    if user.role not in PROVIDER_ROLES:
        raise PermissionDenied("Only insurer staff can manage the multiline renewal queue.")
    if not (
        has_insurer_permission(user, insurer, "policies", write=write)
        or has_insurer_permission(user, insurer, "analytics", write=write)
    ):
        raise PermissionDenied("You do not have permission to manage this insurer's renewal queue.")


def assert_assignee_access(assignee, insurer):
    if not assignee or not assignee.is_active:
        return False
    membership = membership_for(assignee, insurer.organization_id)
    if not membership:
        return False
    return bool(
        has_insurer_permission(assignee, insurer, "policies")
        or has_insurer_permission(assignee, insurer, "analytics")
    )


class MultilineRenewalCaseViewSet(viewsets.ModelViewSet):
    serializer_class = MultilineRenewalCaseSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "assigned_to", "insurer", "category_code", "renewal_mode", "source_policy"]
    search_fields = [
        "source_policy__policy_number",
        "source_policy__reference",
        "customer__email",
        "insurer__display_name",
        "notes",
    ]
    ordering_fields = ["created_at", "due_date", "status"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_serializer_class(self):
        if self.action == "create":
            return MultilineRenewalCaseCreateSerializer
        return MultilineRenewalCaseSerializer

    def get_queryset(self):
        queryset = MultilineRenewalCase.objects.select_related(
            "source_policy",
            "renewed_policy",
            "renewal_workflow",
            "customer",
            "insurer",
            "category_profile",
            "assigned_to",
            "created_by",
        )
        user = self.request.user
        if is_platform_admin(user):
            return queryset
        if user.role == User.Role.CUSTOMER:
            return queryset.filter(customer=user)
        insurer_ids = queue_insurer_ids(user)
        if insurer_ids:
            return queryset.filter(insurer_id__in=insurer_ids)
        return queryset.none()

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        source_policy = serializer.validated_data["source_policy"]
        user = request.user
        if is_platform_admin(user):
            pass
        elif user.role == User.Role.CUSTOMER:
            if source_policy.customer_id != user.id:
                raise PermissionDenied("You can only create a renewal case for your own policy.")
        else:
            assert_queue_access(user, source_policy.insurer, write=True)
        case = create_renewal_case(
            source_policy,
            created_by=user,
            renewal_mode=serializer.validated_data.get("renewal_mode"),
            due_date=serializer.validated_data.get("due_date"),
            requested_start_date=serializer.validated_data.get("requested_start_date"),
            requested_end_date=serializer.validated_data.get("requested_end_date"),
            notes=serializer.validated_data.get("notes", ""),
            context_snapshot=serializer.validated_data.get("context_snapshot"),
        )
        log_action(
            user,
            "multiline_renewal_case.created",
            case,
            changes={"source_policy": source_policy.policy_number},
            request=request,
        )
        headers = self.get_success_headers(serializer.data)
        data = MultilineRenewalCaseSerializer(case, context=self.get_serializer_context()).data
        return Response(data, status=status.HTTP_201_CREATED, headers=headers)

    def perform_update(self, serializer):
        user = self.request.user
        case = serializer.instance
        if is_platform_admin(user):
            pass
        elif user.role in PROVIDER_ROLES:
            assert_queue_access(user, case.insurer, write=True)
        else:
            raise PermissionDenied("You cannot update multiline renewal cases.")

        submitted_fields = set(self.request.data.keys())
        forbidden = submitted_fields - PATCH_FIELDS
        if forbidden:
            raise ValidationError(
                {field: "This field cannot be changed through a case update." for field in sorted(forbidden)}
            )
        start_date = serializer.validated_data.get(
            "requested_start_date", case.requested_start_date
        )
        end_date = serializer.validated_data.get("requested_end_date", case.requested_end_date)
        if start_date and end_date and end_date <= start_date:
            raise ValidationError({"requested_end_date": "The requested end date must be after the requested start date."})
        updated = serializer.save()
        log_action(
            user,
            "multiline_renewal_case.updated",
            updated,
            changes={"fields": sorted(submitted_fields)},
            request=self.request,
        )

    def _assert_action_access(self, user, case, write=True):
        if is_platform_admin(user):
            pass
        elif user.role in PROVIDER_ROLES:
            assert_queue_access(user, case.insurer, write=write)
        else:
            raise PermissionDenied("You cannot manage the multiline renewal queue.")
        if case.status in RESOLVED_STATUSES:
            raise ValidationError("This renewal case is already resolved.")

    def _assign(self, request, case, assignee, action_name="assigned"):
        old_assignee = case.assigned_to_id
        case.assigned_to = assignee
        case.save(update_fields=["assigned_to", "updated_at"])
        log_action(
            request.user,
            f"multiline_renewal_case.{action_name}",
            case,
            changes={
                "from": str(old_assignee) if old_assignee else None,
                "to": str(assignee.id) if assignee else None,
            },
            request=request,
        )
        return Response(self.get_serializer(case).data)

    def _transition(self, request, case, action_name, sources, target):
        self._assert_action_access(request.user, case)
        if case.status not in sources:
            raise ValidationError({"status": f"Cannot perform {action_name} from {case.status} status."})
        old_status = case.status
        case.status = target
        update_fields = ["status", "updated_at"]
        if target == MultilineRenewalCase.Status.QUOTE_SENT:
            case.quote_sent_at = timezone.now()
            update_fields.append("quote_sent_at")
        if target == MultilineRenewalCase.Status.COMPLETED:
            case.completed_at = timezone.now()
            update_fields.append("completed_at")
        case.save(update_fields=update_fields)
        log_action(
            request.user,
            f"multiline_renewal_case.{action_name}",
            case,
            changes={"from": old_status, "to": target},
            request=request,
        )
        return Response(self.get_serializer(case).data)

    @action(detail=True, methods=["post"])
    def claim(self, request, pk=None):
        case = self.get_object()
        self._assert_action_access(request.user, case)
        if case.assigned_to_id and case.assigned_to_id != request.user.id:
            raise ValidationError("This renewal case is already assigned to another user.")
        return self._assign(request, case, request.user, "claimed")

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        case = self.get_object()
        self._assert_action_access(request.user, case)
        if not is_platform_admin(request.user) and request.user.role != User.Role.PROVIDER_ADMIN:
            raise PermissionDenied("Only administrators can assign multiline renewal cases.")
        assignee_id = request.data.get("assigned_to")
        if not assignee_id:
            raise ValidationError({"assigned_to": "Choose an assignee."})
        assignee = User.objects.filter(pk=assignee_id).first()
        if not assert_assignee_access(assignee, case.insurer):
            raise ValidationError({"assigned_to": "Assignee must be an active member of this insurer's renewal team."})
        return self._assign(request, case, assignee)

    @action(detail=True, methods=["post"])
    def contact(self, request, pk=None):
        case = self.get_object()
        return self._transition(
            request,
            case,
            "contacted",
            {MultilineRenewalCase.Status.NEW},
            MultilineRenewalCase.Status.CONTACTED,
        )

    @action(detail=True, methods=["post"], url_path="quote-sent")
    def quote_sent(self, request, pk=None):
        case = self.get_object()
        return self._transition(
            request,
            case,
            "quote_sent",
            {MultilineRenewalCase.Status.CONTACTED, MultilineRenewalCase.Status.IN_PROGRESS},
            MultilineRenewalCase.Status.QUOTE_SENT,
        )

    @action(detail=True, methods=["post"], url_path="start-renewal")
    def start_renewal_case(self, request, pk=None):
        case = self.get_object()
        user = request.user
        is_customer_owner = user.role == User.Role.CUSTOMER and case.customer_id == user.id
        if is_customer_owner:
            if case.status in RESOLVED_STATUSES:
                raise ValidationError("This renewal case is already resolved.")
        else:
            self._assert_action_access(user, case)
        serializer = MultilineRenewalStartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sensitive_answers = serializer.validated_data.get("sensitive_answers") or {}
        consent = serializer.validated_data.get("consent")
        if (sensitive_answers or consent is not None) and not is_customer_owner:
            raise PermissionDenied("Only the policy customer can supply renewal sensitive answers and consent.")
        case = start_renewal(
            case,
            user,
            request=request,
            answers=serializer.validated_data.get("answers") or {},
            sensitive_answers=sensitive_answers,
            consent=consent,
        )
        return Response(self.get_serializer(case).data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def complete(self, request, pk=None):
        case = self.get_object()
        self._assert_action_access(request.user, case)
        serializer = MultilineRenewalCaseCompleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        renewed_policy = serializer.validated_data["renewed_policy"]
        validate_completion(case, renewed_policy)
        old_status = case.status
        case.renewed_policy = renewed_policy
        case.status = MultilineRenewalCase.Status.COMPLETED
        case.completed_at = timezone.now()
        if serializer.validated_data.get("notes"):
            case.notes = serializer.validated_data["notes"]
        case.save(update_fields=["renewed_policy", "status", "completed_at", "notes", "updated_at"])
        log_action(
            request.user,
            "multiline_renewal_case.completed",
            case,
            changes={
                "from": old_status,
                "to": case.status,
                "renewed_policy": renewed_policy.policy_number,
            },
            request=request,
        )
        return Response(self.get_serializer(case).data)

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        case = self.get_object()
        return self._transition(
            request,
            case,
            "closed",
            {
                MultilineRenewalCase.Status.NEW,
                MultilineRenewalCase.Status.CONTACTED,
                MultilineRenewalCase.Status.IN_PROGRESS,
                MultilineRenewalCase.Status.QUOTE_SENT,
            },
            MultilineRenewalCase.Status.CLOSED,
        )
