"""Insurer verification, product publication and compliance lifecycle services."""
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.services import log_action
from apps.notifications.services import notify_many
from apps.organizations.models import Membership, Organization, OrganizationStatusHistory

from .models import (
    Insurer,
    InsurerApplication,
    InsurerCategoryAuthorisation,
    InsurerDocument,
    InsurerStatusHistory,
    Product,
    ProductDeal,
    ProductDealStatusHistory,
    ProductVersion,
)


def required_document_types():
    return {
        InsurerDocument.DocumentType.CERTIFICATE_OF_INCORPORATION,
        InsurerDocument.DocumentType.IRA_LICENSE,
        InsurerDocument.DocumentType.REPRESENTATIVE_ID,
    }


def _notify_members(application, title, message):
    users = [
        membership.user
        for membership in Membership.objects.filter(
            organization=application.organization,
            is_active=True,
            status=Membership.Status.ACTIVE,
        ).select_related("user")
    ]
    notify_many(users, title, message, "organization", "/provider/onboarding")


def _write_org_history(application, from_status, actor, notes):
    target = application.organization.status
    OrganizationStatusHistory.objects.create(
        organization=application.organization,
        from_status=from_status,
        to_status=target,
        changed_by=actor,
        notes=notes,
    )


def _set_application_status(application, status, actor, reason="", **fields):
    old_status = application.status
    application.status = status
    application.status_reason = reason
    for key, value in fields.items():
        setattr(application, key, value)
    application.save()
    InsurerStatusHistory.objects.create(
        application=application,
        from_status=old_status,
        to_status=status,
        changed_by=actor,
        notes=reason,
    )
    return old_status


def _sync_organization(application, actor, reason=""):
    org = application.organization
    old_status = org.status
    if application.status == InsurerApplication.Status.APPROVED:
        org.status = Organization.Status.VERIFIED
        org.verified_at = application.approved_at or timezone.now()
        org.verified_by = application.approved_by or actor
        org.rejection_reason = ""
    elif application.status in {
        InsurerApplication.Status.SUSPENDED,
        InsurerApplication.Status.EXPIRED,
    }:
        org.status = Organization.Status.SUSPENDED
    elif application.status == InsurerApplication.Status.REJECTED:
        org.status = Organization.Status.REJECTED
        org.rejection_reason = reason
    elif application.status == InsurerApplication.Status.INFORMATION_REQUIRED:
        org.status = Organization.Status.MORE_INFO
        org.rejection_reason = reason
    else:
        org.status = Organization.Status.PENDING
    org.save()
    if old_status != org.status:
        _write_org_history(application, old_status, actor, reason)


def _ensure_insurer(application):
    org = application.organization
    insurer, _ = Insurer.objects.get_or_create(
        organization=org,
        defaults={
            "display_name": org.name,
            "license_number": application.license_number or org.registration_number,
        },
    )
    insurer.display_name = application.trading_name or application.company_name or org.name
    insurer.license_number = application.license_number or application.regulator_reference or org.registration_number
    insurer.license_expiry_date = application.license_expiry_date
    insurer.description = application.description or org.description
    insurer.is_active = True
    insurer.save()
    return insurer


def _sync_authorisations(application, insurer, actor, status):
    selected = list(application.interested_categories.all())
    selected_ids = {category.id for category in selected}
    if status == InsurerCategoryAuthorisation.Status.APPROVED:
        for category in selected:
            InsurerCategoryAuthorisation.objects.update_or_create(
                insurer=insurer,
                category=category,
                defaults={
                    "status": status,
                    "regulator_reference": application.regulator_reference,
                    "effective_from": application.license_issue_date or timezone.now().date(),
                    "expires_at": application.license_expiry_date,
                    "approved_by": actor,
                    "approved_at": timezone.now(),
                    "notes": "Authorised through platform verification.",
                },
            )
        insurer.category_authorisations.exclude(category_id__in=selected_ids).update(
            status=InsurerCategoryAuthorisation.Status.EXPIRED
        )
    else:
        insurer.category_authorisations.update(status=status)


