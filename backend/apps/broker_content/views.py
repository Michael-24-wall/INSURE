from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.audit.services import log_action
from apps.broker_network.models import BrokerProfile
from apps.broker_network.permissions import broker_for_user
from apps.common.permissions import IsCustomer, IsPlatformAdmin

from .models import (
    BrokerContent,
    ContentEnquiry,
    ContentReport,
    ContentTakedown,
    CustomerFollowedPublisher,
    CustomerSavedContent,
)
from .permissions import IsBrokerAuthor
from .serializers import (
    AdminContentEnquirySerializer,
    AdminContentReportSerializer,
    BrokerContentModerationEventSerializer,
    BrokerContentSerializer,
    BrokerContentVersionSerializer,
    BrokerContentWriteSerializer,
    ContentEnquiryCreateSerializer,
    ContentEnquirySerializer,
    ContentReportCreateSerializer,
    ContentReportSerializer,
    ContentTakedownSerializer,
    CustomerFollowedPublisherSerializer,
    CustomerSavedContentSerializer,
    PublicContentSerializer,
    PublicPublisherSerializer,
    PublicPublisherSummarySerializer,
)
from .services import (
    assert_content_moderator,
    create_content,
    create_enquiry,
    create_report,
    follow_publisher,
    public_content_queryset,
    record_content_analytics,
    review_report,
    save_content,
    submit_content,
    transition_content,
    update_content,
    withdraw_content,
)


def paginated_response(view, queryset, serializer_class):
    page = view.paginate_queryset(queryset)
    if page is not None:
        return view.get_paginated_response(serializer_class(page, many=True).data)
    return Response(serializer_class(queryset, many=True).data)


