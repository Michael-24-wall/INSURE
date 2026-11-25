from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import User
from apps.audit.services import log_action
from apps.common.models import is_platform_admin
from apps.common.scoping import user_insurer_ids
from apps.insurance.models import Insurer, Policy
from apps.organizations.permissions import has_insurer_permission, membership_for

from .renewal_models import RenewalCase
from .renewal_serializers import RenewalCaseCreateSerializer, RenewalCaseSerializer

PROVIDER_ROLES = {User.Role.PROVIDER_ADMIN, User.Role.PROVIDER_STAFF}

STATUS_TRANSITIONS = {
    RenewalCase.Status.NEW: {RenewalCase.Status.CONTACTED, RenewalCase.Status.IN_PROGRESS},
    RenewalCase.Status.CONTACTED: {RenewalCase.Status.IN_PROGRESS, RenewalCase.Status.QUOTE_SENT},
    RenewalCase.Status.IN_PROGRESS: {RenewalCase.Status.QUOTE_SENT, RenewalCase.Status.COMPLETED},
    RenewalCase.Status.QUOTE_SENT: {RenewalCase.Status.COMPLETED},
    RenewalCase.Status.COMPLETED: set(),
    RenewalCase.Status.CLOSED: set(),
}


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
        raise PermissionDenied("Only insurer staff can manage the renewal queue.")
    if not (
        has_insurer_permission(user, insurer, "policies", write=write)
        or has_insurer_permission(user, insurer, "analytics", write=write)
    ):
        raise PermissionDenied("You do not have permission to manage this insurer's renewal queue.")


def assert_assignee_access(assignee, insurer):
    if is_platform_admin(assignee):
        return True
    membership = membership_for(assignee, insurer.organization_id)
    if not membership:
        return False
    return bool(
        has_insurer_permission(assignee, insurer, "policies")
        or has_insurer_permission(assignee, insurer, "analytics")
    )