def _validate_approval(application):
    missing = []
    if not application.registration_number:
        missing.append("company registration number")
    if not (application.regulator_reference or application.license_number):
        missing.append("regulatory licence reference")
    if not application.license_expiry_date:
        missing.append("licence expiry date")
    elif application.license_expiry_date < timezone.now().date():
        raise ValidationError("The regulatory licence has expired and cannot be approved.")
    if not application.representative_name or not application.representative_email:
        missing.append("authorised representative details")
    if not application.interested_categories.exists():
        missing.append("at least one insurance class")
    uploaded = {
        document.document_type
        for document in application.documents.all()
        if document.status == InsurerDocument.Status.VERIFIED
    }
    for document_type in required_document_types() - uploaded:
        missing.append(dict(InsurerDocument.DocumentType.choices)[document_type])
    if missing:
        raise ValidationError(
            "The application is incomplete: " + ", ".join(missing) + "."
        )


def _submission_missing(application):
    missing = []
    if not application.registration_number:
        missing.append("company registration number")
    if not (application.regulator_reference or application.license_number):
        missing.append("regulatory licence reference")
    if not application.license_expiry_date:
        missing.append("licence expiry date")
    elif application.license_expiry_date < timezone.now().date():
        missing.append("valid (unexpired) licence")
    if not application.representative_name or not application.representative_email:
        missing.append("authorised representative details")
    if not application.interested_categories.exists():
        missing.append("at least one insurance class")
    uploaded = set(application.documents.values_list("document_type", flat=True))
    for document_type in required_document_types() - uploaded:
        missing.append(dict(InsurerDocument.DocumentType.choices)[document_type])
    return missing


@transaction.atomic
def submit_insurer_application(application, actor):
    if application.status not in {
        InsurerApplication.Status.DRAFT,
        InsurerApplication.Status.INFORMATION_REQUIRED,
        InsurerApplication.Status.REJECTED,
    }:
        raise ValidationError("This application cannot be submitted from its current status.")
    missing = _submission_missing(application)
    if missing:
        raise ValidationError("Complete the application: " + ", ".join(missing) + ".")
    was_resubmission = application.status in {
        InsurerApplication.Status.INFORMATION_REQUIRED,
        InsurerApplication.Status.REJECTED,
    }
    _set_application_status(
        application,
        InsurerApplication.Status.RESUBMITTED if was_resubmission else InsurerApplication.Status.SUBMITTED,
        actor,
        "",
        submitted_at=timezone.now(),
        submitted_by=actor,
    )
    application.documents.filter(
        status__in=[
            InsurerDocument.Status.REJECTED,
            InsurerDocument.Status.REPLACEMENT_REQUIRED,
        ]
    ).update(status=InsurerDocument.Status.PENDING)
    _sync_organization(application, actor)
    from apps.accounts.models import User

    admins = User.objects.filter(role__in=[User.Role.ADMIN, User.Role.SUPER_ADMIN], is_active=True)
    notify_many(
        admins,
        "Insurer application submitted",
        f"{application.company_name} submitted {application.application_number} for verification.",
        "organization",
        "/admin/verification",
    )
    _notify_members(
        application,
        "Application submitted",
        f"Reference {application.application_number}. The platform will review your regulatory evidence.",
    )
    log_action(actor, "insurer_application.submitted", application)
    return application