class BrokerContentViewSet(viewsets.ModelViewSet):
    serializer_class = BrokerContentSerializer
    permission_classes = [IsAuthenticated, IsBrokerAuthor]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["status", "content_type", "insurer", "risk_level"]
    search_fields = ["title", "summary", "body"]
    ordering_fields = ["title", "status", "published_at", "created_at", "updated_at"]
    ordering = ["-created_at"]

    def get_queryset(self):
        broker = broker_for_user(self.request.user)
        if not broker:
            return BrokerContent.objects.none()
        return BrokerContent.objects.filter(broker=broker).select_related(
            "broker", "insurer", "product", "deal", "catalog_product"
        )

    def create(self, request, *args, **kwargs):
        broker = broker_for_user(request.user)
        serializer = BrokerContentWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        content = create_content(broker, request.user, serializer.validated_data, request=request)
        return Response(
            BrokerContentSerializer(content, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        content = self.get_object()
        serializer = BrokerContentWriteSerializer(content, data=request.data, partial=False)
        serializer.is_valid(raise_exception=True)
        content = update_content(
            content, broker_for_user(request.user), request.user, serializer.validated_data, request=request
        )
        return Response(BrokerContentSerializer(content, context={"request": request}).data)

    def partial_update(self, request, *args, **kwargs):
        content = self.get_object()
        serializer = BrokerContentWriteSerializer(content, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        content = update_content(
            content, broker_for_user(request.user), request.user, serializer.validated_data, request=request
        )
        return Response(BrokerContentSerializer(content, context={"request": request}).data)

    def destroy(self, request, *args, **kwargs):
        content = self.get_object()
        broker = broker_for_user(request.user)
        if content.status in {
            BrokerContent.Status.DRAFT,
            BrokerContent.Status.SUBMITTED,
            BrokerContent.Status.INFORMATION_REQUIRED,
            BrokerContent.Status.REJECTED,
        }:
            log_action(
                request.user,
                "broker_content.deleted",
                entity=content,
                changes={"title": content.title, "status": content.status},
                request=request,
            )
            content.delete()
        else:
            withdraw_content(content, broker, request.user, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        content = self.get_object()
        content = submit_content(content, broker_for_user(request.user), request.user, request=request)
        return Response(BrokerContentSerializer(content, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        content = self.get_object()
        content = withdraw_content(content, broker_for_user(request.user), request.user, request=request)
        return Response(BrokerContentSerializer(content, context={"request": request}).data)

    @action(detail=True, methods=["get"])
    def versions(self, request, pk=None):
        content = self.get_object()
        return paginated_response(
            self, content.versions.all(), BrokerContentVersionSerializer
        )

    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        content = self.get_object()
        return paginated_response(
            self, content.moderation_events.all(), BrokerContentModerationEventSerializer
        )


class CustomerSavedContentViewSet(viewsets.ModelViewSet):
    serializer_class = CustomerSavedContentSerializer
    permission_classes = [IsCustomer]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        return CustomerSavedContent.objects.filter(customer=self.request.user).select_related(
            "content", "content__broker", "content__insurer"
        )

    def create(self, request, *args, **kwargs):
        content = get_object_or_404(public_content_queryset(), pk=request.data.get("content"))
        saved, created = save_content(request.user, content, request=request)
        return Response(
            CustomerSavedContentSerializer(saved, context={"request": request}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class CustomerFollowedPublisherViewSet(viewsets.ModelViewSet):
    serializer_class = CustomerFollowedPublisherSerializer
    permission_classes = [IsCustomer]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        return CustomerFollowedPublisher.objects.filter(customer=self.request.user).select_related("broker")

    def create(self, request, *args, **kwargs):
        broker = get_object_or_404(
            BrokerProfile.objects.filter(status=BrokerProfile.Status.VERIFIED),
            pk=request.data.get("broker"),
        )
        followed, created = follow_publisher(request.user, broker, request=request)
        return Response(
            CustomerFollowedPublisherSerializer(followed, context={"request": request}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class CustomerContentEnquiryViewSet(viewsets.ModelViewSet):
    serializer_class = ContentEnquirySerializer
    permission_classes = [IsCustomer]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return ContentEnquiry.objects.filter(customer=self.request.user).select_related(
            "content", "broker", "insurer"
        )

    def get_serializer_class(self):
        if self.action == "create":
            return ContentEnquiryCreateSerializer
        return ContentEnquirySerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        content = get_object_or_404(public_content_queryset(), pk=values["content"].pk)
        enquiry = create_enquiry(
            request.user,
            content,
            values.get("subject", ""),
            values["message"],
            request=request,
        )
        return Response(
            ContentEnquirySerializer(enquiry, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class AdminBrokerContentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = BrokerContentSerializer
    permission_classes = [IsPlatformAdmin]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["status", "content_type", "broker", "insurer", "risk_level"]
    search_fields = ["title", "summary", "body", "broker__display_name"]
    ordering_fields = ["title", "status", "created_at", "published_at"]

    def get_queryset(self):
        return BrokerContent.objects.all().select_related(
            "broker", "insurer", "product", "deal", "catalog_product"
        )

    def _moderate(self, request, action_name):
        content = self.get_object()
        assert_content_moderator(request.user, content)
        reason = request.data.get("reason", "")
        if action_name in {"reject", "request_information", "take_down"} and not reason:
            raise ValidationError("A reason is required for this action.")
        report = None
        if action_name == "take_down" and request.data.get("report"):
            report = ContentReport.objects.filter(pk=request.data["report"], content=content).first()
            if report is None:
                raise ValidationError("Report does not belong to this content.")
        content = transition_content(
            content, action_name, actor=request.user, reason=reason, report=report, request=request
        )
        return Response(BrokerContentSerializer(content, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="start-review")
    def start_review(self, request, pk=None):
        return self._moderate(request, "start_review")

    @action(detail=True, methods=["post"], url_path="request-information")
    def request_information(self, request, pk=None):
        return self._moderate(request, "request_information")

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._moderate(request, "approve")

    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        return self._moderate(request, "publish")

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._moderate(request, "reject")

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        return self._moderate(request, "suspend")

    @action(detail=True, methods=["post"])
    def expire(self, request, pk=None):
        return self._moderate(request, "expire")

    @action(detail=True, methods=["post"], url_path="take-down")
    def take_down(self, request, pk=None):
        return self._moderate(request, "take_down")

    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        return self._moderate(request, "restore")


class AdminContentReportViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AdminContentReportSerializer
    permission_classes = [IsPlatformAdmin]
    filterset_fields = ["status", "reason", "content"]
    ordering_fields = ["created_at", "status"]

    def get_queryset(self):
        return ContentReport.objects.all().select_related("content", "reporter", "reviewed_by")

    def _review(self, request, action_name):
        report = self.get_object()
        assert_content_moderator(request.user, report.content)
        report = review_report(
            report, request.user, action_name, notes=request.data.get("notes", ""), request=request
        )
        return Response(AdminContentReportSerializer(report, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        return self._review(request, "review")

    @action(detail=True, methods=["post"])
    def dismiss(self, request, pk=None):
        return self._review(request, "dismiss")


class AdminContentTakedownViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ContentTakedownSerializer
    permission_classes = [IsPlatformAdmin]
    filterset_fields = ["content", "report"]
    ordering_fields = ["created_at"]

    def get_queryset(self):
        return ContentTakedown.objects.all().select_related("content", "report", "actor")


class AdminContentEnquiryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AdminContentEnquirySerializer
    permission_classes = [IsPlatformAdmin]
    filterset_fields = ["status", "content", "broker", "insurer"]
    ordering_fields = ["created_at", "status"]

    def get_queryset(self):
        return ContentEnquiry.objects.all().select_related("content", "customer", "broker", "insurer")


class PublicContentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PublicContentSerializer
    permission_classes = [AllowAny]
    lookup_field = "slug"
    lookup_url_kwarg = "slug"
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["content_type", "broker", "insurer", "product", "deal", "catalog_product"]
    search_fields = ["title", "summary", "body", "broker__display_name"]
    ordering_fields = ["published_at", "title"]
    ordering = ["-published_at"]

    def get_queryset(self):
        return public_content_queryset()

    def retrieve(self, request, *args, **kwargs):
        content = self.get_object()
        record_content_analytics(
            "content_view",
            content,
            request=request,
            user=request.user if request.user.is_authenticated else None,
        )
        return super().retrieve(request, *args, **kwargs)


class PublicPublisherViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PublicPublisherSummarySerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        public_ids = public_content_queryset().values("pk")
        return (
            BrokerProfile.objects.filter(pk__in=public_content_queryset().values("broker_id"))
            .annotate(
                public_content_count=Count(
                    "content_items", filter=Q(content_items__pk__in=public_ids), distinct=True
                )
            )
            .select_related("organization")
            .order_by("display_name")
        )

    def retrieve(self, request, *args, **kwargs):
        publisher = self.get_object()
        data = PublicPublisherSummarySerializer(publisher, context={"request": request}).data
        data["content"] = PublicContentSerializer(
            public_content_queryset().filter(broker=publisher), many=True, context={"request": request}
        ).data
        return Response(data)

    @action(detail=True, methods=["get"], url_path="content")
    def content(self, request, pk=None):
        publisher = self.get_object()
        return paginated_response(
            self,
            public_content_queryset().filter(broker=publisher),
            PublicContentSerializer,
        )


class PublicContentReportView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        content = get_object_or_404(public_content_queryset(), pk=request.data.get("content"))
        serializer = ContentReportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reporter = request.user if request.user.is_authenticated else None
        report, created = create_report(
            content,
            reporter,
            serializer.validated_data["reason"],
            serializer.validated_data.get("details", ""),
            request=request,
        )
        return Response(
            ContentReportSerializer(report, context={"request": request}).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
