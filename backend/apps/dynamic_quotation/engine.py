from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from apps.dynamic_quotation.schemas import CONDITION_OPERATORS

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


def _money(value):
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


def _apply_adjustments(definition, currency):
    taxes = Decimal("0")
    fees = Decimal("0")
    discounts = Decimal("0")
    loadings = Decimal("0")
    for adjustment in definition.get("adjustments", []):
        amount = _money(_decimal(adjustment["amount"], "adjustment.amount"))
        kind = adjustment["kind"]
        if kind == "tax":
            taxes += amount
        elif kind == "fee":
            fees += amount
        elif kind == "discount":
            discounts += amount
        elif kind == "loading":
            loadings += amount
    return currency, taxes, fees, discounts, loadings


def _result(strategy, definition, base, input_values, currency=None):
    currency, taxes, fees, discounts, loadings = _apply_adjustments(definition, currency or definition.get("currency"))
    base = _money(base)
    final = _money(base + taxes + fees - discounts + loadings)
    if final < 0:
        final = _money(Decimal("0"))
    return {
        "status": "calculated",
        "strategy": strategy,
        "currency": currency,
        "base_premium": base,
        "taxes": taxes,
        "fees": fees,
        "discounts": discounts,
        "loadings": loadings,
        "final_premium": final,
        "input_values": input_values,
        "calculation_method": "automatic",
        "message": "",
    }


def calculate_premium(strategy, definition, answers):
    if strategy in {"external_api", "manual_assessment"}:
        return None, "Quotation requires insurer assessment."
    try:
        if strategy == "fixed_premium":
            return _result(strategy, definition, _decimal(definition["amount"], "amount"), {}), None
        if strategy == "rate_table":
            field = definition["field"]
            if field not in answers:
                return None, "Quotation requires insurer assessment."
            value = _decimal(answers[field], field)
            for band in sorted(definition["bands"], key=lambda item: _decimal(item["min"], "band.min")):
                minimum = _decimal(band["min"], "band.min")
                maximum = band.get("max")
                upper = None if maximum in (None, "") else _decimal(maximum, "band.max")
                if value >= minimum and (upper is None or value < upper):
                    return _result(strategy, definition, _decimal(band["amount"], "band.amount"), {field: value}), None
            return None, "Quotation requires insurer assessment."
        if strategy == "deterministic_rule":
            field = definition["base_field"]
            if field not in answers:
                return None, "Quotation requires insurer assessment."
            value = _decimal(answers[field], field)
            base = value * _decimal(definition["factor"], "factor")
            if "min_premium" in definition:
                base = max(base, _decimal(definition["min_premium"], "min_premium"))
            if "max_premium" in definition:
                base = min(base, _decimal(definition["max_premium"], "max_premium"))
            return _result(strategy, definition, base, {field: value}), None
    except (KeyError, TypeError, ValueError):
        return None, "Quotation requires insurer assessment."
    return None, "Quotation requires insurer assessment."


def _customer_type_applies(rule, customer_type):
    allowed = rule.get("customer_types")
    if not allowed:
        return True
    return customer_type in allowed or "all" in allowed


def _rule_matches(rule, answers, customer_type):
    operator = rule["operator"]
    actual = customer_type if rule["field"] == "__customer_type__" else answers.get(rule["field"])
    expected = rule.get("value")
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
        return actual in expected
    if operator == "not_in":
        return actual not in expected
    if operator in {"greater_than", "less_than"}:
        if actual is None:
            return False
        try:
            left = _decimal(actual, "answer")
            right = _decimal(expected, "rule.value")
        except ValueError:
            return False
        return left > right if operator == "greater_than" else left < right
    return False


def evaluate_eligibility(definition, answers, customer_type):
    rules = definition.get("rules", [])
    ordered = sorted(
        rules,
        key=lambda rule: (rule.get("priority", 100), rule.get("id", "")),
    )
    for rule in ordered:
        if not _customer_type_applies(rule, customer_type):
            continue
        if _rule_matches(rule, answers, customer_type):
            return {
                "result": rule["result"],
                "reasons": [rule["reason"]],
            }
    default_result = definition.get("default_result", "insurer_review")
    reasons = (
        ["Insurer eligibility rules were satisfied."]
        if default_result == "eligible"
        else ["No insurer eligibility rule matched; quotation requires insurer assessment."]
    )
    return {"result": default_result, "reasons": reasons}


def supported_condition_operators():
    return sorted(CONDITION_OPERATORS)