@transaction.atomic
def transition_insurer_application(application, action, actor, reason="", regulator_reference="", effective_from=None):
    current = application.status
    if action == "start_review":
        if current not in {InsurerApplication.Status.SUBMITTED, InsurerApplication.Status.RESUBMITTED}:
            raise ValidationError("Only submitted applications can enter review.")
        _set_application_status(
            application,
            InsurerApplication.Status.UNDER_REVIEW,
            actor,
            reason,
            reviewed_at=timezone.now(),
            reviewed_by=actor,
        )
        _sync_organization(application, actor, reason)
        _notify_members(application, "Insurer application under review", f"{application.company_name} is now under review.")
    elif action == "request_information":
        if not reason:
            raise ValidationError({"reason": "Explain what information is required."})
        if current not in {
            InsurerApplication.Status.SUBMITTED,
            InsurerApplication.Status.RESUBMITTED,
            InsurerApplication.Status.UNDER_REVIEW,
        }:
            raise ValidationError("Information can only be requested during review.")
        _set_application_status(
            application,
            InsurerApplication.Status.INFORMATION_REQUIRED,
            actor,
            reason,
            reviewed_at=timezone.now(),
            reviewed_by=actor,
        )
        _sync_organization(application, actor, reason)
        _notify_members(application, "More information required", reason)
    elif action == "approve":
        if current not in {
            InsurerApplication.Status.SUBMITTED,
            InsurerApplication.Status.RESUBMITTED,
            InsurerApplication.Status.UNDER_REVIEW,
        }:
            raise ValidationError("This application cannot be approved from its current status.")
        _validate_approval(application)
        now = timezone.now()
        if regulator_reference:
            application.regulator_reference = regulator_reference
        _set_application_status(
            application,
            InsurerApplication.Status.APPROVED,
            actor,
            reason or "Regulatory evidence and company documents verified.",
            reviewed_at=now,
            reviewed_by=application.reviewed_by or actor,
            approved_at=now,
            approved_by=actor,
        )
        insurer = _ensure_insurer(application)
        _sync_authorisations(application, insurer, actor, InsurerCategoryAuthorisation.Status.APPROVED)
        _sync_organization(application, actor, reason)
        _notify_members(
            application,
            "Insurer application approved",
            f"{application.company_name} is verified. You can now submit products for review.",
        )
    elif action == "reject":
        if not reason:
            raise ValidationError({"reason": "Provide a rejection reason."})
        if current in {InsurerApplication.Status.SUSPENDED, InsurerApplication.Status.EXPIRED}:
            raise ValidationError("Suspended or expired applications are not rejected.")
        _set_application_status(
            application,
            InsurerApplication.Status.REJECTED,
            actor,
            reason,
            reviewed_at=timezone.now(),
            reviewed_by=actor,
        )
        insurer = getattr(application.organization, "insurer_profile", None)
        if insurer:
            insurer.is_active = False
            insurer.save(update_fields=["is_active"])
            _sync_authorisations(application, insurer, actor, InsurerCategoryAuthorisation.Status.SUSPENDED)
        _sync_organization(application, actor, reason)
        _notify_members(application, "Insurer application rejected", reason)
    elif action == "suspend":
        if current != InsurerApplication.Status.APPROVED:
            raise ValidationError("Only approved insurers can be suspended.")
        if not reason:
            raise ValidationError({"reason": "Provide a suspension reason."})
        _set_application_status(
            application,
            InsurerApplication.Status.SUSPENDED,
            actor,
            reason,
            suspended_at=timezone.now(),
        )
        insurer = application.organization.insurer_profile
        insurer.is_active = False
        insurer.save(update_fields=["is_active"])
        _sync_authorisations(application, insurer, actor, InsurerCategoryAuthorisation.Status.SUSPENDED)
        _sync_organization(application, actor, reason)
        _notify_members(application, "Insurer suspended", reason)
    elif action == "reinstate":
        if current not in {InsurerApplication.Status.SUSPENDED, InsurerApplication.Status.EXPIRED}:
            raise ValidationError("Only suspended or expired insurers can be reinstated.")
        if application.license_expiry_date and application.license_expiry_date < timezone.now().date():
            raise ValidationError("Renew the regulatory licence before reinstating this insurer.")
        now = timezone.now()
        _set_application_status(
            application,
            InsurerApplication.Status.APPROVED,
            actor,
            reason or "Insurer reinstated after compliance review.",
            suspended_at=None,
            approved_at=now,
            approved_by=actor,
        )
        insurer = _ensure_insurer(application)
        _sync_authorisations(application, insurer, actor, InsurerCategoryAuthorisation.Status.APPROVED)
        _sync_organization(application, actor, reason)
        _notify_members(application, "Insurer reinstated", "Your organisation can publish products again.")
    elif action == "expire":
        if current not in {InsurerApplication.Status.APPROVED, InsurerApplication.Status.SUSPENDED}:
            raise ValidationError("This application cannot be expired.")
        if not reason:
            raise ValidationError({"reason": "Record the expiry or renewal status reason."})
        _set_application_status(
            application,
            InsurerApplication.Status.EXPIRED,
            actor,
            reason or "Regulatory licence expired.",
            suspended_at=timezone.now(),
        )
        insurer = getattr(application.organization, "insurer_profile", None)
        if insurer:
            insurer.is_active = False
            insurer.save(update_fields=["is_active"])
            _sync_authorisations(application, insurer, actor, InsurerCategoryAuthorisation.Status.EXPIRED)
        _sync_organization(application, actor, reason)
        _notify_members(application, "Insurer licence expired", "Products are no longer publishable.")
    else:
        raise ValidationError({"action": "Unsupported verification action."})

    log_action(
        actor,
        f"insurer_application.{action}",
        application,
        changes={"status": application.status, "reason": reason},
    )
    return application


