from datetime import timedelta

from django.db.models import Count
from django.utils import timezone

from apps.analytics.models import MarketplaceEvent
from apps.audit.models import AuditLog
from apps.broker_network.models import (
    BrokerApplication,
    BrokerDocument,
    BrokerProfile,
    InsurerBrokerAppointment,
    InsurerBrokerAppointmentHistory,
)
from apps.claims.models import Claim
from apps.integrations.models import Integration, IntegrationLog, WebhookEvent
from apps.insurance.models import Application, Insurer, InsurerApplication, InsurerDocument, Policy, Product, ProductDeal
from apps.insurer_crm.models import ApplicationDocumentRequest
from apps.organizations.models import Organization

from .filters import apply_datetime_filter
from .metric_definitions import METRIC_DEFINITIONS
from .phase5_common import chart, kpi, monthly_series, payload, table


def _monthly_combined(event_qs, audit_qs):
    events = {row["label"]: row["count"] for row in monthly_series(event_qs, "created_at")}
    audits = {row["label"]: row["count"] for row in monthly_series(audit_qs, "created_at")}
    labels = sorted(set(events) | set(audits))
    return [{"label": label, "events": events.get(label, 0), "audit_records": audits.get(label, 0)} for label in labels]


def platform_dashboard(scope, start, end, insurer_ids=None, filters=None):
    insurer_ids = insurer_ids if insurer_ids is not None else scope.insurer_ids
    now = timezone.now()
    today = now.date()

    insurers = Insurer.objects.all().select_related("organization")
    applications = apply_datetime_filter(InsurerApplication.objects.all(), "created_at", start, end)
    products = apply_datetime_filter(Product.objects.alive(), "created_at", start, end)
    deals = apply_datetime_filter(ProductDeal.objects.all(), "created_at", start, end)
    broker_applications = apply_datetime_filter(BrokerApplication.objects.all(), "created_at", start, end)
    appointments = apply_datetime_filter(InsurerBrokerAppointment.objects.all(), "created_at", start, end)
    appointment_history = apply_datetime_filter(InsurerBrokerAppointmentHistory.objects.all(), "created_at", start, end)
    events = apply_datetime_filter(MarketplaceEvent.objects.all(), "created_at", start, end)
    audit_logs = apply_datetime_filter(AuditLog.objects.all(), "created_at", start, end)

    active_brokers = BrokerProfile.objects.filter(
        status=BrokerProfile.Status.VERIFIED,
        user__is_active=True,
        appointments__status=InsurerBrokerAppointment.Status.ACTIVE,
    )
    active_brokers = apply_datetime_filter(active_brokers, "appointments__created_at", start, end).distinct()
    active_brokers = active_brokers.exclude(license_expiry_date__lt=today).exclude(appointments__expires_at__lt=today)

    registered_rows = list(
        insurers.values("organization__status").annotate(count=Count("id")).order_by("organization__status")
    )
    insurer_status_rows = list(applications.values("status").annotate(count=Count("id")).order_by("status"))
    broker_status_rows = list(broker_applications.values("status").annotate(count=Count("id")).order_by("status"))
    appointment_status_rows = list(appointments.values("status").annotate(count=Count("id")).order_by("status"))
    appointment_history_rows = list(
        appointment_history.values("to_status").annotate(count=Count("id")).order_by("to_status")
    )
    product_status_rows = list(products.values("status").annotate(count=Count("id")).order_by("status"))
    deal_status_rows = list(deals.values("status").annotate(count=Count("id")).order_by("status"))

    pending_documents = [
        {
            "source": "Broker documents",
            "count": BrokerDocument.objects.filter(status=BrokerDocument.Status.PENDING).count(),
        },
        {
            "source": "Submitted CRM document requests",
            "count": ApplicationDocumentRequest.objects.filter(status=ApplicationDocumentRequest.Status.SUBMITTED).count(),
        },
        {
            "source": "Insurer documents",
            "count": InsurerDocument.objects.filter(status=InsurerDocument.Status.PENDING).count(),
        },
    ]

    failed_logs = apply_datetime_filter(IntegrationLog.objects.filter(success=False), "created_at", start, end)
    unprocessed_webhooks = apply_datetime_filter(WebhookEvent.objects.filter(processed=False), "created_at", start, end)
    integration_rows = list(
        Integration.objects.values("status").annotate(count=Count("id")).order_by("status")
    )
    expiring_licences = insurers.filter(
        license_expiry_date__isnull=False,
        license_expiry_date__gte=today,
        license_expiry_date__lte=today + timedelta(days=365),
    ).count()

    comparison_rows = []
    for insurer in insurers:
        insurer_applications = Application.objects.filter(quotation__insurer=insurer)
        issuer_policies = Policy.objects.filter(insurer=insurer)
        comparison_rows.append(
            {
                "insurer": insurer.display_name,
                "verification_status": insurer.organization.get_status_display(),
                "applications": insurer_applications.count(),
                "policies": issuer_policies.count(),
                "claims": Claim.objects.filter(policy__insurer=insurer).count(),
                "marketplace_events": MarketplaceEvent.objects.filter(insurer=insurer).count(),
            }
        )
    comparison_rows.sort(key=lambda row: (-row["applications"], row["insurer"]))

    kpis = [
        kpi("registered_insurers", insurers.count()),
        kpi(
            "verified_insurers",
            insurers.filter(organization__status=Organization.Status.VERIFIED).count(),
        ),
        kpi(
            "pending_insurer_applications",
            applications.filter(
                status__in=[
                    InsurerApplication.Status.SUBMITTED,
                    InsurerApplication.Status.UNDER_REVIEW,
                    InsurerApplication.Status.INFORMATION_REQUIRED,
                    InsurerApplication.Status.RESUBMITTED,
                ]
            ).count(),
        ),
        kpi("active_brokers", active_brokers.count()),
        kpi(
            "pending_broker_applications",
            broker_applications.filter(
                status__in=[BrokerApplication.Status.SUBMITTED, BrokerApplication.Status.MORE_INFO]
            ).count(),
        ),
        kpi(
            "published_products",
            products.filter(status=Product.Status.PUBLISHED).count(),
        ),
        kpi(
            "published_deals",
            deals.filter(
                status=ProductDeal.Status.PUBLISHED, starts_at__lte=now, ends_at__gte=now
            ).count(),
        ),
        kpi(
            "organization_verification_backlog",
            Organization.objects.filter(
                status__in=[Organization.Status.PENDING, Organization.Status.MORE_INFO]
            ).count(),
        ),
        kpi(
            "broker_appointment_activity",
            appointments.count() + appointment_history.count(),
        ),
        kpi(
            "product_moderation_backlog",
            products.filter(
                status__in=[Product.Status.SUBMITTED, Product.Status.UNDER_REVIEW]
            ).count()
            + deals.filter(
                status__in=[ProductDeal.Status.SUBMITTED, ProductDeal.Status.UNDER_REVIEW]
            ).count(),
        ),
        kpi("pending_document_reviews", sum(row["count"] for row in pending_documents)),
        kpi("platform_activity_trend", events.count() + audit_logs.count()),
        kpi("failed_integration_events", failed_logs.count() + unprocessed_webhooks.count()),
        kpi("system_health", integration_rows[0]["count"] if integration_rows else 0),
    ]
    charts = [
        chart("platform_activity", "Marketplace and audit activity", "line", _monthly_combined(events, audit_logs)),
        chart("insurer_applications", "Insurer applications by status", "bar", insurer_status_rows),
        chart("broker_applications", "Broker applications by status", "bar", broker_status_rows),
        chart("appointments", "Broker appointment activity", "bar", appointment_status_rows),
        chart("catalogue", "Product and deal status", "bar", product_status_rows + deal_status_rows),
        chart("integrations", "Integration status", "pie", integration_rows),
    ]
    tables = [
        table("organization_status", "Registered insurers by verification status", ["status", "count"], registered_rows),
        table(
            "appointment_history",
            "Appointment status transitions",
            ["status", "count"],
            [{"status": row["to_status"], "count": row["count"]} for row in appointment_history_rows],
        ),
        table("document_reviews", "Pending document reviews", ["source", "count"], pending_documents),
        table(
            "failed_integrations",
            "Failed integration events",
            ["source", "count"],
            [
                {"source": "Failed integration logs", "count": failed_logs.count()},
                {"source": "Unprocessed webhook events", "count": unprocessed_webhooks.count()},
            ],
        ),
        table(
            "system_health",
            "System health indicators",
            ["indicator", "value", "definition"],
            [
                {
                    "indicator": "Integration status records",
                    "value": len(integration_rows),
                    "definition": "Distinct integration status values are listed in the integration status chart.",
                },
                {
                    "indicator": "Insurer licences expiring within one year",
                    "value": expiring_licences,
                    "definition": "Counts only insurer records with a recorded future expiry date inside the next year.",
                },
                {
                    "indicator": "Failed integration attempts",
                    "value": failed_logs.count(),
                    "definition": "IntegrationLog records with success=false in the selected range.",
                },
                {
                    "indicator": "Unprocessed webhook events",
                    "value": unprocessed_webhooks.count(),
                    "definition": "WebhookEvent records with processed=false created in the selected range.",
                },
            ],
        ),
        table(
            "organization_comparison",
            "Organization comparison",
            ["insurer", "verification_status", "applications", "policies", "claims", "marketplace_events"],
            comparison_rows,
        ),
    ]
    return payload(
        scope,
        start,
        end,
        insurer_ids,
        kpis,
        charts,
        tables,
        {"audit_logs": "/api/v1/admin/audit-logs/", "catalogue": "/admin/"},
        {key: METRIC_DEFINITIONS[key] for key in [item["key"] for item in kpis]},
    )
