import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError

FIELD_TYPES = {
    "text",
    "textarea",
    "short_text",
    "long_text",
    "number",
    "decimal",
    "currency",
    "boolean",
    "date",
    "date_range",
    "select",
    "multiselect",
    "json",
    "address",
    "country",
    "file_upload",
    "repeating_section",
}

CUSTOMER_TYPES = {"individual", "business", "all"}

CONFIG_STATUSES = {"draft", "submitted", "under_review", "approved", "rejected", "inactive"}

PRICING_STRATEGIES = {
    "fixed_premium",
    "rate_table",
    "deterministic_rule",
    "external_api",
    "manual_assessment",
}

ELIGIBILITY_RESULTS = {"eligible", "insurer_review", "not_eligible", "requires_information"}

CONDITION_OPERATORS = {
    "equals",
    "not_equals",
    "in",
    "not_in",
    "truthy",
    "falsy",
    "greater_than",
    "less_than",
}

ELIGIBILITY_OPERATORS = CONDITION_OPERATORS | {"required"}

QUESTION_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
UNSAFE_WORD_RE = re.compile(r"\b(eval|exec|compile|lambda|import|subprocess|pickle|marshal|__import__)\b", re.I)
UNSAFE_MARKER_RE = re.compile(r"(__|javascript:|onerror=|onload=|<script|expression\s*\(|exec\s*\(|eval\s*\()", re.I)

QUESTION_ALLOWED_KEYS = {
    "key",
    "label",
    "type",
    "required",
    "sensitive",
    "description",
    "placeholder",
    "help_text",
    "display_order",
    "options",
    "validators",
    "visible_when",
    "questions",
    "customer_types",
    "default",
    "consent_required",
    "consent_version",
}

CONDITION_ALLOWED_KEYS = {"field", "operator", "value"}

VALIDATOR_ALLOWED_KEYS = {"min", "max", "min_length", "max_length", "allowed_values", "min_items", "max_items"}

CONSENT_ALLOWED_KEYS = {"purpose", "text", "version", "data_categories", "required"}

RULE_ALLOWED_KEYS = {
    "id",
    "field",
    "operator",
    "value",
    "result",
    "reason",
    "priority",
    "customer_types",
}

ADJUSTMENT_ALLOWED_KEYS = {"name", "kind", "amount"}
ADJUSTMENT_KINDS = {"tax", "fee", "discount", "loading"}


EMPTY = object()


def _ensure_mapping(value, path):
    if not isinstance(value, dict):
        raise ValidationError(f"{path} must be an object")
    return value


def _ensure_list(value, path):
    if not isinstance(value, list):
        raise ValidationError(f"{path} must be a list")
    return value


def _reject_unsafe_text(value, path="value"):
    if isinstance(value, str):
        if UNSAFE_WORD_RE.search(value) or UNSAFE_MARKER_RE.search(value):
            raise ValidationError(f"{path} contains unsupported configuration syntax")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            _reject_unsafe_text(key, f"{path}.key")
            _reject_unsafe_text(item, f"{path}.{key}")
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _reject_unsafe_text(item, f"{path}[{index}]")


def _normalise_decimal(value, path, allow_negative=False, allow_zero=True, positive=False):
    if isinstance(value, bool) or isinstance(value, float):
        raise ValidationError(f"{path} must be a decimal string or integer")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError(f"{path} must be a valid decimal value")
    if not number.is_finite():
        raise ValidationError(f"{path} must be finite")
    if positive and number <= 0:
        raise ValidationError(f"{path} must be greater than zero")
    if not allow_negative and number < 0:
        raise ValidationError(f"{path} cannot be negative")
    if not allow_zero and number == 0:
        raise ValidationError(f"{path} cannot be zero")
    return number


def _validate_currency(value, path):
    if not isinstance(value, str) or not CURRENCY_RE.fullmatch(value):
        raise ValidationError(f"{path} must be a three-letter uppercase currency code")
    return value


def _validate_condition(condition, path, known_fields):
    _ensure_mapping(condition, path)
    extras = set(condition) - CONDITION_ALLOWED_KEYS
    if extras:
        raise ValidationError(f"{path} contains unsupported keys: {', '.join(sorted(extras))}")
    field = condition.get("field")
    operator = condition.get("operator")
    if not isinstance(field, str) or not field:
        raise ValidationError(f"{path}.field is required")
    if field != "__customer_type__" and field not in known_fields:
        raise ValidationError(f"{path}.field refers to an unknown question")
    if operator not in CONDITION_OPERATORS:
        raise ValidationError(f"{path}.operator is not supported")
    if operator in {"equals", "not_equals", "in", "not_in", "greater_than", "less_than"} and "value" not in condition:
        raise ValidationError(f"{path}.value is required for {operator}")
    if operator in {"in", "not_in"} and not isinstance(condition.get("value"), list):
        raise ValidationError(f"{path}.value must be a list for {operator}")
    _reject_unsafe_text(condition, path)