def record_product_version(product, actor, summary=""):
    ProductVersion.objects.update_or_create(
        product=product,
        version_number=product.version,
        defaults={
            "status": product.status,
            "snapshot": product.snapshot(),
            "change_summary": summary,
            "changed_by": actor,
        },
    )


def _approved_application(product):
    application = getattr(product.insurer.organization, "insurer_application", None)
    if not application or application.status != InsurerApplication.Status.APPROVED:
        raise ValidationError("The insurer must be approved before submitting products.")
    return application


def _product_authorisation(product):
    if not product.line_id:
        raise ValidationError({"line": "Choose an insurance line."})
    auth = product.insurer.category_authorisations.filter(category_id=product.line_id).first()
    if not auth or not auth.is_valid:
        raise ValidationError("Your organisation is not authorised for this insurance class.")
    return auth


def _validate_product_submission(product):
    missing = []
    if not product.name:
        missing.append("name")
    if not product.code:
        missing.append("code")
    if not product.line_id:
        missing.append("insurance line")
    if product.line and product.line.slug == "motor" and not product.category:
        missing.append("motor cover type")
    if not product.description:
        missing.append("description")
    if missing:
        raise ValidationError("Complete the product before submitting: " + ", ".join(missing) + ".")
    _approved_application(product)
    _product_authorisation(product)


@transaction.atomic
def submit_product(product, actor):
    if product.status not in {
        Product.Status.DRAFT,
        Product.Status.INFORMATION_REQUIRED,
        Product.Status.REJECTED,
        Product.Status.WITHDRAWN,
    }:
        raise ValidationError("This product cannot be submitted from its current status.")
    _validate_product_submission(product)
    product.status = Product.Status.SUBMITTED
    product.submitted_at = timezone.now()
    product.is_active = False
    product.rejection_reason = ""
    product.save()
    record_product_version(product, actor, "Submitted for review")
    log_action(actor, "product.submitted", product)
    return product


@transaction.atomic
def approve_product(product, actor, reason=""):
    if product.status not in {Product.Status.SUBMITTED, Product.Status.UNDER_REVIEW}:
        raise ValidationError("Only submitted products can be approved.")
    _product_authorisation(product)
    product.status = Product.Status.APPROVED
    product.reviewed_at = timezone.now()
    product.approved_by = actor
    product.rejection_reason = ""
    product.save()
    record_product_version(product, actor, reason or "Approved")
    log_action(actor, "product.approved", product)
    return product


@transaction.atomic
def publish_product(product, actor):
    if product.status != Product.Status.APPROVED:
        raise ValidationError("Only approved products can be published.")
    _product_authorisation(product)
    product.status = Product.Status.PUBLISHED
    product.is_active = True
    product.published_at = timezone.now()
    if not product.effective_from:
        product.effective_from = timezone.now().date()
    product.save()
    record_product_version(product, actor, "Published")
    log_action(actor, "product.published", product)
    return product


@transaction.atomic
def reject_product(product, actor, reason):
    if not reason:
        raise ValidationError({"reason": "Provide a rejection reason."})
    if product.status not in {Product.Status.SUBMITTED, Product.Status.UNDER_REVIEW}:
        raise ValidationError("Only products in review can be rejected.")
    product.status = Product.Status.REJECTED
    product.is_active = False
    product.rejection_reason = reason
    product.reviewed_at = timezone.now()
    product.save()
    record_product_version(product, actor, reason)
    log_action(actor, "product.rejected", product, changes={"reason": reason})
    return product


@transaction.atomic
def suspend_product(product, actor, reason):
    if not reason:
        raise ValidationError({"reason": "Provide a suspension reason."})
    if product.status not in {Product.Status.APPROVED, Product.Status.PUBLISHED}:
        raise ValidationError("Only approved or published products can be suspended.")
    product.status = Product.Status.SUSPENDED
    product.is_active = False
    product.rejection_reason = reason
    product.save()
    record_product_version(product, actor, reason)
    log_action(actor, "product.suspended", product, changes={"reason": reason})
    return product


