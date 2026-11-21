from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.accounts.models import User
from apps.customer_attribution.models import CustomerAttribution, WorkflowAttribution
from apps.insurer_crm.models import ApplicationAssignment, ApplicationDocumentRequest, ApplicationStatusHistory
from apps.insurance.models import Application, Insurer, Policy, Product, Quotation, QuotationRequest
from apps.organizations.models import Membership
from apps.payments.models import Payment

from .metric_definitions import METRIC_DEFINITIONS
from .phase5_common import (
    TERMINAL_APPLICATION_STATUSES,
    avg_duration_days,
    chart,
    kpi,
    monthly_series,
    payload,
    table,
)
from .filters import apply_datetime_filter


OPEN_APPLICATION_STATUSES = [
    Application.Status.SUBMITTED,
    Application.Status.UNDER_REVIEW,
    Application.Status.MORE_INFO,
    Application.Status.APPROVED,
]


def _application_qs(insurer_ids, start, end, date_field="created_at"):
    qs = Application.objects.all()
    if insurer_ids is not None:
        qs = qs.filter(quotation__insurer_id__in=insurer_ids)
    return apply_datetime_filter(qs, date_field, start, end)


def _policy_qs(insurer_ids, start, end, date_field="issued_at"):
    qs = Policy.objects.all()
    if insurer_ids is not None:
        qs = qs.filter(insurer_id__in=insurer_ids)
    return apply_datetime_filter(qs, date_field, start, end)


def _quotation_request_qs(insurer_ids, start, end):
    qs = QuotationRequest.objects.all()
    if insurer_ids is not None:
        qs = qs.filter(Q(insurer_id__in=insurer_ids) | Q(quotations__insurer_id__in=insurer_ids)).distinct()
    return apply_datetime_filter(qs, "created_at", start, end)


def _workflow_qs(insurer_ids, start, end):
    qs = WorkflowAttribution.objects.all()
    if insurer_ids is not None:
        qs = qs.filter(
            Q(insurer_id__in=insurer_ids)
            | Q(application__quotation__insurer_id__in=insurer_ids)
            | Q(quotation_request__insurer_id__in=insurer_ids)
        )
    return apply_datetime_filter(qs, "created_at", start, end)


def _scoped_customers(insurer_ids):
    qs = User.objects.filter(role=User.Role.CUSTOMER)
    if insurer_ids is None:
        return qs.distinct()
    return qs.filter(
        Q(quotation_requests__insurer_id__in=insurer_ids)
        | Q(quotation_requests__quotations__insurer_id__in=insurer_ids)
        | Q(insurance_applications__quotation__insurer_id__in=insurer_ids)
        | Q(policies__insurer_id__in=insurer_ids)
    ).distinct()


def _customer_trend(customers, insurer_ids, start, end):
    direct_ids = list(
        WorkflowAttribution.objects.filter(customer__in=customers)
        .filter(Q(broker__isnull=True) | Q(source=WorkflowAttribution.Source.DIRECT))
        .values_list("customer_id", flat=True)
        .distinct()
    )
    broker_ids = list(
        WorkflowAttribution.objects.filter(customer__in=customers, broker__isnull=False)
        .values_list("customer_id", flat=True)
        .distinct()
    )
    if insurer_ids is not None:
        direct_ids = list(
            User.objects.filter(id__in=direct_ids)
            .filter(
                Q(quotation_requests__insurer_id__in=insurer_ids)
                | Q(insurance_applications__quotation__insurer_id__in=insurer_ids)
                | Q(policies__insurer_id__in=insurer_ids)
            )
            .values_list("id", flat=True)
            .distinct()
        )
        broker_ids = list(
            CustomerAttribution.objects.filter(customer_id__in=broker_ids, insurer_id__in=insurer_ids)
            .values_list("customer_id", flat=True)
            .distinct()
        )
    direct = monthly_series(User.objects.filter(id__in=direct_ids), "date_joined")
    broker = monthly_series(User.objects.filter(id__in=broker_ids), "date_joined")
    broker_by_month = {row["label"]: row["count"] for row in broker}
    return [
        {"label": row["label"], "direct": row["count"], "broker": broker_by_month.get(row["label"], 0)}
        for row in direct
    ] if direct else broker


