from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.accounts.models import User
from apps.common.models import is_platform_admin
from apps.dynamic_quotation.models import DynamicApplication, QuotationDocument
from apps.insurer_crm.permissions import insurer_ids_for_permission
from apps.organizations.models import Membership
from apps.organizations.permissions import can_assign_role

from .models import (
    AssessmentStatus,
    ConfigurationStatus,
    UnderwritingAssessment,
    UnderwritingAssessmentModule,
    UnderwritingAuthority,
    UnderwritingCondition,
    UnderwritingDocumentRequirement,
    UnderwritingRuleSet,
)
from .permissions import (
    assert_assessment_access,
    assert_assignment_manager,
    assert_assignable,
    assert_insurer_write,
    assert_platform_admin,
    assert_rule_owner,
    assert_rule_viewer,
    broker_can_view,
    insurer_membership,
    insurer_role,
)
from .serializers import (
    ActionSerializer,
    AssessmentCreateSerializer,
    AssessmentSerializer,
    AssignSerializer,
    AuthoritySerializer,
    ConditionActionSerializer,
    ConditionSerializer,
    DecisionSerializer,
    DocumentRequirementCreateSerializer,
    DocumentReviewSerializer,
    DocumentRequirementSerializer,
    EventSerializer,
    ModuleSerializer,
    RuleSetSerializer,
    SubmitDocumentSerializer,
)
from .services import (
    assign_assessment,
    create_assessment,
    evaluate_assessment,
    expire_due_assessments,
    next_version,
    notify_upcoming_expiry,
    public_product_or_denied,
    record_decision,
    review_document_requirement,
    submit_document_requirement,
    transition_assessment,
    transition_rule_set,
    unassign_assessment,
    update_condition,
)