@transaction.atomic
def expire_product(product, actor, reason):
    if not reason:
        raise ValidationError({"reason": "Record the expiry reason."})
    if product.status not in {Product.Status.APPROVED, Product.Status.PUBLISHED, Product.Status.SUSPENDED}:
        raise ValidationError("This product cannot be expired from its current status.")
    product.status = Product.Status.EXPIRED
    product.is_active = False
    product.rejection_reason = reason
    product.save()
    record_product_version(product, actor, reason)
    log_action(actor, "product.expired", product, changes={"reason": reason})
    return product


@transaction.atomic
def request_info_product(product, actor, reason):
    if not reason:
        raise ValidationError({"reason": "Explain what information is required."})
    if product.status not in {Product.Status.SUBMITTED, Product.Status.UNDER_REVIEW}:
        raise ValidationError("Information can only be requested while the product is in review.")
    product.status = Product.Status.INFORMATION_REQUIRED
    product.rejection_reason = reason
    product.is_active = False
    product.save()
    record_product_version(product, actor, reason)
    log_action(actor, "product.information_requested", product, changes={"reason": reason})
    return product


def _record_deal_history(deal, actor, from_status, reason=""):
    ProductDealStatusHistory.objects.create(
        deal=deal,
        from_status=from_status,
        to_status=deal.status,
        reason=reason,
        changed_by=actor,
    )


def _assert_deal_visible_product(deal):
    if (
        deal.product.status != Product.Status.PUBLISHED
        or not deal.product.is_marketplace_visible
        or deal.product.insurer_id != deal.insurer_id
    ):
        raise ValidationError("The deal must reference a published, authorised product owned by this insurer.")


@transaction.atomic
def mark_deal_changed(deal, actor, reason="Approved deal changed and requires reapproval"):
    from_status = deal.status
    deal.status = ProductDeal.Status.UNDER_REVIEW
    deal.published_at = None
    deal.rejection_reason = ""
    deal.save()
    _record_deal_history(deal, actor, from_status, reason)
    log_action(actor, "product_deal.review_required", deal, changes={"reason": reason})
    return deal


@transaction.atomic
def submit_deal(deal, actor):
    if deal.status not in {
        ProductDeal.Status.DRAFT,
        ProductDeal.Status.INFORMATION_REQUIRED,
        ProductDeal.Status.REJECTED,
        ProductDeal.Status.WITHDRAWN,
    }:
        raise ValidationError("This deal cannot be submitted from its current status.")
    _assert_deal_visible_product(deal)
    if deal.ends_at <= timezone.now():
        raise ValidationError("The deal end must be in the future.")
    from_status = deal.status
    deal.status = ProductDeal.Status.SUBMITTED
    deal.submitted_at = timezone.now()
    deal.rejection_reason = ""
    deal.save()
    _record_deal_history(deal, actor, from_status, "Submitted for review")
    log_action(actor, "product_deal.submitted", deal)
    return deal


@transaction.atomic
def start_review_deal(deal, actor):
    if deal.status != ProductDeal.Status.SUBMITTED:
        raise ValidationError("Only submitted deals can enter review.")
    from_status = deal.status
    deal.status = ProductDeal.Status.UNDER_REVIEW
    deal.reviewed_at = timezone.now()
    deal.save()
    _record_deal_history(deal, actor, from_status, "Review started")
    log_action(actor, "product_deal.review_started", deal)
    return deal


@transaction.atomic
def request_info_deal(deal, actor, reason):
    if not reason:
        raise ValidationError({"reason": "Explain what information is required."})
    if deal.status not in {ProductDeal.Status.SUBMITTED, ProductDeal.Status.UNDER_REVIEW}:
        raise ValidationError("Information can only be requested while the deal is in review.")
    from_status = deal.status
    deal.status = ProductDeal.Status.INFORMATION_REQUIRED
    deal.rejection_reason = reason
    deal.reviewed_at = timezone.now()
    deal.save()
    _record_deal_history(deal, actor, from_status, reason)
    log_action(actor, "product_deal.information_requested", deal, changes={"reason": reason})
    return deal


@transaction.atomic
def approve_deal(deal, actor, reason=""):
    if deal.status not in {ProductDeal.Status.SUBMITTED, ProductDeal.Status.UNDER_REVIEW}:
        raise ValidationError("Only deals in review can be approved.")
    _assert_deal_visible_product(deal)
    from_status = deal.status
    deal.status = ProductDeal.Status.APPROVED
    deal.reviewed_at = timezone.now()
    deal.approved_by = actor
    deal.rejection_reason = ""
    deal.save()
    _record_deal_history(deal, actor, from_status, reason or "Approved")
    log_action(actor, "product_deal.approved", deal)
    return deal