def _validate_options(options, path):
    _ensure_list(options, path)
    if not options:
        raise ValidationError(f"{path} cannot be empty")
    values = []
    for index, option in enumerate(options):
        option_path = f"{path}[{index}]"
        _ensure_mapping(option, option_path)
        if set(option) - {"value", "label"}:
            raise ValidationError(f"{option_path} contains unsupported keys")
        value = option.get("value")
        if isinstance(value, (dict, list, bool)) or value is None:
            raise ValidationError(f"{option_path}.value must be a scalar")
        if not isinstance(option.get("label"), str) or not option["label"].strip():
            raise ValidationError(f"{option_path}.label is required")
        if value in values:
            raise ValidationError(f"{path} contains duplicate option values")
        values.append(value)
    return values


def _validate_validators(validators, path, question_type):
    if validators is None:
        return
    _ensure_mapping(validators, path)
    extras = set(validators) - VALIDATOR_ALLOWED_KEYS
    if extras:
        raise ValidationError(f"{path} contains unsupported validators: {', '.join(sorted(extras))}")
    for key, value in validators.items():
        if key in {"min", "max"}:
            _normalise_decimal(value, f"{path}.{key}")
        elif key in {"min_length", "max_length", "min_items", "max_items"}:
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValidationError(f"{path}.{key} must be a non-negative integer")
        elif key == "allowed_values":
            _ensure_list(value, f"{path}.{key}")
    if question_type in {"number", "decimal", "currency"} and "min" in validators and "max" in validators:
        if Decimal(str(validators["min"])) > Decimal(str(validators["max"])):
            raise ValidationError(f"{path}.min cannot exceed max")
    _reject_unsafe_text(validators, path)


def _validate_question(question, path, nested=False):
    _ensure_mapping(question, path)
    extras = set(question) - QUESTION_ALLOWED_KEYS
    if extras:
        raise ValidationError(f"{path} contains unsupported keys: {', '.join(sorted(extras))}")
    key = question.get("key")
    if not isinstance(key, str) or not QUESTION_KEY_RE.fullmatch(key):
        raise ValidationError(f"{path}.key must use lowercase letters, digits and underscores")
    question_type = question.get("type")
    if question_type not in FIELD_TYPES:
        raise ValidationError(f"{path}.type is not supported")
    if not isinstance(question.get("label"), str) or not question["label"].strip():
        raise ValidationError(f"{path}.label is required")
    for flag in ("required", "sensitive", "consent_required"):
        if flag in question and not isinstance(question[flag], bool):
            raise ValidationError(f"{path}.{flag} must be a boolean")
    if "display_order" in question:
        if not isinstance(question["display_order"], int) or isinstance(question["display_order"], bool):
            raise ValidationError(f"{path}.display_order must be an integer")
    customer_types = question.get("customer_types")
    if customer_types is not None:
        _ensure_list(customer_types, f"{path}.customer_types")
        if not customer_types or any(item not in CUSTOMER_TYPES for item in customer_types):
            raise ValidationError(f"{path}.customer_types contains an unsupported value")
    if question_type in {"select", "multiselect"}:
        _validate_options(question.get("options"), f"{path}.options")
    elif "options" in question:
        raise ValidationError(f"{path}.options is only valid for selection questions")
    if question_type == "repeating_section":
        if nested:
            raise ValidationError(f"{path} cannot be nested inside another repeating section")
        nested_questions = _ensure_list(question.get("questions"), f"{path}.questions")
        if not nested_questions:
            raise ValidationError(f"{path}.questions cannot be empty")
        for index, nested_question in enumerate(nested_questions):
            _validate_question(nested_question, f"{path}.questions[{index}]", nested=True)
    elif "questions" in question:
        raise ValidationError(f"{path}.questions is only valid for repeating sections")
    _validate_validators(question.get("validators"), f"{path}.validators", question_type)
    if "visible_when" in question:
        _ensure_list(question["visible_when"], f"{path}.visible_when")
    if question.get("sensitive") and question.get("consent_required") is False:
        raise ValidationError(f"{path} cannot disable consent for a sensitive question")
    _reject_unsafe_text(question, path)
    return question


