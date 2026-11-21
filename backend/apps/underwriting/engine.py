from decimal import Decimal, InvalidOperation

from apps.underwriting.schemas import OPERATORS

MONEY = Decimal("0.01")


def _decimal(value, path):
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError(f"{path} must be a decimal string or integer")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{path} is not a valid decimal value")
    if not number.is_finite():
        raise ValueError(f"{path} must be finite")
    return number


def _field_value(context, field):
    current = context
    for part in field.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def _matches(operator, actual, expected):
    if operator == "required":
        return actual is not None and actual != "" and actual != [] and actual != {}
    if operator == "truthy":
        return bool(actual)
    if operator == "falsy":
        return not bool(actual)
    if operator == "equals":
        return actual == expected
    if operator == "not_equals":
        return actual != expected
    if operator == "in":
        return isinstance(expected, list) and actual in expected
    if operator == "not_in":
        return isinstance(expected, list) and actual not in expected
    if operator in {"greater_than", "less_than"}:
        if actual is None or expected is None:
            return False
        left = _decimal(actual, "actual")
        right = _decimal(expected, "expected")
        return left > right if operator == "greater_than" else left < right
    return False


def build_context(quotation, application):
    premium = getattr(getattr(quotation, "premium_calculation", None), "final_premium", None)
    answers = dict(quotation.answers or {})
    exposure = premium
    if exposure in (None, ""):
        exposure = answers.get("sum_insured") or answers.get("sum_insured_amount")
    return {
        "answers": answers,
        "application": {"status": application.status, "reference": application.reference},
        "category": {"code": quotation.category_profile.stable_code},
        "customer_type": quotation.customer_type,
        "product": {"code": quotation.product.code, "name": quotation.product.name},
        "quotation": {"reference": quotation.reference, "status": quotation.status},
        "exposure_amount": str(exposure) if exposure not in (None, "") else None,
    }


def _exposure_amount(context):
    value = context.get("exposure_amount")
    if value in (None, ""):
        return None
    return _decimal(value, "exposure_amount").quantize(MONEY)


def evaluate(assessment):
    quotation = assessment.quotation
    application = assessment.application
    module_definition = assessment.module_snapshot or {}
    rule_definition = assessment.rule_snapshot or {}
    context = build_context(quotation, application)

    matched = []
    for check in rule_definition.get("checks", []):
        operator = check.get("operator")
        if operator not in OPERATORS:
            continue
        actual = _field_value(context, check.get("field", ""))
        if _matches(operator, actual, check.get("value")):
            matched.append(
                {
                    "id": check["id"],
                    "label": check["label"],
                    "recommendation": check["recommendation"],
                    "reason": check.get("reason", ""),
                }
            )

    required_documents = []
    seen = set()
    candidates = []
    for document_type in module_definition.get("document_types", []):
        candidates.append({"document_type": document_type, "label": document_type.replace("_", " ").title(), "sensitive": document_type in (module_definition.get("sensitive_categories") or []), "required": True})
    candidates.extend(rule_definition.get("document_requirements", []))
    for candidate in candidates:
        document_type = candidate.get("document_type")
        if not document_type or document_type in seen:
            continue
        seen.add(document_type)
        required_documents.append(
            {
                "key": candidate.get("key", document_type),
                "document_type": document_type,
                "label": candidate.get("label", document_type.replace("_", " ").title()),
                "instructions": candidate.get("instructions", ""),
                "sensitive": bool(candidate.get("sensitive", False)),
                "required": bool(candidate.get("required", True)),
                "due_days": candidate.get("due_days"),
            }
        )

    referral_reasons = list(module_definition.get("referral_reasons", [])) + list(rule_definition.get("referral_reasons", []))
    external_assessments = list(rule_definition.get("external_assessments", []))
    if module_definition.get("external_assessment"):
        external_assessments.append("Category external assessment required")
    if any(item["recommendation"] == "external_assessment" for item in matched):
        external_assessments.append("Rule indicated external assessment")

    recommendations = sorted({item["recommendation"] for item in matched} | ({"external_assessment"} if external_assessments else set()))

    return {
        "status": "completed",
        "recommendations": recommendations,
        "matched_checks": matched,
        "required_documents": required_documents,
        "referral_reasons": referral_reasons,
        "external_assessments": external_assessments,
        "exposure_amount": str(_exposure_amount(context)) if _exposure_amount(context) is not None else None,
        "decision": "manual_underwriter_decision_required",
        "message": "Assessment findings are advisory only. An authorized underwriter must make the decision.",
    }
