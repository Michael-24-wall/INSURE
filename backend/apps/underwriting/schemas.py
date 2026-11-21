import re

from django.core.exceptions import ValidationError

FIELD_RE = re.compile(r"^[a-z][a-z0-9_.]{1,79}$")
KEY_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
UNSAFE_WORD_RE = re.compile(r"\b(eval|exec|compile|lambda|import|subprocess|pickle|marshal|__import__)\b", re.I)
UNSAFE_MARKER_RE = re.compile(r"(__|javascript:|onerror=|onload=|<script|expression\s*\(|exec\s*\(|eval\s*\()", re.I)

CONFIG_STATUSES = {"draft", "submitted", "under_review", "approved", "rejected", "inactive"}
OPERATORS = {"equals", "not_equals", "in", "not_in", "truthy", "falsy", "greater_than", "less_than", "required"}
RECOMMENDATIONS = {"request_information", "refer", "external_assessment", "note"}
CONDITION_KINDS = {"condition", "exclusion", "limitation", "external_assessment"}

RULE_SET_ALLOWED_KEYS = {
    "description",
    "case_validity_days",
    "sections",
    "checks",
    "document_requirements",
    "referral_reasons",
    "external_assessments",
    "conditions",
}
SECTION_ALLOWED_KEYS = {"key", "label", "description", "items"}
CHECK_ALLOWED_KEYS = {"id", "label", "field", "operator", "value", "recommendation", "reason"}
DOCUMENT_REQUIREMENT_ALLOWED_KEYS = {"key", "document_type", "label", "instructions", "sensitive", "required", "due_days"}
CONDITION_ALLOWED_KEYS = {"kind", "title", "description", "required_action", "due_days"}
MODULE_ALLOWED_KEYS = {
    "description",
    "sections",
    "document_types",
    "referral_reasons",
    "external_assessment",
    "sensitive_categories",
}


def _mapping(value, path):
    if not isinstance(value, dict):
        raise ValidationError(f"{path} must be an object")
    return value


def _list(value, path, allow_empty=True):
    if not isinstance(value, list):
        raise ValidationError(f"{path} must be a list")
    if not allow_empty and not value:
        raise ValidationError(f"{path} cannot be empty")
    return value


def _text(value, path, required=True):
    if not isinstance(value, str) or (required and not value.strip()):
        raise ValidationError(f"{path} is required")
    _reject_unsafe_text(value, path)
    return value


def _reject_unsafe_text(value, path="definition"):
    if isinstance(value, str):
        if UNSAFE_WORD_RE.search(value) or UNSAFE_MARKER_RE.search(value):
            raise ValidationError(f"{path} contains unsupported configuration syntax")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            _reject_unsafe_text(key, f"{path}.key")
            _reject_unsafe_text(item, f"{path}.{key}")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _reject_unsafe_text(item, f"{path}[{index}]")


def _check_keys(value, allowed, path):
    extras = set(value) - allowed
    if extras:
        raise ValidationError(f"{path} contains unsupported keys: {', '.join(sorted(extras))}")


def _validate_check(check, path):
    _mapping(check, path)
    _check_keys(check, CHECK_ALLOWED_KEYS, path)
    _text(check.get("id"), f"{path}.id")
    if not KEY_RE.fullmatch(check["id"]):
        raise ValidationError(f"{path}.id must use lowercase letters, digits and underscores")
    _text(check.get("label"), f"{path}.label")
    field = _text(check.get("field"), f"{path}.field")
    if not FIELD_RE.fullmatch(field):
        raise ValidationError(f"{path}.field is not a supported field path")
    operator = check.get("operator")
    if operator not in OPERATORS:
        raise ValidationError(f"{path}.operator is not supported")
    recommendation = check.get("recommendation")
    if recommendation not in RECOMMENDATIONS:
        raise ValidationError(f"{path}.recommendation is not supported")
    if "reason" in check:
        _text(check["reason"], f"{path}.reason", required=False)


def _validate_document_requirement(requirement, path):
    _mapping(requirement, path)
    _check_keys(requirement, DOCUMENT_REQUIREMENT_ALLOWED_KEYS, path)
    _text(requirement.get("key"), f"{path}.key")
    if not KEY_RE.fullmatch(requirement["key"]):
        raise ValidationError(f"{path}.key must use lowercase letters, digits and underscores")
    _text(requirement.get("document_type"), f"{path}.document_type")
    _text(requirement.get("label"), f"{path}.label")
    if "instructions" in requirement:
        _text(requirement["instructions"], f"{path}.instructions", required=False)
    for flag in ("sensitive", "required"):
        if flag in requirement and not isinstance(requirement[flag], bool):
            raise ValidationError(f"{path}.{flag} must be a boolean")
    if "due_days" in requirement:
        if not isinstance(requirement["due_days"], int) or isinstance(requirement["due_days"], bool) or requirement["due_days"] < 1:
            raise ValidationError(f"{path}.due_days must be a positive integer")