def _flatten_questions(definition):
    questions = []
    for group_index, group in enumerate(definition["groups"]):
        for question_index, question in enumerate(group["questions"]):
            path = f"groups[{group_index}].questions[{question_index}]"
            questions.append((question, path, False))
            if question["type"] == "repeating_section":
                for nested_index, nested in enumerate(question["questions"]):
                    questions.append((nested, f"{path}.questions[{nested_index}]", True))
    return questions


def validate_questionnaire_definition(definition):
    _ensure_mapping(definition, "definition")
    extras = set(definition) - {
        "title",
        "description",
        "version",
        "language",
        "groups",
        "consent",
        "sensitivity_policy",
    }
    if extras:
        raise ValidationError(f"definition contains unsupported keys: {', '.join(sorted(extras))}")
    groups = _ensure_list(definition.get("groups"), "definition.groups")
    if not groups:
        raise ValidationError("definition.groups cannot be empty")
    for index, group in enumerate(groups):
        path = f"definition.groups[{index}]"
        _ensure_mapping(group, path)
        if set(group) - {"key", "label", "description", "questions", "display_order"}:
            raise ValidationError(f"{path} contains unsupported keys")
        if not isinstance(group.get("key"), str) or not group["key"].strip():
            raise ValidationError(f"{path}.key is required")
        if not isinstance(group.get("label"), str) or not group["label"].strip():
            raise ValidationError(f"{path}.label is required")
        questions = _ensure_list(group.get("questions"), f"{path}.questions")
        if not questions:
            raise ValidationError(f"{path}.questions cannot be empty")
        for question_index, question in enumerate(questions):
            _validate_question(question, f"{path}.questions[{question_index}]")

    flattened = _flatten_questions(definition)
    keys = [question["key"] for question, _, _ in flattened]
    duplicates = sorted({key for key in keys if keys.count(key) > 1})
    if duplicates:
        raise ValidationError(f"definition contains duplicate question keys: {', '.join(duplicates)}")
    known_fields = set(keys) | {"__customer_type__"}
    for question, path, _ in flattened:
        for condition_index, condition in enumerate(question.get("visible_when", [])):
            _validate_condition(condition, f"{path}.visible_when[{condition_index}]", known_fields)

    if any(question.get("sensitive") for question, _, _ in flattened):
        consent = _ensure_mapping(definition.get("consent"), "definition.consent")
        if set(consent) - CONSENT_ALLOWED_KEYS:
            raise ValidationError("definition.consent contains unsupported keys")
        for field_name in ("purpose", "text", "version"):
            if not isinstance(consent.get(field_name), str) or not consent[field_name].strip():
                raise ValidationError(f"definition.consent.{field_name} is required when sensitive questions are used")
        data_categories = _ensure_list(consent.get("data_categories"), "definition.consent.data_categories")
        if not data_categories:
            raise ValidationError("definition.consent.data_categories is required when sensitive questions are used")
    _reject_unsafe_text(definition, "definition")
    return definition


def validate_consent(consent, definition=None, required=False):
    if consent is None:
        if required:
            raise ValidationError("Explicit consent is required for sensitive information")
        return None
    _ensure_mapping(consent, "consent")
    extras = set(consent) - {"granted", "purpose", "text", "version", "method", "data_categories"}
    if extras:
        raise ValidationError(f"consent contains unsupported keys: {', '.join(sorted(extras))}")
    if consent.get("granted") is not True:
        raise ValidationError("Consent must be explicitly granted")
    for field_name in ("purpose", "text", "version", "method"):
        if not isinstance(consent.get(field_name), str) or not consent[field_name].strip():
            raise ValidationError(f"consent.{field_name} is required")
    if not isinstance(consent.get("data_categories"), list) or not consent["data_categories"]:
        raise ValidationError("consent.data_categories is required")
    if definition and definition.get("consent"):
        expected_version = definition["consent"].get("version")
        if expected_version and consent.get("version") != expected_version:
            raise ValidationError("Consent version does not match the questionnaire schema")
    _reject_unsafe_text(consent, "consent")
    return consent


def _question_applies(question, customer_type):
    allowed = question.get("customer_types")
    if not allowed:
        return True
    return customer_type in allowed or "all" in allowed


def _condition_matches(condition, context):
    actual = context.get(condition["field"])
    operator = condition["operator"]
    expected = condition.get("value")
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
        left = _normalise_decimal(actual, "answer")
        right = _normalise_decimal(expected, "condition")
        return left > right if operator == "greater_than" else left < right
    return False


