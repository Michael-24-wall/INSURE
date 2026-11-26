from decimal import Decimal

from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import AgentProfile, User
from apps.audit.services import log_action
from apps.common.models import is_platform_admin, user_org_ids
from apps.dynamic_quotation.models import DynamicApplication
from apps.insurance.models import Application, Insurer, Policy
from apps.notifications.services import notify
from apps.organizations.models import Organization

from .models import Commission, InsurerPaymentSetting, Payment, Refund, Transaction
from .serializers import (
    CommissionCreateSerializer,
    CommissionSerializer,
    DirectInitiatePaymentSerializer,
    DirectPaymentMethodSerializer,
    InitiatePaymentSerializer,
    InsurerPaymentSettingSerializer,
    InsurerSettingReviewSerializer,
    PaymentSerializer,
    RefundCreateSerializer,
    RefundSerializer,
    TransactionSerializer,
    VerifyPaymentSerializer,
)
from .services import (
    PaymentError,
    accept_insurer_payment,
    complete_payment,
    create_refund,
    gateway_status,
    handle_callback,
    initiate_direct_dynamic_premium_payment,
    initiate_direct_premium_payment,
    initiate_dynamic_premium_payment,
    initiate_premium_payment,
    record_provider_reference,
    setting_destination_complete,
    supported_methods,
    validate_no_secret_payload,
    verified_payment_evidence,
)


def _scope_payments(user):
    qs = Payment.objects.select_related(
        "user", "application", "dynamic_application", "dynamic_application__insurer", "policy", "claim",
        "application__quotation__insurer"
    ).prefetch_related("transactions", "refunds")
    if is_platform_admin(user):
        return qs
    if user.role == User.Role.CUSTOMER:
        return qs.filter(user=user)
    org_ids = user_org_ids(user)
    return qs.filter(
        Q(application__quotation__insurer__organization_id__in=org_ids)
        | Q(dynamic_application__insurer__organization_id__in=org_ids)
        | Q(policy__insurer__organization_id__in=org_ids)
        | Q(claim__policy__insurer__organization_id__in=org_ids)
    ).distinct()


def _payment_insurer_org_id(payment):
    if payment.insurer_id:
        return payment.insurer.organization_id
    if payment.application_id:
        return payment.application.quotation.insurer.organization_id
    if payment.dynamic_application_id:
        return payment.dynamic_application.insurer.organization_id
    if payment.policy_id:
        return payment.policy.insurer.organization_id
    if payment.claim_id:
        return payment.claim.policy.insurer.organization_id
    return None


class PaymentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PaymentSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "method", "purpose"]
    search_fields = ["reference", "provider_reference", "receipt_number", "user__email"]
    ordering_fields = ["created_at", "amount"]

    def get_queryset(self):
        return _scope_payments(self.request.user)

    @action(detail=False, methods=["post"], url_path="initiate")
    def initiate(self, request):
        if request.user.role != User.Role.CUSTOMER and not is_platform_admin(request.user):
            raise PermissionDenied("Only customers can initiate premium payments.")
        serializer = InitiatePaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        idem = request.headers.get("Idempotency-Key")
        try:
            if serializer.validated_data.get("dynamic_application"):
                application = get_object_or_404(
                    DynamicApplication,
                    pk=serializer.validated_data["dynamic_application"],
                    customer=request.user,
                )
                payment, created = initiate_dynamic_premium_payment(
                    request.user,
                    application,
                    serializer.validated_data["method"],
                    serializer.validated_data.get("phone", ""),
                    idem,
                )
            else:
                application = get_object_or_404(
                    Application, pk=serializer.validated_data["application"], customer=request.user
                )
                payment, created = initiate_premium_payment(
                    request.user,
                    application,
                    serializer.validated_data["method"],
                    serializer.validated_data.get("phone", ""),
                    idem,
                )
        except PaymentError as exc:
            raise ValidationError({"detail": str(exc)})
        log_action(request.user, "payment.initiated", payment)
        return Response(
            {"payment": PaymentSerializer(payment).data, "created": created},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @action(detail=False, methods=["get"], url_path="gateways")
    def gateways(self, request):
        return Response(gateway_status())

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        payment = self.get_object()
        if not is_platform_admin(request.user):
            insurer_org_id = None
            if payment.application_id:
                insurer_org_id = payment.application.quotation.insurer.organization_id
            elif payment.dynamic_application_id:
                insurer_org_id = payment.dynamic_application.insurer.organization_id
            elif payment.policy_id:
                insurer_org_id = payment.policy.insurer.organization_id
            elif payment.claim_id:
                insurer_org_id = payment.claim.policy.insurer.organization_id
            if insurer_org_id not in user_org_ids(request.user):
                raise PermissionDenied("Only authorised provider staff or administrators can verify payments.")
        serializer = VerifyPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            provider_reference = serializer.validated_data["provider_reference"]
            payment = complete_payment(
                payment.id,
                provider_reference=provider_reference,
                raw={"notes": serializer.validated_data.get("notes", ""), "manual": True},
                actor=request.user,
                confirmation_source="manual_review",
                reconciliation_reference=provider_reference,
                reconciliation_source="manual_review",
            )
        except PaymentError as exc:
            raise ValidationError({"detail": str(exc)})
        log_action(request.user, "payment.verified", payment, changes={"reference": payment.provider_reference})
        return Response(PaymentSerializer(payment).data)

    @action(detail=True, methods=["post"], url_path="insurer-accept")
    def insurer_accept(self, request, pk=None):
        payment = self.get_object()
        if not is_platform_admin(request.user):
            insurer_org_id = _payment_insurer_org_id(payment)
            if insurer_org_id not in user_org_ids(request.user):
                raise PermissionDenied("Only authorised provider staff or administrators can accept payments.")
        payload = request.data or {}
        if not isinstance(payload, dict) or set(payload) - {"evidence", "provider_reference"}:
            raise ValidationError({"detail": "Only evidence and provider_reference are accepted."})
        validate_no_secret_payload(payload)
        evidence = payload.get("evidence") or {}
        if not isinstance(evidence, dict):
            raise ValidationError({"evidence": "Evidence must be an object."})
        if not verified_payment_evidence(payment):
            raise ValidationError({"detail": "Insurer acceptance requires verified payment evidence."})
        if payload.get("provider_reference"):
            payment = record_provider_reference(payment, payload["provider_reference"], evidence)
        try:
            payment = accept_insurer_payment(payment, request.user, evidence)
        except PaymentError as exc:
            raise ValidationError({"detail": str(exc)})
        log_action(request.user, "payment.insurer_accepted", payment)
        return Response(
            {
                "payment": PaymentSerializer(payment).data,
                "issuance_evidence": verified_payment_evidence(payment),
            }
        )

    @action(detail=True, methods=["post"])
    def refund(self, request, pk=None):
        payment = self.get_object()
        if not is_platform_admin(request.user):
            insurer_org_id = None
            if payment.application_id:
                insurer_org_id = payment.application.quotation.insurer.organization_id
            elif payment.dynamic_application_id:
                insurer_org_id = payment.dynamic_application.insurer.organization_id
            elif payment.policy_id:
                insurer_org_id = payment.policy.insurer.organization_id
            elif payment.claim_id:
                insurer_org_id = payment.claim.policy.insurer.organization_id
            if insurer_org_id not in user_org_ids(request.user):
                raise PermissionDenied("Only authorised provider staff or administrators can refund payments.")
        serializer = RefundCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            refund = create_refund(
                payment,
                serializer.validated_data["amount"],
                serializer.validated_data["reason"],
                request.user,
                idempotency_key=(request.headers.get("Idempotency-Key") or "").strip() or None,
            )
        except PaymentError as exc:
            raise ValidationError({"detail": str(exc)})
        log_action(request.user, "payment.refunded", payment, changes={"refund": refund.reference, "amount": str(refund.amount)})
        return Response(RefundSerializer(refund).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="receipt")
    def receipt(self, request, pk=None):
        payment = self.get_object()
        if payment.status != Payment.Status.SUCCEEDED:
            raise ValidationError("A receipt is only available for successful payments.")
        return Response(
            {
                "receipt_number": payment.receipt_number,
                "reference": payment.reference,
                "amount": str(payment.amount),
                "currency": payment.currency,
                "method": payment.method,
                "paid_by": payment.user.full_name,
                "paid_at": payment.verified_at,
                "provider_reference": payment.provider_reference,
                "purpose": payment.purpose,
                "verification_evidence": verified_payment_evidence(payment),
            }
        )


class InsurerPaymentSettingViewSet(viewsets.ModelViewSet):
    serializer_class = InsurerPaymentSettingSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def _guard(self):
        user = self.request.user
        if not is_platform_admin(user) and user.role not in {User.Role.PROVIDER_ADMIN, User.Role.PROVIDER_STAFF}:
            raise PermissionDenied("Only insurer staff or platform administrators can manage payment settings.")

    def get_queryset(self):
        self._guard()
        qs = InsurerPaymentSetting.objects.select_related(
            "insurer", "insurer__organization", "verified_by", "updated_by"
        )
        if is_platform_admin(self.request.user):
            return qs
        return qs.filter(insurer__organization_id__in=user_org_ids(self.request.user))

    def create(self, request, *args, **kwargs):
        self._guard()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        insurer = serializer.validated_data.get("insurer")
        if (
            insurer
            and not is_platform_admin(request.user)
            and insurer.organization_id not in user_org_ids(request.user)
        ):
            raise PermissionDenied("You cannot configure payment settings for this insurer.")
        serializer.save(updated_by=request.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        new_insurer = serializer.validated_data.get("insurer")
        if new_insurer and new_insurer.pk != serializer.instance.insurer_id:
            raise ValidationError({"insurer": "The insurer cannot be changed."})
        serializer.save(updated_by=self.request.user)


class AdminInsurerPaymentSettingViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = InsurerPaymentSettingSerializer
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not is_platform_admin(request.user):
            raise PermissionDenied("Only platform administrators can review insurer payment settings.")

    def get_queryset(self):
        return InsurerPaymentSetting.objects.select_related(
            "insurer", "insurer__organization", "verified_by", "updated_by"
        )

    def _reviewer(self, request):
        serializer = InsurerSettingReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if str(serializer.validated_data["reviewer"]) != str(request.user.pk):
            raise ValidationError({"reviewer": "Reviewer must be the authenticated platform administrator."})
        return serializer.validated_data

    def _validate_review(self, setting):
        if not setting_destination_complete(setting):
            raise ValidationError("The insurer payment destination is incomplete.")
        if (
            setting.method in {InsurerPaymentSetting.Method.MPESA, InsurerPaymentSetting.Method.CARD}
            and not setting.allowlist_documented
        ):
            raise ValidationError("Allowlist documentation is required for this payment method.")

    def _audit(self, request, setting, action, previous):
        log_action(
            request.user,
            action,
            setting,
            changes={
                "insurer_id": str(setting.insurer_id),
                "method": setting.method,
                "from_status": previous,
                "to_status": setting.status,
                "enabled": setting.enabled,
                "reviewer": str(request.user.pk),
            },
        )

    @action(detail=True, methods=["post"], url_path="verify")
    def verify(self, request, pk=None):
        setting = self.get_object()
        self._reviewer(request)
        if setting.status == InsurerPaymentSetting.Status.VERIFIED:
            raise ValidationError("This payment setting is already verified.")
        self._validate_review(setting)
        previous = setting.status
        setting.status = InsurerPaymentSetting.Status.VERIFIED
        setting.verified_by = request.user
        setting.verified_at = timezone.now()
        setting.updated_by = request.user
        setting.save(update_fields=["status", "verified_by", "verified_at", "updated_by", "updated_at"])
        self._audit(request, setting, "insurer_payment_setting.verified", previous)
        return Response(self.get_serializer(setting).data)

    @action(detail=True, methods=["post"], url_path="suspend")
    def suspend(self, request, pk=None):
        setting = self.get_object()
        self._reviewer(request)
        if setting.status == InsurerPaymentSetting.Status.SUSPENDED:
            raise ValidationError("This payment setting is already suspended.")
        previous = setting.status
        setting.status = InsurerPaymentSetting.Status.SUSPENDED
        setting.enabled = False
        setting.verified_by = None
        setting.verified_at = None
        setting.updated_by = request.user
        setting.save(update_fields=["status", "enabled", "verified_by", "verified_at", "updated_by", "updated_at"])
        self._audit(request, setting, "insurer_payment_setting.suspended", previous)
        return Response(self.get_serializer(setting).data)

    @action(detail=True, methods=["post"], url_path="activate")
    def activate(self, request, pk=None):
        setting = self.get_object()
        self._reviewer(request)
        self._validate_review(setting)
        previous = setting.status
        setting.status = InsurerPaymentSetting.Status.VERIFIED
        setting.enabled = True
        setting.verified_by = request.user
        setting.verified_at = timezone.now()
        setting.updated_by = request.user
        setting.save(update_fields=["status", "enabled", "verified_by", "verified_at", "updated_by", "updated_at"])
        self._audit(request, setting, "insurer_payment_setting.activated", previous)
        return Response(self.get_serializer(setting).data)


class DirectPaymentMethodsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != User.Role.CUSTOMER:
            raise PermissionDenied("Only customers can discover direct payment methods.")
        raw_insurer = request.query_params.get("insurer")
        if not raw_insurer:
            raise ValidationError({"insurer": "This query parameter is required."})
        try:
            insurer_id = serializers.UUIDField().to_internal_value(raw_insurer)
        except serializers.ValidationError:
            raise ValidationError({"insurer": "A valid insurer UUID is required."})
        insurer = Insurer.objects.filter(
            pk=insurer_id, is_active=True, organization__status=Organization.Status.VERIFIED
        ).first()
        if not insurer:
            return Response([])
        methods = supported_methods({"insurer": insurer})
        qs = InsurerPaymentSetting.objects.filter(
            insurer=insurer,
            method__in=methods,
            enabled=True,
            status=InsurerPaymentSetting.Status.VERIFIED,
            currency="KES",
        ).select_related("insurer")
        return Response(DirectPaymentMethodSerializer(qs, many=True).data)


class DirectPaymentInitiateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role != User.Role.CUSTOMER:
            raise PermissionDenied("Only customers can initiate direct payments.")
        serializer = DirectInitiatePaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        idempotency_key = (request.headers.get("Idempotency-Key") or "").strip()
        if not idempotency_key:
            raise ValidationError({"Idempotency-Key": "This header is required."})
        try:
            if serializer.validated_data.get("dynamic_application"):
                application = get_object_or_404(
                    DynamicApplication,
                    pk=serializer.validated_data["dynamic_application"],
                    customer=request.user,
                )
                payment, created = initiate_direct_dynamic_premium_payment(
                    request.user,
                    application,
                    serializer.validated_data["method"],
                    serializer.validated_data.get("phone", ""),
                    idempotency_key,
                )
            else:
                application = get_object_or_404(
                    Application, pk=serializer.validated_data["application"], customer=request.user
                )
                payment, created = initiate_direct_premium_payment(
                    request.user,
                    application,
                    serializer.validated_data["method"],
                    serializer.validated_data.get("phone", ""),
                    idempotency_key,
                )
        except PaymentError as exc:
            raise ValidationError({"detail": str(exc)})
        log_action(
            request.user,
            "payment.direct_initiated",
            payment,
            changes={
                "direct_to_insurer": True,
                "method": payment.method,
                "insurer_id": str(payment.insurer_id),
                "payment_setting_id": str(payment.payment_setting_id),
            },
        )
        return Response(
            {"payment": PaymentSerializer(payment).data, "created": created},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class TransactionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = TransactionSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["type", "status", "payment"]
    ordering_fields = ["created_at", "amount"]

    def get_queryset(self):
        payments = _scope_payments(self.request.user).values_list("id", flat=True)
        return Transaction.objects.filter(payment_id__in=payments)


class RefundViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = RefundSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status"]

    def get_queryset(self):
        payments = _scope_payments(self.request.user).values_list("id", flat=True)
        return Refund.objects.filter(payment_id__in=payments)


class CommissionViewSet(viewsets.ModelViewSet):
    serializer_class = CommissionSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "policy", "agent"]
    ordering_fields = ["created_at", "amount"]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = Commission.objects.select_related("policy", "agent", "organization", "dealership")
        user = self.request.user
        if is_platform_admin(user):
            return qs
        if user.role == User.Role.AGENT:
            return qs.filter(agent=user)
        if user.role in {User.Role.DEALER_ADMIN, User.Role.DEALER_STAFF}:
            return qs.filter(dealership_id__in=user_org_ids(user))
        return qs.filter(
            Q(organization_id__in=user_org_ids(user))
            | Q(policy__insurer__organization_id__in=user_org_ids(user))
        ).distinct()

    def create(self, request, *args, **kwargs):
        if request.user.role not in {User.Role.PROVIDER_ADMIN, User.Role.PROVIDER_STAFF, User.Role.ADMIN, User.Role.SUPER_ADMIN}:
            raise PermissionDenied("Only provider staff or administrators can create commissions.")
        serializer = CommissionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        policy = get_object_or_404(Policy, pk=serializer.validated_data["policy"])
        if not is_platform_admin(request.user) and policy.insurer.organization_id not in user_org_ids(request.user):
            raise PermissionDenied("Not allowed for this policy.")
        agent = None
        if serializer.validated_data.get("agent"):
            agent = User.objects.filter(pk=serializer.validated_data["agent"], role=User.Role.AGENT).first()
            if not agent:
                raise ValidationError({"agent": "Agent not found."})
        rate = serializer.validated_data.get("rate")
        if rate is None:
            profile = AgentProfile.objects.filter(user=agent).first() if agent else None
            rate = profile.commission_rate if profile else Decimal("10.00")
        amount = (policy.premium * rate / Decimal("100")).quantize(Decimal("0.01"))
        commission = Commission.objects.create(
            policy=policy,
            agent=agent,
            organization=policy.insurer.organization,
            rate=rate,
            amount=amount,
            notes=serializer.validated_data.get("notes", ""),
        )
        log_action(request.user, "commission.created", commission, changes={"amount": str(amount)})
        return Response(CommissionSerializer(commission).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        commission = self.get_object()
        if not is_platform_admin(request.user) and request.user.role not in {User.Role.PROVIDER_ADMIN, User.Role.PROVIDER_STAFF}:
            raise PermissionDenied("Not allowed.")
        if commission.status != Commission.Status.PENDING:
            raise ValidationError("Only pending commissions can be approved.")
        commission.status = Commission.Status.APPROVED
        commission.save(update_fields=["status"])
        log_action(request.user, "commission.approved", commission)
        return Response(CommissionSerializer(commission).data)

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        commission = self.get_object()
        if not is_platform_admin(request.user) and request.user.role not in {User.Role.PROVIDER_ADMIN}:
            raise PermissionDenied("Not allowed.")
        if commission.status != Commission.Status.APPROVED:
            raise ValidationError("Only approved commissions can be paid.")
        from django.utils import timezone

        commission.status = Commission.Status.PAID
        commission.paid_at = timezone.now()
        commission.save(update_fields=["status", "paid_at"])
        # Double-entry ledger: paying a commission settles commission payable.
        from apps.finance.services import post_journal_entry

        post_journal_entry(
            reference=f"COMPAY-{commission.id}",
            description=f"Commission paid for policy {commission.policy.policy_number}",
            lines=[
                {"account": "5000", "direction": "debit", "amount": commission.amount, "reference": str(commission.id)},
                {"account": "1000", "direction": "credit", "amount": commission.amount, "reference": str(commission.id)},
            ],
            currency="KES",
            posted_by=request.user,
            commission=commission,
        )
        if commission.agent:
            notify(commission.agent, "Commission paid", f"Commission {commission.amount} was paid.", "payment")
        log_action(request.user, "commission.paid", commission)
        return Response(CommissionSerializer(commission).data)


class MpesaCallbackView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "webhook"

    def post(self, request):
        try:
            result = handle_callback(Payment.Method.MPESA, request)
        except PaymentError:
            return Response({"ResultCode": 0, "ResultDesc": "Rejected"}, status=status.HTTP_403_FORBIDDEN)
        return Response({"ResultCode": result["result_code"], "ResultDesc": result["result_desc"]})


class CardCallbackView(APIView):
    """Flutterwave webhook. The authoritative confirmation is a verify() call."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "webhook"

    def post(self, request):
        try:
            result = handle_callback(Payment.Method.CARD, request)
        except PaymentError:
            return Response({"status": "rejected"}, status=status.HTTP_403_FORBIDDEN)
        return Response(result)
