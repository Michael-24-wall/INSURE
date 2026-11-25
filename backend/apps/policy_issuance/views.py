from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework.viewsets import ReadOnlyModelViewSet

from apps.common.files import protected_file_response

from .models import MultilinePolicy
from .serializers import MultilinePolicySerializer
from .services import assert_policy_access, scoped_policies


class MultilinePolicyViewSet(ReadOnlyModelViewSet):
    serializer_class = MultilinePolicySerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["status", "category_code", "insurer", "product", "customer"]
    search_fields = [
        "policy_number",
        "reference",
        "provider_reference",
        "customer__email",
        "customer__first_name",
        "customer__last_name",
        "insurer__display_name",
        "product__name",
    ]
    ordering_fields = ["issued_at", "created_at", "premium", "end_date"]
    ordering = ["-issued_at"]

    def get_queryset(self):
        return scoped_policies(self.request.user)

    @action(detail=True, methods=["get"], url_path="document")
    def document(self, request, pk=None):
        policy = self.get_object()
        assert_policy_access(request.user, policy)
        if not policy.certificate:
            raise ValidationError("This policy has no certificate on file.")
        return protected_file_response(
            policy.certificate,
            filename=f"{policy.policy_number}.pdf",
            content_type="application/pdf",
        )
