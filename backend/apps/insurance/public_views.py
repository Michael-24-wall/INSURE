from django.db.models import Count, Q
from apps.analytics.services import record_marketplace_event
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .marketplace import active_deals, public_categories, public_insurers, published_products
from .marketplace_serializers import (
    PublicCategorySerializer,
    PublicDealSerializer,
    PublicInsurerSerializer,
    PublicProductSerializer,
)
from .models import InsuranceCategory, Insurer


class PublicCategoryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PublicCategorySerializer
    permission_classes = [AllowAny]
    lookup_field = "slug"
    pagination_class = None

    def get_queryset(self):
        return public_categories()

    def retrieve(self, request, *args, **kwargs):
        category = next(
            (item for item in public_categories() if item.slug == kwargs["slug"]),
            None,
        )
        if category is None:
            raise Http404("Insurance category not found.")
        products = published_products().filter(line=category)
        data = self.get_serializer(category).data
        data["products"] = PublicProductSerializer(
            products, many=True, context=self.get_serializer_context()
        ).data
        data["insurers"] = PublicInsurerSerializer(
            public_insurers().filter(category_authorisations__category=category).distinct(),
            many=True,
            context=self.get_serializer_context(),
        ).data
        return Response(data)


class PublicInsurerViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PublicInsurerSerializer
    permission_classes = [AllowAny]
    lookup_field = "organization__slug"
    lookup_url_kwarg = "slug"
    pagination_class = None

    def get_queryset(self):
        return public_insurers().annotate(
            public_product_count=Count(
                "products",
                filter=Q(
                    products__id__in=published_products().values("id"),
                ),
                distinct=True,
            )
        )

    def retrieve(self, request, *args, **kwargs):
        insurer = get_object_or_404(
            self.get_queryset(), organization__slug=kwargs["slug"]
        )
        record_marketplace_event(
            "insurer_view", request=request, insurer=insurer,
            metadata={"organization_slug": insurer.organization.slug},
        )
        data = self.get_serializer(insurer).data
        data["products"] = PublicProductSerializer(
            published_products().filter(insurer=insurer),
            many=True,
            context=self.get_serializer_context(),
        ).data
        data["deals"] = PublicDealSerializer(
            active_deals().filter(insurer=insurer),
            many=True,
            context=self.get_serializer_context(),
        ).data
        return Response(data)


class PublicProductViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PublicProductSerializer
    permission_classes = [AllowAny]
    filterset_fields = ["line", "insurer", "is_featured"]
    search_fields = ["name", "code", "description", "insurer__display_name", "line__name"]
    ordering_fields = ["name", "minimum_premium", "published_at", "updated_at"]

    def retrieve(self, request, *args, **kwargs):
        product = self.get_object()
        record_marketplace_event(
            "product_view", request=request, product=product,
            metadata={"line_slug": product.line.slug if product.line_id else ""},
        )
        return super().retrieve(request, *args, **kwargs)

    def get_queryset(self):
        qs = published_products()
        line = self.request.query_params.get("line_slug")
        if line:
            qs = qs.filter(line__slug=line)
        insurer = self.request.query_params.get("insurer_slug")
        if insurer:
            qs = qs.filter(insurer__organization__slug=insurer)
        pricing = self.request.query_params.get("pricing_mode")
        if pricing:
            qs = qs.filter(pricing_mode=pricing)
        return qs.order_by("-is_featured", "name")


class PublicDealViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PublicDealSerializer
    permission_classes = [AllowAny]
    pagination_class = None

    def get_queryset(self):
        return active_deals()

    def retrieve(self, request, *args, **kwargs):
        deal = self.get_object()
        record_marketplace_event(
            "deal_view", request=request, deal=deal,
            metadata={"discount_type": deal.discount_type},
        )
        return super().retrieve(request, *args, **kwargs)


class PublicMarketplaceSummaryView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        categories = public_categories()
        products = published_products()
        insurers = public_insurers().annotate(
            public_product_count=Count(
                "products",
                filter=Q(products__id__in=products.values("id")),
                distinct=True,
            )
        )
        featured = products.filter(is_featured=True)[:6]
        if not featured:
            featured = products.order_by("-published_at")[:6]
        return Response(
            {
                "categories": PublicCategorySerializer(
                    categories, many=True, context={"request": request}
                ).data,
                "featured_products": PublicProductSerializer(
                    featured, many=True, context={"request": request}
                ).data,
                "insurers": PublicInsurerSerializer(
                    insurers[:8], many=True, context={"request": request}
                ).data,
                "deals": PublicDealSerializer(
                    active_deals()[:6], many=True, context={"request": request}
                ).data,
                "stats": {
                    "categories": len(categories),
                    "live_categories": sum(1 for category in categories if category.is_live),
                    "published_products": products.count(),
                    "verified_insurers": public_insurers().count(),
                },
            }
        )
