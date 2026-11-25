from django.core.exceptions import ValidationError

FIELD_TYPES = {
    "text",
    "textarea",
    "number",
    "decimal",
    "boolean",
    "date",
    "select",
    "multiselect",
    "json",
}

CONFIG_GROUPS = (
    "product_configuration_fields",
    "customer_information_requirements",
    "risk_information_requirements",
    "required_supporting_documents",
    "coverage_structure",
    "eligibility_rules",
    "pricing_configuration",
    "underwriting_configuration",
    "workflow_references",
)


def _validate_fields(value, group_name):
    if not isinstance(value, list):
        raise ValidationError(f"{group_name} must be a list")
    for item in value:
        if not isinstance(item, dict):
            raise ValidationError(f"{group_name} entries must be objects")
        if not item.get("key") or not item.get("label"):
            raise ValidationError(f"{group_name} entries require key and label")
        field_type = item.get("type")
        if field_type not in FIELD_TYPES:
            raise ValidationError(f"{group_name} has unsupported field type: {field_type}")
        if field_type in {"select", "multiselect"} and not isinstance(item.get("options"), list):
            raise ValidationError(f"{group_name} select fields require options")


def validate_category_configuration(data):
    if not isinstance(data, dict):
        raise ValidationError("Category configuration must be an object")
    for group in CONFIG_GROUPS:
        _validate_fields(data.get(group, []), group)
    return data


def validate_product_configuration(values, category_configuration):
    if not isinstance(values, dict):
        raise ValidationError("Product configuration values must be an object")
    definitions = (category_configuration.data or {}).get("product_configuration_fields", [])
    allowed = {}
    for item in definitions:
        if isinstance(item, dict) and item.get("key"):
            allowed[item["key"]] = item
    for key, definition in allowed.items():
        if definition.get("required") and key not in values:
            raise ValidationError(f"{key} is required")
    for key, value in values.items():
        if key not in allowed:
            raise ValidationError(f"Unsupported configuration key: {key}")
        definition = allowed[key]
        field_type = definition.get("type")
        if definition.get("required") and value in (None, "", [], {}):
            raise ValidationError(f"{key} is required")
        options = definition.get("options")
        if field_type == "select" and options is not None and value not in options:
            raise ValidationError(f"{key} has an invalid option")
        if field_type == "multiselect" and options is not None:
            if not isinstance(value, list) or any(entry not in options for entry in value):
                raise ValidationError(f"{key} has an invalid option")
        if field_type == "boolean" and not isinstance(value, bool):
            raise ValidationError(f"{key} must be a boolean")
        if field_type in {"number", "decimal"} and not isinstance(value, (int, float)):
            raise ValidationError(f"{key} must be numeric")
        if field_type == "json" and not isinstance(value, (dict, list)):
            raise ValidationError(f"{key} must be an object or list")
    return values