class RuleSetViewSet(viewsets.ModelViewSet):
    serializer_class = RuleSetSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["insurer", "product", "category_profile", "status", "version"]
    ordering_fields = ["version", "created_at", "updated_at"]
    ordering = ["-version"]

    def get_queryset(self):
        queryset = UnderwritingRuleSet.objects.select_related("insurer", "product", "category_profile")
        if is_platform_admin(self.request.user):
            return queryset
        insurer_ids = insurer_ids_for_permission(self.request.user, "products", write=False)
        return queryset.filter(
            insurer_id__in=insurer_ids,
        ).distinct()

    def perform_create(self, serializer):
        insurer = serializer.validated_data.get("insurer")
        assert_rule_owner(self.request.user, insurer)
        version = serializer.validated_data.get("version") or next_version(
            UnderwritingRuleSet,
            insurer,
            serializer.validated_data.get("product"),
            serializer.validated_data["category_profile"],
        )
        serializer.save(created_by=self.request.user, updated_by=self.request.user, version=version)

    def perform_update(self, serializer):
        rule_set = self.get_object()
        assert_rule_owner(self.request.user, rule_set.insurer)
        if rule_set.status == ConfigurationStatus.APPROVED:
            raise ValidationError("Approved rule sets are immutable; create a new version")
        serializer.save(updated_by=self.request.user)

    def perform_destroy(self, instance):
        assert_rule_owner(self.request.user, instance.insurer)
        if instance.status == ConfigurationStatus.APPROVED:
            raise ValidationError("Approved rule sets cannot be deleted")
        if instance.assessments.exists():
            raise ValidationError("Rule sets used by assessments cannot be deleted")
        instance.delete()

    def _transition(self, request, action):
        rule_set = self.get_object()
        if action == "submit":
            assert_rule_owner(request.user, rule_set.insurer)
        else:
            assert_platform_admin(request.user)
        serializer = ActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if action in {"reject", "request_information"} and not serializer.validated_data["reason"]:
            raise ValidationError("A reason is required")
        try:
            transition_rule_set(
                rule_set,
                action,
                actor=request.user,
                request=request,
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return Response(self.get_serializer(rule_set).data)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        return self._transition(request, "submit")

    @action(detail=True, methods=["post"], url_path="start-review")
    def start_review(self, request, pk=None):
        return self._transition(request, "start_review")

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._transition(request, "approve")

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._transition(request, "reject")

    @action(detail=True, methods=["post"], url_path="request-information")
    def request_information(self, request, pk=None):
        return self._transition(request, "request_information")

    @action(detail=True, methods=["post"])
    def deactivate(self, request, pk=None):
        return self._transition(request, "deactivate")


class ModuleViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ModuleSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["category_profile", "active", "version"]

    def get_queryset(self):
        queryset = UnderwritingAssessmentModule.objects.select_related("category_profile")
        if is_platform_admin(self.request.user):
            return queryset
        if insurer_ids_for_permission(self.request.user, "applications", write=False):
            return queryset
        return queryset.none()


class AuthorityViewSet(viewsets.ModelViewSet):
    serializer_class = AuthoritySerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["insurer", "category_profile", "role", "active"]
    ordering = ["insurer__display_name", "role"]

    def get_queryset(self):
        queryset = UnderwritingAuthority.objects.select_related("insurer", "category_profile")
        if is_platform_admin(self.request.user):
            return queryset
        return queryset.filter(insurer_id__in=insurer_ids_for_permission(self.request.user, "applications", write=False)).distinct()

    def _assert_manager(self, insurer, role):
        if is_platform_admin(self.request.user):
            raise PermissionDenied("Platform administrators cannot grant insurer underwriting authority")
        membership = insurer_membership(self.request.user, insurer)
        if not membership or membership.role not in {Membership.Role.OWNER, Membership.Role.ADMIN}:
            raise PermissionDenied("Only insurer owners and administrators can manage underwriting authority")
        if not can_assign_role(self.request.user, insurer.organization_id, role):
            raise PermissionDenied("This role cannot be granted underwriting authority")

    def perform_create(self, serializer):
        insurer = serializer.validated_data["insurer"]
        self._assert_manager(insurer, serializer.validated_data["role"])
        serializer.save()

    def perform_update(self, serializer):
        instance = self.get_object()
        self._assert_manager(instance.insurer, serializer.validated_data.get("role", instance.role))
        serializer.save()

    def perform_destroy(self, instance):
        self._assert_manager(instance.insurer, instance.role)
        instance.delete()


class AssessmentViewSet(viewsets.ModelViewSet):
    serializer_class = AssessmentSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["status", "insurer", "product", "category_profile", "decision", "assigned_to"]
    ordering_fields = ["created_at", "updated_at", "decided_at", "expires_at"]
    ordering = ["-created_at"]

    def get_queryset(self):
        queryset = UnderwritingAssessment.objects.select_related(
            "application",
            "quotation",
            "customer",
            "insurer",
            "product",
            "product_version",
            "category_profile",
            "questionnaire_schema",
            "module",
            "rule_set",
            "assigned_to",
        ).prefetch_related("events", "conditions", "document_requirements")
        if is_platform_admin(self.request.user):
            return queryset
        if self.request.user.role == "customer":
            return queryset.filter(customer=self.request.user)
        if self.request.user.role == "broker":
            visible = [assessment.id for assessment in queryset if broker_can_view(self.request.user, assessment)]
            return queryset.filter(id__in=visible)
        return queryset.filter(insurer_id__in=insurer_ids_for_permission(self.request.user, "applications", write=False)).distinct()

    def get_serializer_class(self):
        if self.action == "create":
            return AssessmentCreateSerializer
        return AssessmentSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = get_object_or_404(DynamicApplication, pk=serializer.validated_data["application"])
        public_product_or_denied(application.product)
        if not is_platform_admin(request.user):
            assert_insurer_write(request.user, application.insurer)
        try:
            assessment = create_assessment(application, actor=request.user, request=request)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return Response(AssessmentSerializer(assessment, context={"request": request}).data, status=status.HTTP_201_CREATED)

    def _insurer_or_admin(self, request, assessment):
        if is_platform_admin(request.user):
            return
        assert_insurer_write(request.user, assessment)

    @action(detail=True, methods=["post"])
    def assess(self, request, pk=None):
        assessment = self.get_object()
        self._insurer_or_admin(request, assessment)
        evaluate_assessment(assessment, actor=request.user, request=request)
        return Response(self.get_serializer(assessment).data)

    @action(detail=True, methods=["post"], url_path="start-review")
    def start_review(self, request, pk=None):
        return self._transition(request, "start_review")

    @action(detail=True, methods=["post"], url_path="under-review")
    def under_review(self, request, pk=None):
        return self._transition(request, "under_review")

    @action(detail=True, methods=["post"], url_path="request-information")
    def request_information(self, request, pk=None):
        return self._transition(request, "request_information")

    @action(detail=True, methods=["post"], url_path="provide-information")
    def provide_information(self, request, pk=None):
        assessment = self.get_object()
        if assessment.customer_id != request.user.id and not broker_can_view(request.user, assessment):
            raise PermissionDenied("You cannot provide information for this assessment")
        serializer = ActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            transition_assessment(assessment, "provide_information", actor=request.user, reason=serializer.validated_data["reason"], request=request)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return Response(self.get_serializer(assessment).data)

    @action(detail=True, methods=["post"])
    def refer(self, request, pk=None):
        return self._transition(request, "refer")

    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        assessment = self.get_object()
        if assessment.customer_id != request.user.id:
            self._insurer_or_admin(request, assessment)
        serializer = ActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        transition_assessment(assessment, "withdraw", actor=request.user, reason=serializer.validated_data["reason"], request=request)
        return Response(self.get_serializer(assessment).data)

    @action(detail=True, methods=["post"])
    def expire(self, request, pk=None):
        return self._transition(request, "expire")

    def _transition(self, request, action):
        assessment = self.get_object()
        self._insurer_or_admin(request, assessment)
        serializer = ActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            transition_assessment(assessment, action, actor=request.user, reason=serializer.validated_data["reason"], request=request)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return Response(self.get_serializer(assessment).data)

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        assessment = self.get_object()
        assert_assignment_manager(request.user, assessment)
        serializer = AssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = get_object_or_404(User, pk=serializer.validated_data["user"])
        assert_assignable(request.user, user, assessment.insurer)
        assign_assessment(assessment, user, request.user, reason=serializer.validated_data["reason"], request=request)
        return Response(self.get_serializer(assessment).data)

    @action(detail=True, methods=["post"], url_path="unassign")
    def unassign(self, request, pk=None):
        assessment = self.get_object()
        assert_assignment_manager(request.user, assessment)
        serializer = ActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        unassign_assessment(assessment, request.user, reason=serializer.validated_data["reason"], request=request)
        return Response(self.get_serializer(assessment).data)

    @action(detail=True, methods=["post"])
    def decide(self, request, pk=None):
        assessment = self.get_object()
        self._insurer_or_admin(request, assessment)
        serializer = DecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            record_decision(
                assessment,
                serializer.validated_data["outcome"],
                actor=request.user,
                reason=serializer.validated_data["reason"],
                notes=serializer.validated_data["notes"],
                conditions=serializer.validated_data["conditions"],
                request=request,
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return Response(self.get_serializer(assessment).data)

    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        assessment = self.get_object()
        assert_assessment_access(request.user, assessment)
        return Response(EventSerializer(assessment.events.all(), many=True, context={"request": request}).data)

    @action(detail=False, methods=["post"], url_path="expire-due")
    def expire_due(self, request):
        assert_platform_admin(request.user)
        return Response({"expired": expire_due_assessments(request=request)})

    @action(detail=False, methods=["post"], url_path="notify-upcoming-expiry")
    def notify_upcoming_expiry(self, request):
        assert_platform_admin(request.user)
        return Response({"notified": notify_upcoming_expiry()})


class DocumentRequirementViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["assessment", "status", "sensitivity"]

    def get_serializer_class(self):
        if self.action == "create":
            return DocumentRequirementCreateSerializer
        return DocumentRequirementSerializer

    def get_queryset(self):
        queryset = UnderwritingDocumentRequirement.objects.select_related(
            "assessment", "assessment__insurer", "assessment__customer", "submitted_document"
        )
        visible = []
        for requirement in queryset:
            try:
                assert_assessment_access(self.request.user, requirement.assessment)
            except PermissionDenied:
                continue
            visible.append(requirement.id)
        return queryset.filter(id__in=visible).distinct()

    def perform_create(self, serializer):
        assessment = serializer.validated_data["assessment"]
        if not is_platform_admin(self.request.user):
            assert_insurer_write(self.request.user, assessment)
        serializer.save(requested_by=self.request.user)

    def perform_update(self, serializer):
        requirement = self.get_object()
        assert_insurer_write(self.request.user, requirement.assessment)
        serializer.save()

    def perform_destroy(self, instance):
        assert_insurer_write(self.request.user, instance.assessment)
        if instance.status in {
            UnderwritingDocumentRequirement.Status.SUBMITTED,
            UnderwritingDocumentRequirement.Status.VERIFIED,
        }:
            raise ValidationError("Submitted or verified requirements cannot be deleted")
        instance.delete()

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        requirement = self.get_object()
        assessment = requirement.assessment
        if assessment.customer_id != request.user.id and not broker_can_view(request.user, assessment):
            raise PermissionDenied("You cannot submit documents for this assessment")
        serializer = SubmitDocumentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = get_object_or_404(QuotationDocument, pk=serializer.validated_data["document"])
        try:
            submit_document_requirement(requirement, document, request.user, request=request)
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return Response(DocumentRequirementSerializer(requirement, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        requirement = self.get_object()
        assert_insurer_write(self.request.user, requirement.assessment)
        serializer = DocumentReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            review_document_requirement(
                requirement,
                serializer.validated_data["verified"],
                request.user,
                note=serializer.validated_data["note"],
                request=request,
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)
        return Response(DocumentRequirementSerializer(requirement, context={"request": request}).data)


class ConditionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ConditionSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["assessment", "kind", "status"]

    def get_queryset(self):
        queryset = UnderwritingCondition.objects.select_related("assessment", "assessment__insurer", "assessment__customer")
        visible = []
        for condition in queryset:
            try:
                assert_assessment_access(self.request.user, condition.assessment)
            except PermissionDenied:
                continue
            visible.append(condition.id)
        return queryset.filter(id__in=visible).distinct()

    @action(detail=True, methods=["post"])
    def satisfy(self, request, pk=None):
        condition = self.get_object()
        assert_insurer_write(self.request.user, condition.assessment)
        update_condition(condition, "satisfy", request.user, request=request)
        return Response(ConditionSerializer(condition).data)

    @action(detail=True, methods=["post"])
    def waive(self, request, pk=None):
        condition = self.get_object()
        assert_insurer_write(self.request.user, condition.assessment)
        update_condition(condition, "waive", request.user, request=request)
        return Response(ConditionSerializer(condition).data)