def _is_visible(question, context):
    for condition in question.get("visible_when", []):
        if not _condition_matches(condition, context):
            return False
    return True


def _is_empty(value):
    if value is EMPTY or value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    if isinstance(value, (list, dict, tuple)) and not value:
        return True
    return False


def _validate_scalar_answer(question, value, path):
    question_type = question["type"]
    validators = question.get("validators", {})
    if question_type in {"text", "textarea", "short_text", "long_text", "address", "country", "file_upload", "json"}:
        if question_type == "address":
            _ensure_mapping(value, path)
            for field_name in ("line1", "city", "country"):
                if not isinstance(value.get(field_name), str) or not value[field_name].strip():
                    raise ValidationError(f"{path}.{field_name} is required")
        elif question_type == "json":
            _ensure_mapping(value, path)
        elif not isinstance(value, str):
            raise ValidationError(f"{path} must be text")
        if isinstance(value, str):
            if "min_length" in validators and len(value.strip()) < validators["min_length"]:
                raise ValidationError(f"{path} is too short")
            if "max_length" in validators and len(value.strip()) > validators["max_length"]:
                raise ValidationError(f"{path} is too long")
        _reject_unsafe_text(value, path)
        return
    if question_type in {"number", "decimal", "currency"}:
        number = _normalise_decimal(value, path)
        if "min" in validators and number < Decimal(str(validators["min"])):
            raise ValidationError(f"{path} is below the allowed minimum")
        if "max" in validators and number > Decimal(str(validators["max"])):
            raise ValidationError(f"{path} is above the allowed maximum")
        return
    if question_type == "boolean":
        if not isinstance(value, bool):
            raise ValidationError(f"{path} must be true or false")
        return
    if question_type == "date":
        if isinstance(value, date) and not isinstance(value, datetime):
            return
        if not isinstance(value, str):
            raise ValidationError(f"{path} must be an ISO date string")
        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValidationError(f"{path} must be a valid ISO date")
        return
    if question_type == "date_range":
        _ensure_mapping(value, path)
        if set(value) - {"start", "end"}:
            raise ValidationError(f"{path} contains unsupported keys")
        starts = []
        for field_name in ("start", "end"):
            raw = value.get(field_name)
            if not isinstance(raw, str):
                raise ValidationError(f"{path}.{field_name} must be an ISO date string")
            try:
                starts.append(date.fromisoformat(raw))
            except ValueError:
                raise ValidationError(f"{path}.{field_name} must be a valid ISO date")
        if starts[0] > starts[1]:
            raise ValidationError(f"{path}.start cannot be after end")
        return
    if question_type == "select":
        allowed = [option["value"] for option in question.get("options", [])]
        if value not in allowed:
            raise ValidationError(f"{path} is not an allowed option")
        return
    if question_type == "multiselect":
        _ensure_list(value, path)
        allowed = [option["value"] for option in question.get("options", [])]
        if "min_items" in validators and len(value) < validators["min_items"]:
            raise ValidationError(f"{path} contains too few selections")
        if "max_items" in validators and len(value) > validators["max_items"]:
            raise ValidationError(f"{path} contains too many selections")
        if any(item not in allowed for item in value):
            raise ValidationError(f"{path} contains an unsupported option")
        if len(set(value)) != len(value):
            raise ValidationError(f"{path} contains duplicate options")
        return
    raise ValidationError(f"{path} has an unsupported question type")


def _validate_nested_answers(question, value, path, outer_context):
    values = _ensure_list(value, path)
    if len(values) > 50:
        raise ValidationError(f"{path} cannot contain more than 50 entries")
    nested_questions = question["questions"]
    for item_index, item in enumerate(values):
        item_path = f"{path}[{item_index}]"
        _ensure_mapping(item, item_path)
        context = dict(outer_context)
        context.update(item)
        for nested in nested_questions:
            key = nested["key"]
            nested_path = f"{item_path}.{key}"
            if not _question_applies(nested, context.get("__customer_type__", "individual")):
                continue
            if not _is_visible(nested, context):
                continue
            answer = item.get(key, EMPTY)
            if nested.get("sensitive"):
                raise ValidationError(f"{nested_path} must be submitted as a sensitive answer")
            if _is_empty(answer):
                if nested.get("required"):
                    raise ValidationError(f"{nested_path} is required")
                continue
            _validate_scalar_answer(nested, answer, nested_path)


