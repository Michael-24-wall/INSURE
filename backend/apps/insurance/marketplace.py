from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from apps.organizations.models import Organization

from .models import InsuranceCategory, Insurer, InsurerCategoryAuthorisation, Product, ProductDeal


def published_products():
    today = timezone.now().date()
    valid_authorisation = InsurerCategoryAuthorisation.objects.filter(
        insurer_id=OuterRef("insurer_id"),
        category_id=OuterRef("line_id"),
        status=InsurerCategoryAuthorisation.Status.APPROVED,
    ).filter(
        Q(effective_from__isnull=True) | Q(effective_from__lte=today),
        Q(expires_at__isnull=True) | Q(expires_at__gte=today),
    )
    return (
        Product.objects.alive()
        .filter(
            is_active=True,
            status=Product.Status.PUBLISHED,
            line__isnull=False,
            insurer__is_active=True,
            insurer__organization__status=Organization.Status.VERIFIED,
        )
        .filter(
            Q(insurer__license_expiry_date__isnull=True)
            | Q(insurer__license_expiry_date__gte=today),
            Q(effective_from__isnull=True) | Q(effective_from__lte=today),
            Q(effective_to__isnull=True) | Q(effective_to__gte=today),
        )
        .annotate(public_authorisation_exists=Exists(valid_authorisation))
        .filter(public_authorisation_exists=True)
        .select_related("insurer", "insurer__organization", "line")
    )


def public_insurers():
    return (
        Insurer.objects.filter(
            is_active=True,
            organization__status=Organization.Status.VERIFIED,
        )
        .filter(
            Q(license_expiry_date__isnull=True)
            | Q(license_expiry_date__gte=timezone.now().date())
        )
        .select_related("organization")
        .prefetch_related("category_authorisations__category")
    )


def public_categories():
    products = published_products()
    categories = list(
        InsuranceCategory.objects.filter(is_active=True).order_by("display_order", "name")
    )
    by_line = {}
    insurer_by_line = {}
    for product in products:
        by_line.setdefault(product.line_id, []).append(product.id)
        insurer_by_line.setdefault(product.line_id, set()).add(product.insurer_id)
    for category in categories:
        category.public_product_ids = by_line.get(category.id, [])
        category.public_insurer_ids = insurer_by_line.get(category.id, set())
    return categories


def active_deals():
    now = timezone.now()
    return (
        ProductDeal.objects.filter(
            status=ProductDeal.Status.PUBLISHED,
            starts_at__lte=now,
            ends_at__gte=now,
            product__in=published_products(),
        )
        .select_related("insurer", "insurer__organization", "product", "product__line")
        .order_by("ends_at")
    )