def _department_workloads(scope, insurer_ids, assignments):
    insurer_org_ids = (
        list(Insurer.objects.filter(id__in=insurer_ids).values_list("organization_id", flat=True))
        if insurer_ids is not None
        else None
    )
    org_ids = scope.org_ids or insurer_org_ids
    if not org_ids:
        return []
    department_by_user = {}
    memberships = Membership.objects.filter(
        user_id__in=assignments.values_list("assigned_to_id", flat=True),
        organization_id__in=org_ids,
        is_active=True,
        status=Membership.Status.ACTIVE,
    ).select_related("department")
    for membership in memberships:
        department_by_user[membership.user_id] = membership.department.name if membership.department else "Unassigned department"
    counts = {}
    for assignment in assignments.select_related("assigned_to"):
        department = department_by_user.get(assignment.assigned_to_id, "Unassigned department")
        counts[department] = counts.get(department, 0) + 1
    return [{"label": label, "count": count} for label, count in sorted(counts.items())]


def _acquisition_channels(application_qs, workflow_qs):
    attributed_app_ids = set(workflow_qs.filter(application__isnull=False).values_list("application_id", flat=True))
    direct = workflow_qs.filter(source=WorkflowAttribution.Source.DIRECT, broker__isnull=True).count()
    broker = workflow_qs.filter(broker__isnull=False).count()
    unattributed = application_qs.exclude(id__in=attributed_app_ids)
    open_market = unattributed.filter(quotation__insurer__isnull=True).count()
    directed = unattributed.filter(quotation__insurer__isnull=False).count()
    return [
        {"label": "Direct", "count": direct},
        {"label": "Broker referred", "count": broker},
        {"label": "Open marketplace", "count": open_market},
        {"label": "Directed insurer", "count": directed},
    ]