def validate_answer_set(definition, answers, sensitive_answers=None, customer_type="individual", consent=None):
    validate_questionnaire_definition(definition)
    _ensure_mapping(answers, "answers")
    sensitive_answers = _ensure_mapping(sensitive_answers or {}, "sensitive_answers")
    if customer_type not in CUSTOMER_TYPES:
        raise ValidationError("customer_type is not supported")
    context = dict(answers)
    context.update(sensitive_answers)
    context["__customer_type__"] = customer_type
    flattened = _flatten_questions(definition)
    known_top_level = {question["key"] for question in definition["groups"] for question in question["questions"]}
    for key in answers:
        if key not in known_top_level:
            raise ValidationError(f"answers contains unknown question '{key}'")
    for key in sensitive_answers:
        if key not in known_top_level:
            raise ValidationError(f"sensitive_answers contains unknown question '{key}'")
    sensitive_top_level = {question["key"] for question, _, nested in flattened if question.get("sensitive") and not nested}
    for key in sensitive_top_level:
        if key in answers:
            raise ValidationError(f"answers.{key} must be submitted in sensitive_answers")
    needs_consent = any(
        question.get("sensitive") and question.get("consent_required", True)
        for question, _, _ in flattened
        if _question_applies(question, customer_type)
    )
    if needs_consent:
        validate_consent(consent, definition, required=True)

    sanitized = {}
    sanitized_sensitive = {}
    for group in definition["groups"]:
        for question in group["questions"]:
            if not _question_applies(question, customer_type):
                continue
            if not _is_visible(question, context):
                continue
            key = question["key"]
            sensitive = bool(question.get("sensitive"))
            source = sensitive_answers if sensitive else answers
            answer = source.get(key, EMPTY)
            target = sanitized_sensitive if sensitive else sanitized
            label = "sensitive_answers" if sensitive else "answers"
            path = f"{label}.{key}"
            if _is_empty(answer):
                if question.get("required"):
                    raise ValidationError(f"{path} is required")
                continue
            if question["type"] == "repeating_section":
                _validate_nested_answers(question, answer, path, context)
            else:
                _validate_scalar_answer(question, answer, path)
            target[key] = answer
    return {"answers": sanitized, "sensitive_answers": sanitized_sensitive}


def validate_pricing_definition(strategy, definition):
    if strategy not in PRICING_STRATEGIES:
        raise ValidationError("Pricing strategy is not supported")
    _ensure_mapping(definition, "definition")
    base_keys = {"currency", "adjustments", "notes", "validity_days"}
    strategy_keys = {
        "fixed_premium": {"amount"},
        "rate_table": {"field", "bands"},
        "deterministic_rule": {"base_field", "factor", "min_premium", "max_premium"},
        "external_api": {"provider_reference", "instructions"},
        "manual_assessment": {"instructions"},
    }
    allowed = base_keys | strategy_keys[strategy]
    extras = set(definition) - allowed
    if extras:
        raise ValidationError(f"definition contains unsupported keys: {', '.join(sorted(extras))}")
    if strategy != "manual_assessment":
        _validate_currency(definition.get("currency"), "definition.currency")
    if "validity_days" in definition:
        validity_days = definition["validity_days"]
        if not isinstance(validity_days, int) or isinstance(validity_days, bool) or validity_days < 1 or validity_days > 365:
            raise ValidationError("definition.validity_days must be between 1 and 365")
    adjustments = definition.get("adjustments", [])
    _ensure_list(adjustments, "definition.adjustments")
    for index, adjustment in enumerate(adjustments):
        path = f"definition.adjustments[{index}]"
        _ensure_mapping(adjustment, path)
        if set(adjustment) - ADJUSTMENT_ALLOWED_KEYS:
            raise ValidationError(f"{path} contains unsupported keys")
        if not isinstance(adjustment.get("name"), str) or not adjustment["name"].strip():
            raise ValidationError(f"{path}.name is required")
        if adjustment.get("kind") not in ADJUSTMENT_KINDS:
            raise ValidationError(f"{path}.kind is not supported")
        _normalise_decimal(adjustment.get("amount"), f"{path}.amount", positive=True)

    if strategy == "fixed_premium":
        _normalise_decimal(definition.get("amount"), "definition.amount", positive=True)
    elif strategy == "rate_table":
        if not isinstance(definition.get("field"), str) or not definition["field"].strip():
            raise ValidationError("definition.field is required")
        bands = _ensure_list(definition.get("bands"), "definition.bands")
        if not bands:
            raise ValidationError("definition.bands cannot be empty")
        previous_max = None
        for index, band in enumerate(bands):
            path = f"definition.bands[{index}]"
            _ensure_mapping(band, path)
            if set(band) - {"min", "max", "amount"}:
                raise ValidationError(f"{path} contains unsupported keys")
            minimum = _normalise_decimal(band.get("min"), f"{path}.min")
            maximum = (
                None
                if band.get("max") in (None, "")
                else _normalise_decimal(band.get("max"), f"{path}.max", allow_zero=True)
            )
            if maximum is not None and minimum > maximum:
                raise ValidationError(f"{path}.min cannot exceed max")
            if previous_max is not None and minimum <= previous_max:
                raise ValidationError("definition.bands cannot overlap")
            previous_max = maximum
            _normalise_decimal(band.get("amount"), f"{path}.amount", positive=True)
    elif strategy == "deterministic_rule":
        if not isinstance(definition.get("base_field"), str) or not definition["base_field"].strip():
            raise ValidationError("definition.base_field is required")
        _normalise_decimal(definition.get("factor"), "definition.factor", positive=True)
        for field_name in ("min_premium", "max_premium"):
            if field_name in definition:
                _normalise_decimal(definition[field_name], f"definition.{field_name}", positive=True)
        if "min_premium" in definition and "max_premium" in definition:
            if Decimal(str(definition["min_premium"])) > Decimal(str(definition["max_premium"])):
                raise ValidationError("definition.min_premium cannot exceed max_premium")
    elif strategy == "external_api":
        if not isinstance(definition.get("provider_reference"), str) or not definition["provider_reference"].strip():
            raise ValidationError("definition.provider_reference is required")
        if not isinstance(definition.get("instructions"), str) or not definition["instructions"].strip():
            raise ValidationError("definition.instructions is required")
    elif strategy == "manual_assessment":
        if not isinstance(definition.get("instructions"), str) or not definition["instructions"].strip():
            raise ValidationError("definition.instructions is required")
    _reject_unsafe_text(definition, "definition")
    return definition


