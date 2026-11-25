from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsPlatformAdmin

from .phase7_serializers import (
    CashPolicyStatusSerializer,
    CashPolicySummarySerializer,
    ConfigurationStatusSerializer,
)
from .phase7_services import cash_policy_rows, cash_policy_summary, configuration_status


class Phase7CashPolicyStatusView(APIView):
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        rows = cash_policy_rows(request.user)
        return Response(CashPolicyStatusSerializer(rows, many=True).data)


class Phase7CashPolicySummaryView(APIView):
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        return Response(CashPolicySummarySerializer(cash_policy_summary(request.user)).data)


class Phase7ConfigurationStatusView(APIView):
    permission_classes = [IsPlatformAdmin]
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        return Response(ConfigurationStatusSerializer(configuration_status()).data)
