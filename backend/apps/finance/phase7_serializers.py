from rest_framework import serializers


class CashPolicyStatusSerializer(serializers.Serializer):
    policy_id = serializers.UUIDField()
    policy_number = serializers.CharField()
    policy_kind = serializers.CharField()
    category_code = serializers.CharField()
    insurer_name = serializers.CharField()
    customer_name = serializers.CharField()
    premium_due = serializers.DecimalField(max_digits=18, decimal_places=2)
    currency = serializers.CharField()
    cash_confirmed = serializers.DecimalField(max_digits=18, decimal_places=2)
    refunds_completed = serializers.DecimalField(max_digits=18, decimal_places=2)
    cash_net = serializers.DecimalField(max_digits=18, decimal_places=2)
    payment_count = serializers.IntegerField()
    receipt_status = serializers.CharField()
    receipt_number = serializers.CharField()
    verified_at = serializers.DateTimeField(allow_null=True)
    handoff_status = serializers.CharField(allow_null=True)
    status = serializers.CharField()


class CashPolicySummarySerializer(serializers.Serializer):
    accounting_notice = serializers.CharField()
    scope = serializers.CharField()
    policy_count = serializers.IntegerField()
    multiline_policy_count = serializers.IntegerField()
    motor_policy_count = serializers.IntegerField()
    cash_matched = serializers.IntegerField()
    amount_mismatch = serializers.IntegerField()
    currency_mismatch = serializers.IntegerField()
    payment_missing = serializers.IntegerField()
    refunds_exceed_cash = serializers.IntegerField()
    cash_confirmed_total = serializers.DecimalField(max_digits=20, decimal_places=2)
    cash_net_total = serializers.DecimalField(max_digits=20, decimal_places=2)
    statuses = serializers.ListField(child=serializers.CharField())


class ConfigurationStatusSerializer(serializers.Serializer):
    accounting_notice = serializers.CharField()
    currency_config_count = serializers.IntegerField()
    exchange_rate_count = serializers.IntegerField()
    platform_fee_count = serializers.IntegerField()
    currencies = serializers.ListField(child=serializers.DictField())
    platform_fees = serializers.ListField(child=serializers.DictField())
    exchange_rates = serializers.ListField(child=serializers.DictField())
    ledger_balance_view = serializers.CharField()
