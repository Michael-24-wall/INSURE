from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.utils import timezone

from apps.accounts.models import User
from apps.insurer_crm.models import ApplicationAssignment, ApplicationDocumentRequest, ApplicationStatusHistory
from apps.insurance.models import Application, Insurer
from apps.organizations.models import Membership

from .filters import apply_datetime_filter
from .metric_definitions import METRIC_DEFINITIONS
from .phase5_common import (
    TERMINAL_APPLICATION_STATUSES,
    avg_duration_days,
    chart,
    kpi,
    payload,
    table,
)


def _org_ids(scope, insurer_ids):
    if scope.org_ids:
        return scope.org_ids
    if insurer_ids is None:
        return list(
            Membership.objects.filter(is_active=True, status=Membership.Status.ACTIVE).values_list(
                "organization_id", flat=True
            ).distinct()
        )
    return list(Insurer.objects.filter(id__in=insurer_ids).values_list("organization_id", flat=True))


def _membership_map(org_ids):
    result = {}
    memberships = (
        Membership.objects.filter(
            organization_id__in=org_ids,
            is_active=True,
            status=Membership.Status.ACTIVE,
        )
        .select_related("department", "organization")
        .order_by("id")
    )
    for membership in memberships:
        result.setdefault(
            membership.user_id,
            {
                "role": membership.get_role_display(),
                "role_value": membership.role,
                "department": membership.department.name if membership.department else "Unassigned department",
                "department_id": str(membership.department_id) if membership.department_id else None,
            },
        )
    return result


def employee_rows(scope, start, end, insurer_ids=None, filters=None):
    insurer_ids = insurer_ids if insurer_ids is not None else scope.insurer_ids
    filters = filters or {}
    org_ids = _org_ids(scope, insurer_ids)
    membership_map = _membership_map(org_ids) if org_ids else {}
    if scope.employee_id:
        user_ids = [scope.employee_id]
        requested = filters.get("employee")
        if requested and str(requested) != str(scope.employee_id):
            raise PermissionDenied("You may view only your own performance information.")
    else:
        user_ids = list(membership_map.keys())
        if filters.get("employee"):
            requested = str(filters["employee"])
            if requested not in user_ids:
                raise PermissionDenied("The selected employee is outside your authorized scope.")
            user_ids = [requested]
    users = {
        str(user.id): user
        for user in User.objects.filter(id__in=user_ids).select_related()
    }
    if not users:
        return {"rows": [], "department_rows": [], "status_rows": []}

    assignments = ApplicationAssignment.objects.filter(assigned_to_id__in=users.keys())
    if insurer_ids is not None:
        assignments = assignments.filter(insurer_id__in=insurer_ids)
    assignments_in_range = apply_datetime_filter(assignments, "assigned_at", start, end)
    if filters.get("status"):
        assignments_in_range = assignments_in_range.filter(application__status=filters["status"])
    assignment_counts = {
        row["assigned_to_id"]: row["count"]
        for row in assignments_in_range.values("assigned_to_id").annotate(count=Count("id"))
    }

    history = ApplicationStatusHistory.objects.filter(actor_id__in=users.keys())
    if insurer_ids is not None:
        history = history.filter(insurer_id__in=insurer_ids)
    history_in_range = apply_datetime_filter(history, "occurred_at", start, end)
    processed_counts = {
        row["actor_id"]: row["count"]
        for row in history_in_range.values("actor_id").annotate(count=Count("application_id", distinct=True))
    }
    terminal_counts = {}
    for row in history_in_range.filter(to_status__in=TERMINAL_APPLICATION_STATUSES).values("actor_id", "to_status").annotate(
        count=Count("id")
    ):
        terminal_counts.setdefault(row["actor_id"], {})[row["to_status"]] = row["count"]

    active_assignments = assignments.filter(is_active=True).exclude(
        application__status__in=[Application.Status.APPROVED, Application.Status.REJECTED, Application.Status.POLICY_ISSUED]
    )
    outstanding_counts = {
        row["assigned_to_id"]: row["count"]
        for row in active_assignments.values("assigned_to_id").annotate(count=Count("id"))
    }

    now = timezone.now()
    overdue_counts = {
        row["assigned_to_id"]: row["count"]
        for row in ApplicationDocumentRequest.objects.filter(
            application__crm_assignment__assigned_to_id__in=users.keys(),
            application__crm_assignment__is_active=True,
            due_at__lt=now,
            status__in=[ApplicationDocumentRequest.Status.REQUESTED, ApplicationDocumentRequest.Status.SUBMITTED],
        )
        .values("application__crm_assignment__assigned_to_id")
        .annotate(count=Count("id"))
    }

    rows = []
    department_counts = {}
    status_totals = {}
    for user_id, user in users.items():
        info = membership_map.get(user_id, {"role": "No active role", "role_value": "", "department": "Unassigned department", "department_id": None})
        if filters.get("role") and filters["role"] != info["role_value"]:
            continue
        if filters.get("department") and filters["department"] != info["department"]:
            continue
        terminal = terminal_counts.get(user_id, {})
        average = avg_duration_days(
            assignments_in_range.filter(assigned_to_id=user_id),
            history.filter(actor_id=user_id),
            "application_id",
            "assigned_at",
            TERMINAL_APPLICATION_STATUSES,
        )
        row = {
            "id": user_id,
            "email": user.email,
            "name": user.get_full_name() or user.email.split("@")[0],
            "role": info["role"],
            "department": info["department"],
            "assigned": assignment_counts.get(user_id, 0),
            "processed": processed_counts.get(user_id, 0),
            "approved": terminal.get(Application.Status.APPROVED, 0),
            "rejected": terminal.get(Application.Status.REJECTED, 0),
            "policy_issued": terminal.get(Application.Status.POLICY_ISSUED, 0),
            "outstanding": outstanding_counts.get(user_id, 0),
            "average_handling_days": average,
            "overdue_tasks": overdue_counts.get(user_id, 0),
        }
        if filters.get("status") and row["assigned"] == 0 and row["processed"] == 0:
            continue
        rows.append(row)
        department_counts[row["department"]] = department_counts.get(row["department"], 0) + row["outstanding"]
        for key in ["approved", "rejected", "policy_issued"]:
            status_totals[key] = status_totals.get(key, 0) + row[key]

    rows.sort(key=lambda item: (-item["assigned"], item["email"]))
    department_rows = [{"label": label, "count": count} for label, count in sorted(department_counts.items())]
    status_rows = [{"label": key.replace("_", " ").title(), "count": count} for key, count in status_totals.items()]
    return {"rows": rows, "department_rows": department_rows, "status_rows": status_rows}