def validate_eligibility_definition(definition):
    _ensure_mapping(definition, "definition")
    extras = set(definition) - {"description", "default_result", "rules"}
    if extras:
        raise ValidationError(f"definition contains unsupported keys: {', '.join(sorted(extras))}")
    default_result = definition.get("default_result", "insurer_review")
    if default_result not in {"eligible", "insurer_review"}:
        raise ValidationError("definition.default_result cannot create an automatic rejection")
    rules = _ensure_list(definition.get("rules"), "definition.rules")
    if not rules:
        raise ValidationError("definition.rules cannot be empty")
    identifiers = set()
    for index, rule in enumerate(rules):
        path = f"definition.rules[{index}]"
        _ensure_mapping(rule, path)
        if set(rule) - RULE_ALLOWED_KEYS:
            raise ValidationError(f"{path} contains unsupported keys")
        identifier = rule.get("id")
        if not isinstance(identifier, str) or not identifier.strip():
            raise ValidationError(f"{path}.id is required")
        if identifier in identifiers:
            raise ValidationError("definition.rules contains duplicate ids")
        identifiers.add(identifier)
        if not isinstance(rule.get("field"), str) or not rule["field"].strip():
            raise ValidationError(f"{path}.field is required")
        if rule.get("operator") not in ELIGIBILITY_OPERATORS:
            raise ValidationError(f"{path}.operator is not supported")
        if rule.get("result") not in ELIGIBILITY_RESULTS:
            raise ValidationError(f"{path}.result is not supported")
        if not isinstance(rule.get("reason"), str) or not rule["reason"].strip():
            raise ValidationError(f"{path}.reason is required")
        if rule["operator"] not in {"required", "truthy", "falsy"} and "value" not in rule:
            raise ValidationError(f"{path}.value is required for this operator")
        if rule["operator"] in {"in", "not_in"} and not isinstance(rule.get("value"), list):
            raise ValidationError(f"{path}.value must be a list for this operator")
        if "priority" in rule and (not isinstance(rule["priority"], int) or isinstance(rule["priority"], bool)):
            raise ValidationError(f"{path}.priority must be an integer")
        customer_types = rule.get("customer_types")
        if customer_types is not None:
            _ensure_list(customer_types, f"{path}.customer_types")
            if any(item not in CUSTOMER_TYPES for item in customer_types):
                raise ValidationError(f"{path}.customer_types contains an unsupported value")
    _reject_unsafe_text(definition, "definition")
    return definition