def executive_dashboard(scope, start, end, insurer_ids=None):
    insurer_ids = insurer_ids if insurer_ids is not None else scope.insurer_ids
    customers = _scoped_customers(insurer_ids)
    new_customers = customers.filter(date_joined__date__gte=start) if start else customers
    new_customers = new_customers.filter(date_joined__date__lte=end) if end else new_customers
    application_qs = _application_qs(insurer_ids, start, end)
    quote_requests = _quotation_request_qs(insurer_ids, start, end)
    issued_quotes = apply_datetime_filter(
        Quotation.objects.filter(insurer_id__in=insurer_ids) if insurer_ids is not None else Quotation.objects.all(),
        "created_at",
        start,
        end,
    )
    issued_policies = _policy_qs(insurer_ids, start, end)
    today = timezone.localdate()
    soon = today + timedelta(days=30)
    active_policy_qs = Policy.objects.all()
    if insurer_ids is not None:
        active_policy_qs = active_policy_qs.filter(insurer_id__in=insurer_ids)
    active_policies = active_policy_qs.filter(status=Policy.Status.ACTIVE, start_date__lte=today, end_date__gte=today)
    expiring = active_policies.filter(end_date__gte=today, end_date__lte=soon)

    open_applications = application_qs.filter(status__in=OPEN_APPLICATION_STATUSES)
    unassigned = open_applications.filter(crm_assignment__is_active=False).count() + open_applications.filter(
        crm_assignment__isnull=True
    ).count()
    awaiting_underwriting = application_qs.filter(
        status__in=[Application.Status.SUBMITTED, Application.Status.UNDER_REVIEW]
    ).count()
    awaiting_info = application_qs.filter(status=Application.Status.MORE_INFO).count()
    awaiting_payment = (
        application_qs.filter(status=Application.Status.APPROVED)
        .exclude(
            payments__purpose=Payment.Purpose.PREMIUM,
            payments__status__in=[Payment.Status.SUCCEEDED, Payment.Status.SETTLED],
        )
        .distinct()
        .count()
    )
    document_review_qs = ApplicationDocumentRequest.objects.all()
    if insurer_ids is not None:
        document_review_qs = document_review_qs.filter(insurer_id__in=insurer_ids)
    document_review_qs = apply_datetime_filter(document_review_qs, "created_at", start, end)
    submitted_documents = document_review_qs.filter(
        status=ApplicationDocumentRequest.Status.SUBMITTED
    ).count()

    history_qs = ApplicationStatusHistory.objects.all()
    if insurer_ids is not None:
        history_qs = history_qs.filter(insurer_id__in=insurer_ids)
    history_qs = apply_datetime_filter(history_qs, "occurred_at", start, end)
    approved = application_qs.filter(status=Application.Status.APPROVED).count()
    rejected = application_qs.filter(status=Application.Status.REJECTED).count()
    policy_issued = application_qs.filter(status=Application.Status.POLICY_ISSUED).count()
    processing_days = avg_duration_days(
        application_qs.filter(submitted_at__isnull=False),
        history_qs,
        "application_id",
        "submitted_at",
        TERMINAL_APPLICATION_STATUSES,
    )
    assignments_qs = ApplicationAssignment.objects.filter(is_active=True)
    if insurer_ids is not None:
        assignments_qs = assignments_qs.filter(insurer_id__in=insurer_ids)

    workflow_qs = _workflow_qs(insurer_ids, start, end)
    acquisition_trend = _customer_trend(new_customers, insurer_ids, start, end)
    channels = _acquisition_channels(application_qs, workflow_qs)
    status_rows = list(
        application_qs.values("status").annotate(count=Count("id")).order_by("status")
    )
    category_rows = list(
        application_qs.values("quotation__product__category")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    broker_rows = list(
        workflow_qs.filter(application__isnull=False, broker__isnull=False)
        .values("broker_id", "broker__display_name")
        .annotate(
            applications=Count("application_id", distinct=True),
            policies=Count("application__policy", distinct=True),
        )
        .order_by("-applications")[:10]
    )
    product_rows = list(
        issued_policies.values("product_id", "product__name")
        .annotate(policies=Count("id"), premium=Sum("premium"))
        .order_by("-policies")[:10]
    )
    kpis = [
        kpi("customers_total", customers.count()),
        kpi("new_customers", new_customers.count()),
        kpi("quotations_total", quote_requests.count()),
        kpi("applications_total", application_qs.count()),
        kpi("applications_pending", open_applications.count()),
        kpi("applications_approved", approved),
        kpi("applications_rejected", rejected),
        kpi("policies_issued", issued_policies.count()),
        kpi("active_policies", active_policies.count()),
        kpi("expiring_policies", expiring.count()),
        kpi("unassigned_applications", unassigned),
        kpi("awaiting_underwriting", awaiting_underwriting),
        kpi("awaiting_customer_information", awaiting_info + document_review_qs.filter(status="requested").count()),
        kpi("awaiting_payment", awaiting_payment),
        kpi("average_processing_days", processing_days),
        kpi("outstanding_tasks", unassigned + awaiting_info + awaiting_payment + submitted_documents),
        kpi("direct_acquisitions", next((row["count"] for row in channels if row["label"] == "Direct"), 0)),
        kpi("broker_referred_acquisitions", workflow_qs.filter(broker__isnull=False).count()),
    ]
    charts = [
        chart("acquisition_trend", "Monthly customer acquisition", "line", acquisition_trend),
        chart("application_status", "Applications by status", "bar", status_rows),
        chart("application_category", "Applications by category", "pie", category_rows),
        chart("acquisition_channels", "Acquisition channels", "bar", channels),
        chart("product_policies", "Policies by product", "bar", product_rows),
    ]
    tables = [
        table("status_distribution", "Application status", ["status", "count"], status_rows, "/provider/applications"),
        table(
            "broker_distribution",
            "Applications by broker",
            ["broker", "applications", "policies"],
            [
                {
                    "broker": row["broker__display_name"],
                    "applications": row["applications"],
                    "policies": row["policies"],
                }
                for row in broker_rows
            ],
            "/provider/analytics/brokers",
        ),
        table(
            "category_distribution",
            "Applications by category",
            ["category", "count"],
            [
                {"category": row["quotation__product__category"] or "Uncategorised", "count": row["count"]}
                for row in category_rows
            ],
            "/provider/applications",
        ),
        table(
            "product_performance",
            "Product performance",
            ["product", "policies", "premium"],
            [
                {
                    "product": row["product__name"],
                    "policies": row["policies"],
                    "premium": str(row["premium"] or Decimal("0")),
                }
                for row in product_rows
            ],
            "/provider/products",
        ),
        table("department_workload", "Department workload", ["department", "count"], _department_workloads(scope, insurer_ids, assignments_qs)),
    ]
    from .phase5_employee import employee_rows

    employee_data = employee_rows(scope, start, end, insurer_ids)
    tables.append(
        table(
            "employee_productivity",
            "Employee activity",
            ["email", "role", "department", "assigned", "processed", "outstanding"],
            [
                {
                    "email": row["email"],
                    "role": row["role"],
                    "department": row["department"],
                    "assigned": row["assigned"],
                    "processed": row["processed"],
                    "outstanding": row["outstanding"],
                }
                for row in employee_data["rows"][:10]
            ],
            "/provider/analytics/employees",
        )
    )
    return payload(
        scope,
        start,
        end,
        insurer_ids,
        kpis,
        charts,
        tables,
        {
            "applications": "/provider/applications",
            "policies": "/provider/policies",
            "employees": "/provider/analytics/employees",
            "brokers": "/provider/analytics/brokers",
            "products": "/provider/analytics/products",
        },
        {key: METRIC_DEFINITIONS[key] for key in METRIC_DEFINITIONS if key in {item["key"] for item in kpis}},
    )