def _validate_condition(condition, path):
    _mapping(condition, path)
    _check_keys(condition, CONDITION_ALLOWED_KEYS, path)
    kind = condition.get("kind")
    if kind not in CONDITION_KINDS:
        raise ValidationError(f"{path}.kind is not supported")
    _text(condition.get("title"), f"{path}.title")
    _text(condition.get("description"), f"{path}.description", required=False)
    if "required_action" in condition:
        _text(condition["required_action"], f"{path}.required_action", required=False)
    if "due_days" in condition:
        if not isinstance(condition["due_days"], int) or isinstance(condition["due_days"], bool) or condition["due_days"] < 1:
            raise ValidationError(f"{path}.due_days must be a positive integer")


def _validate_sections(sections, path, item_validator=None):
    for index, section in enumerate(_list(sections, path, allow_empty=False)):
        section_path = f"{path}[{index}]"
        _mapping(section, section_path)
        _check_keys(section, SECTION_ALLOWED_KEYS, section_path)
        _text(section.get("key"), f"{section_path}.key")
        _text(section.get("label"), f"{section_path}.label")
        if "description" in section:
            _text(section["description"], f"{section_path}.description", required=False)
        items = _list(section.get("items", []), f"{section_path}.items")
        if item_validator:
            for item_index, item in enumerate(items):
                item_validator(item, f"{section_path}.items[{item_index}]")
        else:
            for item_index, item in enumerate(items):
                _text(item, f"{section_path}.items[{item_index}]")


def validate_rule_set_definition(definition):
    _mapping(definition, "definition")
    _check_keys(definition, RULE_SET_ALLOWED_KEYS, "definition")
    if "description" in definition:
        _text(definition["description"], "definition.description", required=False)
    if "case_validity_days" in definition:
        value = definition["case_validity_days"]
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise ValidationError("definition.case_validity_days must be a positive integer")
    if "sections" in definition:
        _validate_sections(definition["sections"], "definition.sections")
    checks = _list(definition.get("checks", []), "definition.checks")
    for index, check in enumerate(checks):
        _validate_check(check, f"definition.checks[{index}]")
    check_ids = [check["id"] for check in checks]
    duplicates = sorted({item for item in check_ids if check_ids.count(item) > 1})
    if duplicates:
        raise ValidationError(f"definition.checks contains duplicate ids: {', '.join(duplicates)}")
    for index, requirement in enumerate(_list(definition.get("document_requirements", []), "definition.document_requirements")):
        _validate_document_requirement(requirement, f"definition.document_requirements[{index}]")
    for index, reason in enumerate(_list(definition.get("referral_reasons", []), "definition.referral_reasons")):
        _text(reason, f"definition.referral_reasons[{index}]")
    for index, assessment in enumerate(_list(definition.get("external_assessments", []), "definition.external_assessments")):
        _text(assessment, f"definition.external_assessments[{index}]")
    for index, condition in enumerate(_list(definition.get("conditions", []), "definition.conditions")):
        _validate_condition(condition, f"definition.conditions[{index}]")
    _reject_unsafe_text(definition, "definition")
    return definition


def validate_assessment_module_definition(definition):
    _mapping(definition, "definition")
    _check_keys(definition, MODULE_ALLOWED_KEYS, "definition")
    if "description" in definition:
        _text(definition["description"], "definition.description", required=False)
    _validate_sections(definition.get("sections"), "definition.sections")
    for index, document_type in enumerate(_list(definition.get("document_types", []), "definition.document_types")):
        _text(document_type, f"definition.document_types[{index}]")
    for index, reason in enumerate(_list(definition.get("referral_reasons", []), "definition.referral_reasons")):
        _text(reason, f"definition.referral_reasons[{index}]")
    for index, category in enumerate(_list(definition.get("sensitive_categories", []), "definition.sensitive_categories")):
        _text(category, f"definition.sensitive_categories[{index}]")
    if "external_assessment" in definition and not isinstance(definition["external_assessment"], bool):
        raise ValidationError("definition.external_assessment must be a boolean")
    _reject_unsafe_text(definition, "definition")
    return definition