class RenewalCaseViewSet(viewsets.ModelViewSet):
    serializer_class = RenewalCaseSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "assigned_to", "policy__insurer"]
    search_fields = ["policy__policy_number", "policy__customer__email", "notes"]
    ordering_fields = ["created_at", "due_date", "status"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_serializer_class(self):
        if self.action == "create":
            return RenewalCaseCreateSerializer
        return RenewalCaseSerializer

    def get_queryset(self):
        qs = RenewalCase.objects.select_related(
            "policy",
            "policy__customer",
            "policy__insurer",
            "assigned_to",
            "created_by",
        )
        user = self.request.user
        if is_platform_admin(user):
            return qs
        if user.role == User.Role.CUSTOMER:
            return qs.filter(policy__customer=user)
        insurer_ids = queue_insurer_ids(user)
        if insurer_ids:
            return qs.filter(policy__insurer_id__in=insurer_ids)
        return qs.none()

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        headers = self.get_success_headers(serializer.data)
        return Response(
            RenewalCaseSerializer(serializer.instance, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
            headers=headers,
        )

    def perform_create(self, serializer):
        user = self.request.user
        policy = serializer.validated_data["policy"]
        if is_platform_admin(user):
            pass
        elif user.role == User.Role.CUSTOMER:
            if policy.customer_id != user.id:
                raise PermissionDenied("You can only create a renewal case for your own policy.")
        else:
            assert_queue_access(user, policy.insurer)
        if policy.status not in {Policy.Status.ACTIVE, Policy.Status.EXPIRED}:
            raise ValidationError({"policy": "Only active or expired policies can be renewed."})
        if RenewalCase.objects.filter(policy=policy).exclude(
            status__in=[RenewalCase.Status.COMPLETED, RenewalCase.Status.CLOSED]
        ).exists():
            raise ValidationError({"policy": "An active renewal case already exists for this policy."})
        case = serializer.save(created_by=user)
        log_action(user, "renewal_case.created", case, changes={"policy": policy.policy_number})

    def perform_update(self, serializer):
        user = self.request.user
        case = serializer.instance
        assigned = serializer.validated_data.get("assigned_to")
        if "status" in serializer.validated_data and serializer.validated_data["status"] != case.status:
            assert_queue_access(user, case.policy.insurer, write=True)
            if serializer.validated_data["status"] not in STATUS_TRANSITIONS.get(case.status, set()):
                raise ValidationError({"status": "Invalid renewal case status transition."})
        if "assigned_to" in serializer.validated_data:
            assert_queue_access(user, case.policy.insurer, write=True)
            if assigned is not None and not assert_assignee_access(assigned, case.policy.insurer):
                raise ValidationError({"assigned_to": "Assignee is not a member of this insurer's renewal team."})
        old_status = case.status
        old_assignee = case.assigned_to_id
        case = serializer.save()
        log_action(
            user,
            "renewal_case.updated",
            case,
            changes={"from_status": old_status, "to_status": case.status, "from_assignee": str(old_assignee) if old_assignee else None, "to_assignee": str(case.assigned_to_id) if case.assigned_to_id else None},
        )

    def _assert_action_access(self, user, case):
        assert_queue_access(user, case.policy.insurer, write=True)
        if case.status in {RenewalCase.Status.COMPLETED, RenewalCase.Status.CLOSED}:
            raise ValidationError("This renewal case is already resolved.")

    def _assign(self, request, case, assignee, action_name="assigned"):
        self._assert_action_access(request.user, case)
        if assignee is not None and not assert_assignee_access(assignee, case.policy.insurer):
            raise ValidationError({"assigned_to": "Assignee is not a member of this insurer's renewal team."})
        note = (request.data.get("notes") or request.data.get("note") or "").strip()
        old_assignee = case.assigned_to_id
        case.assigned_to = assignee
        case.save(update_fields=["assigned_to", "updated_at"])
        log_action(
            request.user,
            f"renewal_case.{action_name}",
            case,
            changes={
                "from": str(old_assignee) if old_assignee else None,
                "to": str(assignee.id) if assignee else None,
                "notes": note,
            },
        )
        return Response(RenewalCaseSerializer(case).data)

    def _transition(self, request, case, action_name, target_statuses, next_status):
        self._assert_action_access(request.user, case)
        if case.status not in target_statuses:
            raise ValidationError({"status": f"Cannot perform {action_name} from {case.status} status."})
        note = (request.data.get("notes") or request.data.get("note") or "").strip()
        old_status = case.status
        case.status = next_status
        case.save(update_fields=["status", "updated_at"])
        log_action(
            request.user,
            f"renewal_case.{action_name}",
            case,
            changes={"from": old_status, "to": next_status, "notes": note},
        )
        return Response(RenewalCaseSerializer(case).data)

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
        if not is_platform_admin(request.user) and request.user.role != User.Role.PROVIDER_ADMIN:
            raise PermissionDenied("Only insurer administrators can assign renewal cases.")
        assignee_id = request.data.get("assigned_to")
        if not assignee_id:
            raise ValidationError({"assigned_to": "Choose an assignee."})
        assignee = User.objects.filter(pk=assignee_id).first()
        if not assignee:
            raise ValidationError({"assigned_to": "Unknown assignee."})
        return self._assign(request, case, assignee)

    @action(detail=True, methods=["post"])
    def contact(self, request, pk=None):
        case = self.get_object()
        return self._transition(
            request,
            case,
            "contacted",
            {RenewalCase.Status.NEW},
            RenewalCase.Status.CONTACTED,
        )

    @action(detail=True, methods=["post"], url_path="quote-sent")
    def quote_sent(self, request, pk=None):
        case = self.get_object()
        return self._transition(
            request,
            case,
            "quote_sent",
            {RenewalCase.Status.CONTACTED, RenewalCase.Status.IN_PROGRESS},
            RenewalCase.Status.QUOTE_SENT,
        )

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def complete(self, request, pk=None):
        case = self.get_object()
        self._assert_action_access(request.user, case)
        if case.policy.status not in {Policy.Status.ACTIVE, Policy.Status.EXPIRED}:
            raise ValidationError({"policy": "Only active or expired policies can be renewed."})
        return self._transition(
            request,
            case,
            "completed",
            {RenewalCase.Status.IN_PROGRESS, RenewalCase.Status.QUOTE_SENT},
            RenewalCase.Status.COMPLETED,
        )

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        case = self.get_object()
        return self._transition(
            request,
            case,
            "closed",
            {
                RenewalCase.Status.NEW,
                RenewalCase.Status.CONTACTED,
                RenewalCase.Status.IN_PROGRESS,
                RenewalCase.Status.QUOTE_SENT,
            },
            RenewalCase.Status.CLOSED,
        )