def employee_dashboard(scope, start, end, insurer_ids=None, filters=None):
    insurer_ids = insurer_ids if insurer_ids is not None else scope.insurer_ids
    data = employee_rows(scope, start, end, insurer_ids, filters)
    rows = data["rows"]
    averages = [row["average_handling_days"] for row in rows if row["average_handling_days"] is not None]
    average = round(sum(averages) / len(averages), 2) if averages else None
    kpis = [
        kpi("employee_assigned", sum(row["assigned"] for row in rows)),
        kpi("employee_processed", sum(row["processed"] for row in rows)),
        kpi("employee_approved_rejected", sum(row["approved"] + row["rejected"] for row in rows)),
        kpi("employee_outstanding", sum(row["outstanding"] for row in rows)),
        kpi("employee_average_handling_days", average),
        kpi("employee_overdue_tasks", sum(row["overdue_tasks"] for row in rows)),
    ]
    charts = [
        chart(
            "assignments_by_employee",
            "Assignments by employee",
            "bar",
            [{"label": row["email"], "count": row["assigned"]} for row in rows[:15]],
        ),
        chart("department_workload", "Department workload", "bar", data["department_rows"]),
        chart("terminal_actions", "Terminal status actions", "bar", data["status_rows"]),
    ]
    tables = [
        table(
            "employee_rows",
            "Employee activity",
            [
                "email",
                "role",
                "department",
                "assigned",
                "processed",
                "approved",
                "rejected",
                "policy_issued",
                "outstanding",
                "average_handling_days",
                "overdue_tasks",
            ],
            rows,
        ),
        table("department_workload", "Department workload", ["label", "count"], data["department_rows"]),
    ]
    definitions = {key: METRIC_DEFINITIONS[key] for key in ["employee_assigned", "employee_processed", "employee_approved_rejected", "employee_outstanding", "employee_average_handling_days", "employee_overdue_tasks"]}
    return payload(
        scope,
        start,
        end,
        insurer_ids,
        kpis,
        charts,
        tables,
        {"applications": "/provider/applications", "work_queue": "/provider/crm/work-queue"},
        definitions,
    )