@transaction.atomic
def publish_deal(deal, actor):
    if deal.status != ProductDeal.Status.APPROVED:
        raise ValidationError("Only approved deals can be published.")
    if deal.ends_at <= timezone.now():
        raise ValidationError("The deal has already ended.")
    _assert_deal_visible_product(deal)
    from_status = deal.status
    deal.status = ProductDeal.Status.PUBLISHED
    deal.published_at = timezone.now()
    deal.save()
    _record_deal_history(deal, actor, from_status, "Published")
    log_action(actor, "product_deal.published", deal)
    return deal


@transaction.atomic
def reject_deal(deal, actor, reason):
    if not reason:
        raise ValidationError({"reason": "Provide a rejection reason."})
    if deal.status not in {ProductDeal.Status.SUBMITTED, ProductDeal.Status.UNDER_REVIEW}:
        raise ValidationError("Only deals in review can be rejected.")
    from_status = deal.status
    deal.status = ProductDeal.Status.REJECTED
    deal.rejection_reason = reason
    deal.reviewed_at = timezone.now()
    deal.save()
    _record_deal_history(deal, actor, from_status, reason)
    log_action(actor, "product_deal.rejected", deal, changes={"reason": reason})
    return deal


@transaction.atomic
def suspend_deal(deal, actor, reason):
    if not reason:
        raise ValidationError({"reason": "Provide a suspension reason."})
    if deal.status not in {ProductDeal.Status.APPROVED, ProductDeal.Status.PUBLISHED}:
        raise ValidationError("Only approved or published deals can be suspended.")
    from_status = deal.status
    deal.status = ProductDeal.Status.SUSPENDED
    deal.rejection_reason = reason
    deal.save()
    _record_deal_history(deal, actor, from_status, reason)
    log_action(actor, "product_deal.suspended", deal, changes={"reason": reason})
    return deal


@transaction.atomic
def expire_deal(deal, actor, reason="Regulatory or product validity expired."):
    if deal.status in {ProductDeal.Status.EXPIRED, ProductDeal.Status.WITHDRAWN, ProductDeal.Status.REJECTED}:
        return deal
    from_status = deal.status
    deal.status = ProductDeal.Status.EXPIRED
    deal.rejection_reason = reason
    deal.save()
    _record_deal_history(deal, actor, from_status, reason)
    log_action(actor, "product_deal.expired", deal, changes={"reason": reason})
    return deal


@transaction.atomic
def withdraw_deal(deal, actor):
    if deal.status in {ProductDeal.Status.WITHDRAWN, ProductDeal.Status.EXPIRED}:
        raise ValidationError("This deal can no longer be withdrawn.")
    from_status = deal.status
    deal.status = ProductDeal.Status.WITHDRAWN
    deal.save()
    _record_deal_history(deal, actor, from_status, "Withdrawn")
    log_action(actor, "product_deal.withdrawn", deal)
    return deal


@transaction.atomic
def refresh_compliance():
    today = timezone.now().date()
    now = timezone.now()
    expired_applications = InsurerApplication.objects.filter(
        status=InsurerApplication.Status.APPROVED,
        license_expiry_date__lt=today,
    )
    for application in expired_applications:
        transition_insurer_application(
            application,
            "expire",
            application.reviewed_by or application.approved_by,
            "Regulatory licence expired.",
        )

    InsurerCategoryAuthorisation.objects.filter(
        status=InsurerCategoryAuthorisation.Status.APPROVED,
        expires_at__lt=today,
    ).update(status=InsurerCategoryAuthorisation.Status.EXPIRED)

    for product in Product.objects.filter(
        status=Product.Status.PUBLISHED,
        effective_to__lt=today,
    ):
        product.status = Product.Status.EXPIRED
        product.is_active = False
        product.save(update_fields=["status", "is_active", "updated_at"])
        record_product_version(product, None, "Product validity expired")
        log_action(None, "product.expired", product, changes={"reason": "Product validity expired."})

    for deal in ProductDeal.objects.filter(
        status=ProductDeal.Status.PUBLISHED,
        ends_at__lt=now,
    ):
        expire_deal(deal, None, "Promotion validity ended.")
