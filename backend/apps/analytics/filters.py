from datetime import datetime, time
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError


def parse_date_range(params):
    start_value = params.get("start")
    end_value = params.get("end")
    start = parse_date(start_value) if start_value else None
    end = parse_date(end_value) if end_value else None
    if start_value and start is None:
        raise ValidationError({"start": "Use YYYY-MM-DD."})
    if end_value and end is None:
        raise ValidationError({"end": "Use YYYY-MM-DD."})
    if start and end and start > end:
        raise ValidationError({"end": "End date must be on or after start date."})
    return start, end


def datetime_bounds(start, end):
    start_dt = timezone.make_aware(datetime.combine(start, time.min)) if start else None
    end_dt = timezone.make_aware(datetime.combine(end, time.max)) if end else None
    return start_dt, end_dt


def apply_datetime_filter(queryset, field, start, end):
    start_dt, end_dt = datetime_bounds(start, end)
    if start_dt:
        queryset = queryset.filter(**{f"{field}__gte": start_dt})
    if end_dt:
        queryset = queryset.filter(**{f"{field}__lte": end_dt})
    return queryset


def apply_date_filter(queryset, field, start, end):
    if start:
        queryset = queryset.filter(**{f"{field}__gte": start})
    if end:
        queryset = queryset.filter(**{f"{field}__lte": end})
    return queryset


def selected_insurer_ids(params, scope):
    raw = params.get("insurer")
    if not raw:
        return scope.insurer_ids
    try:
        insurer_id = str(UUID(raw))
    except (ValueError, AttributeError, TypeError):
        raise ValidationError({"insurer": "Use a valid insurer id."})
    authorized_ids = {str(item) for item in scope.insurer_ids} if scope.insurer_ids is not None else None
    if authorized_ids is not None and insurer_id not in authorized_ids:
        raise PermissionDenied("The selected insurer is outside your authorized scope.")
    return [insurer_id]


def filter_insurer(queryset, field, insurer_ids):
    if insurer_ids is None:
        return queryset
    return queryset.filter(**{f"{field}__in": insurer_ids})


def positive_int(value, default, maximum):
    if value in (None, ""):
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValidationError("Use a valid integer.")
    if parsed < 1:
        raise ValidationError("Value must be positive.")
    return min(parsed, maximum)


def iso(value):
    return value.isoformat() if value else None
