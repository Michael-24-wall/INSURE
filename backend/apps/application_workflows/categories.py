import re
from datetime import date

from django.core.exceptions import ValidationError

APPLICATION_SCHEMA_VERSION = 1


def field(key, label, type="text", required=False, options=None, validators=None, sensitive=False, help_text=""):
    definition = {
        "key": key,
        "label": label,
        "type": type,
        "required": required,
        "sensitive": sensitive,
        "help_text": help_text,
    }
    if options is not None:
        definition["options"] = list(options)
    if validators is not None:
        definition["validators"] = dict(validators)
    return definition


def section(key, label, fields):
    return {"key": key, "label": label, "fields": fields}


def group(key, label, fields, min_items=0, max_items=20):
    return {
        "key": key,
        "label": label,
        "fields": fields,
        "min_items": min_items,
        "max_items": max_items,
    }


def document(key, label, document_type, instructions=""):
    return {
        "key": key,
        "label": label,
        "document_type": document_type,
        "instructions": instructions,
        "required": False,
        "source": "category_structure",
    }


COMMON_FIELDS = [
    field("full_name", "Full legal name", required=True),
    field("id_number", "Identification number", required=True),
    field("date_of_birth", "Date of birth", type="date", required=True),
    field("email", "Email address", type="email", required=True),
    field("phone", "Mobile number", type="tel", required=True),
    field("address", "Physical address", type="textarea", required=True),
    field("county", "County", required=True),
]

IDENTITY_DOCUMENTS = [
    document("identity", "Identification document", "identity_document"),
    document("address_proof", "Proof of address", "proof_of_address"),
]

APPLICATION_SCHEMAS = {
    "motor": {
        "version": APPLICATION_SCHEMA_VERSION,
        "label": "Motor Insurance",
        "sections": [
            section("applicant", "Applicant", COMMON_FIELDS),
            section(
                "vehicle",
                "Vehicle and use",
                [
                    field("registration_number", "Registration number", required=True),
                    field("vehicle_make", "Make", required=True),
                    field("vehicle_model", "Model", required=True),
                    field("vehicle_year", "Year of manufacture", type="integer", required=True, validators={"min": 1900, "max": 2100}),
                    field("vehicle_value", "Current value", type="number", required=True, validators={"min": 0}),
                    field("vehicle_use", "Use of vehicle", type="select", required=True, options=["private", "commercial", "ride_hailing", "learner"]),
                    field("ownership", "Ownership", type="select", required=True, options=["individual", "company", "financed"]),
                    field("company_registration", "Company registration number"),
                    field("financier", "Financier"),
                ],
            ),
        ],
        "conditional_rules": [
            {"when": {"field": "ownership", "equals": "company"}, "requires": ["company_registration"]},
            {"when": {"field": "ownership", "equals": "financed"}, "requires": ["financier"]},
        ],
        "repeatable_groups": [
            group(
                "drivers",
                "Drivers",
                [
                    field("full_name", "Driver name", required=True),
                    field("license_number", "Licence number", required=True),
                    field("license_expiry", "Licence expiry", type="date", required=True),
                ],
                min_items=1,
                max_items=12,
            )
        ],
        "documents": IDENTITY_DOCUMENTS
        + [
            document("vehicle_logbook", "Vehicle logbook", "vehicle_logbook"),
            document("valuation", "Vehicle valuation", "valuation_report"),
        ],
    },
    "health_medical": {
        "version": APPLICATION_SCHEMA_VERSION,
        "label": "Health & Medical Insurance",
        "sections": [
            section("applicant", "Applicant", COMMON_FIELDS),
            section(
                "cover",
                "Cover details",
                [
                    field("cover_type", "Cover type", type="select", required=True, options=["individual", "family", "group"]),
                    field("member_count", "Number of members", type="integer", required=True, validators={"min": 1}),
                    field("pre_existing_conditions", "Pre-existing conditions", type="boolean", required=True),
                    field("condition_details", "Condition details", type="textarea", sensitive=True),
                ],
            ),
        ],
        "conditional_rules": [
            {"when": {"field": "pre_existing_conditions", "equals": True}, "requires": ["condition_details"]}
        ],
        "repeatable_groups": [
            group(
                "members",
                "Members",
                [
                    field("full_name", "Member name", required=True),
                    field("relationship", "Relationship", type="select", required=True, options=["self", "spouse", "child", "parent", "dependent"]),
                    field("date_of_birth", "Date of birth", type="date", required=True),
                ],
                min_items=1,
                max_items=30,
            )
        ],
        "documents": IDENTITY_DOCUMENTS
        + [
            document("medical_history", "Medical history statement", "medical_history", "Only when requested by the insurer."),
            document("birth_certificates", "Birth certificates", "birth_certificate"),
        ],
    },
    "life": {
        "version": APPLICATION_SCHEMA_VERSION,
        "label": "Life Insurance",
        "sections": [
            section("applicant", "Applicant", COMMON_FIELDS),
            section(
                "life_details",
                "Life cover",
                [
                    field("insured_full_name", "Life assured", required=True),
                    field("sum_insured", "Sum insured", type="number", required=True, validators={"min": 0}),
                    field("policy_term_years", "Policy term in years", type="integer", required=True, validators={"min": 1, "max": 60}),
                    field("smoker", "Smoker", type="boolean", required=True),
                    field("medical_history", "Medical history", type="textarea", sensitive=True),
                ],
            ),
        ],
        "conditional_rules": [],
        "repeatable_groups": [
            group(
                "beneficiaries",
                "Beneficiaries",
                [
                    field("full_name", "Beneficiary name", required=True),
                    field("relationship", "Relationship", required=True),
                    field("allocation_percent", "Allocation percent", type="number", required=True, validators={"min": 0, "max": 100}),
                ],
                min_items=1,
                max_items=10,
            )
        ],
        "documents": IDENTITY_DOCUMENTS
        + [
            document("medical_report", "Medical report", "medical_report", "Only when requested by the insurer."),
            document("income_proof", "Proof of income", "income_proof"),
        ],
    },
    "business_commercial": {
        "version": APPLICATION_SCHEMA_VERSION,
        "label": "Business & Commercial Insurance",
        "sections": [
            section("applicant", "Authorised applicant", COMMON_FIELDS),
            section(
                "business",
                "Business details",
                [
                    field("business_name", "Registered business name", required=True),
                    field("company_registration", "Company registration number", required=True),
                    field("industry", "Industry", required=True),
                    field("employee_count", "Employee count", type="integer", required=True, validators={"min": 1}),
                    field("annual_turnover", "Annual turnover", type="number", required=True, validators={"min": 0}),
                    field("premises_value", "Premises value", type="number", required=True, validators={"min": 0}),
                ],
            ),
        ],
        "conditional_rules": [],
        "repeatable_groups": [
            group(
                "locations",
                "Business locations",
                [
                    field("address", "Location address", type="textarea", required=True),
                    field("activity", "Activity at location", required=True),
                    field("value", "Location value", type="number", required=True, validators={"min": 0}),
                ],
                min_items=1,
                max_items=30,
            )
        ],
        "documents": IDENTITY_DOCUMENTS
        + [
            document("certificate_incorporation", "Certificate of incorporation", "certificate_of_incorporation"),
            document("financials", "Recent financial statements", "financial_statements"),
            document("risk_survey", "Risk survey", "risk_survey"),
        ],
    },
    "property_home": {
        "version": APPLICATION_SCHEMA_VERSION,
        "label": "Property & Home Insurance",
        "sections": [
            section("applicant", "Applicant", COMMON_FIELDS),
            section(
                "property",
                "Property details",
                [
                    field("property_address", "Property address", type="textarea", required=True),
                    field("property_type", "Property type", type="select", required=True, options=["house", "apartment", "commercial", "warehouse", "other"]),
                    field("property_value", "Replacement value", type="number", required=True, validators={"min": 0}),
                    field("occupancy", "Occupancy", type="select", required=True, options=["owner_occupied", "tenant_occupied", "vacant"]),
                    field("construction_type", "Construction type", required=True),
                    field("security_features", "Security features", type="textarea"),
                ],
            ),
        ],
        "conditional_rules": [],
        "repeatable_groups": [
            group(
                "high_value_items",
                "High-value items",
                [
                    field("description", "Description", required=True),
                    field("value", "Value", type="number", required=True, validators={"min": 0}),
                ],
                min_items=0,
                max_items=30,
            )
        ],
        "documents": IDENTITY_DOCUMENTS
        + [
            document("title_deed", "Title deed or lease", "property_title"),
            document("valuation", "Property valuation", "valuation_report"),
        ],
    },
    "travel": {
        "version": APPLICATION_SCHEMA_VERSION,
        "label": "Travel Insurance",
        "sections": [
            section("applicant", "Applicant", COMMON_FIELDS),
            section(
                "trip",
                "Trip details",
                [
                    field("destination", "Destination", required=True),
                    field("travel_from", "Departure date", type="date", required=True),
                    field("travel_to", "Return date", type="date", required=True),
                    field("trip_purpose", "Purpose of travel", type="select", required=True, options=["tourism", "business", "study", "medical", "other"]),
                    field("medical_conditions", "Medical conditions", type="textarea", sensitive=True),
                ],
            ),
        ],
        "conditional_rules": [],
        "repeatable_groups": [
            group(
                "travellers",
                "Travellers",
                [
                    field("full_name", "Traveller name", required=True),
                    field("date_of_birth", "Date of birth", type="date", required=True),
                    field("passport_number", "Passport number", required=True),
                ],
                min_items=1,
                max_items=30,
            )
        ],
        "documents": IDENTITY_DOCUMENTS
        + [
            document("passport", "Passport copy", "passport"),
            document("itinerary", "Travel itinerary", "travel_itinerary"),
        ],
    },
    "marine_cargo": {
        "version": APPLICATION_SCHEMA_VERSION,
        "label": "Marine & Cargo Insurance",
        "sections": [
            section("applicant", "Applicant", COMMON_FIELDS),
            section(
                "cargo",
                "Cargo and transit",
                [
                    field("cargo_type", "Cargo type", required=True),
                    field("cargo_value", "Cargo value", type="number", required=True, validators={"min": 0}),
                    field("route_from", "From", required=True),
                    field("route_to", "To", required=True),
                    field("vessel_name", "Vessel or carrier", required=True),
                    field("transit_date", "Transit date", type="date", required=True),
                    field("packaging", "Packaging", type="textarea"),
                ],
            ),
        ],
        "conditional_rules": [],
        "repeatable_groups": [
            group(
                "consignments",
                "Consignments",
                [
                    field("description", "Description", required=True),
                    field("value", "Value", type="number", required=True, validators={"min": 0}),
                    field("reference", "Consignment reference"),
                ],
                min_items=1,
                max_items=50,
            )
        ],
        "documents": IDENTITY_DOCUMENTS
        + [
            document("invoice", "Commercial invoice", "commercial_invoice"),
            document("bill_of_lading", "Bill of lading", "bill_of_lading"),
            document("packing_list", "Packing list", "packing_list"),
        ],
    },
    "agriculture": {
        "version": APPLICATION_SCHEMA_VERSION,
        "label": "Agriculture Insurance",
        "sections": [
            section("applicant", "Applicant", COMMON_FIELDS),
            section(
                "farm",
                "Farm details",
                [
                    field("farm_location", "Farm location", type="textarea", required=True),
                    field("farm_size_hectares", "Farm size in hectares", type="number", required=True, validators={"min": 0}),
                    field("activity_type", "Activity type", type="select", required=True, options=["crop", "livestock", "mixed", "aquaculture"]),
                    field("crop_or_livestock", "Crop or livestock", required=True),
                    field("irrigation", "Irrigation", type="boolean", required=True),
                    field("previous_losses", "Previous losses", type="textarea"),
                ],
            ),
        ],
        "conditional_rules": [],
        "repeatable_groups": [
            group(
                "parcels",
                "Farm parcels",
                [
                    field("parcel_reference", "Parcel reference", required=True),
                    field("size_hectares", "Size in hectares", type="number", required=True, validators={"min": 0}),
                    field("activity", "Activity", required=True),
                ],
                min_items=1,
                max_items=50,
            )
        ],
        "documents": IDENTITY_DOCUMENTS
        + [
            document("land_title", "Land title or lease", "land_title"),
            document("farm_plan", "Farm plan", "farm_plan"),
            document("yield_history", "Yield history", "yield_history"),
        ],
    },
    "personal_accident": {
        "version": APPLICATION_SCHEMA_VERSION,
        "label": "Personal Accident Insurance",
        "sections": [
            section("applicant", "Applicant", COMMON_FIELDS),
            section(
                "accident_cover",
                "Personal accident details",
                [
                    field("occupation", "Occupation", required=True),
                    field("annual_income", "Annual income", type="number", required=True, validators={"min": 0}),
                    field("cover_amount", "Cover amount", type="number", required=True, validators={"min": 0}),
                    field("hazardous_sports", "Hazardous sports", type="boolean", required=True),
                    field("hazard_details", "Hazard details", type="textarea"),
                ],
            ),
        ],
        "conditional_rules": [
            {"when": {"field": "hazardous_sports", "equals": True}, "requires": ["hazard_details"]}
        ],
        "repeatable_groups": [],
        "documents": IDENTITY_DOCUMENTS
        + [
            document("income_proof", "Proof of income", "income_proof"),
            document("occupation_evidence", "Occupation evidence", "occupation_evidence"),
        ],
    },
    "liability": {
        "version": APPLICATION_SCHEMA_VERSION,
        "label": "Liability Insurance",
        "sections": [
            section("applicant", "Applicant", COMMON_FIELDS),
            section(
                "liability",
                "Liability details",
                [
                    field("business_name", "Business name", required=True),
                    field("liability_type", "Liability type", type="select", required=True, options=["public", "product", "employers", "professional", "directors"]),
                    field("coverage_limit", "Coverage limit", type="number", required=True, validators={"min": 0}),
                    field("claims_history", "Previous claims", type="boolean", required=True),
                    field("claims_details", "Previous claims details", type="textarea"),
                ],
            ),
        ],
        "conditional_rules": [
            {"when": {"field": "claims_history", "equals": True}, "requires": ["claims_details"]}
        ],
        "repeatable_groups": [
            group(
                "claims",
                "Previous claims",
                [
                    field("claim_date", "Claim date", type="date", required=True),
                    field("description", "Description", type="textarea", required=True),
                    field("amount", "Amount", type="number", required=True, validators={"min": 0}),
                ],
                min_items=0,
                max_items=30,
            )
        ],
        "documents": IDENTITY_DOCUMENTS
        + [
            document("certificate_incorporation", "Certificate of incorporation", "certificate_of_incorporation"),
            document("claims_history", "Claims history statement", "claims_history"),
            document("contracts", "Relevant contracts", "contract"),
        ],
    },
}


def application_schema_catalog():
    return [
        {
            "code": code,
            "label": schema["label"],
            "version": schema["version"],
            "sections": schema["sections"],
            "conditional_rules": schema["conditional_rules"],
            "repeatable_groups": schema["repeatable_groups"],
            "documents": schema["documents"],
        }
        for code, schema in APPLICATION_SCHEMAS.items()
    ]


def get_application_schema(code, version=None):
    schema = APPLICATION_SCHEMAS.get(code)
    if not schema:
        raise ValidationError({"category": "Unsupported application category"})
    if version is not None and version != schema["version"]:
        raise ValidationError({"application_schema_version": "Unsupported application form version"})
    return schema


def _blank(value):
    return value is None or value == "" or value == [] or value == {}


def _validate_field(definition, value, path, errors):
    if _blank(value):
        if definition.get("required"):
            errors.append(f"{path}: This field is required")
        return
    expected = definition.get("type", "text")
    allowed_types = {"text", "textarea", "tel", "select", "email"}
    if expected in allowed_types and not isinstance(value, str):
        errors.append(f"{path}: Must be text")
        return
    if expected == "boolean" and not isinstance(value, bool):
        errors.append(f"{path}: Must be true or false")
        return
    if expected in {"number", "integer"}:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            errors.append(f"{path}: Must be a number")
            return
        if expected == "integer" and int(value) != value:
            errors.append(f"{path}: Must be a whole number")
            return
    if expected == "date":
        if not isinstance(value, str):
            errors.append(f"{path}: Must be an ISO date")
            return
        try:
            date.fromisoformat(value)
        except ValueError:
            errors.append(f"{path}: Must be an ISO date")
            return
    if expected == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        errors.append(f"{path}: Must be a valid email address")
    if expected == "select" and value not in definition.get("options", []):
        errors.append(f"{path}: Select a valid option")
    validators = definition.get("validators", {})
    if expected in {"number", "integer"}:
        if "min" in validators and value < validators["min"]:
            errors.append(f"{path}: Must be at least {validators['min']}")
        if "max" in validators and value > validators["max"]:
            errors.append(f"{path}: Must be at most {validators['max']}")


def _validate_fields(definitions, values, prefix, errors):
    for definition in definitions:
        key = definition["key"]
        _validate_field(definition, values.get(key), f"{prefix}.{key}" if prefix else key, errors)


def _condition_matches(rule, data):
    condition = rule.get("when", {})
    actual = data.get(condition.get("field"))
    if "equals" in condition:
        return actual == condition["equals"]
    if "in" in condition:
        return actual in condition["in"]
    return False


def validate_application_data(code, version, data):
    schema = get_application_schema(code, version)
    errors = []
    if not isinstance(data, dict):
        raise ValidationError({"data": "Application details must be an object"})

    allowed = set()
    for section_definition in schema["sections"]:
        for definition in section_definition["fields"]:
            allowed.add(definition["key"])
            _validate_field(definition, data.get(definition["key"]), definition["key"], errors)
    for group_definition in schema["repeatable_groups"]:
        allowed.add(group_definition["key"])
    for key in data:
        if key not in allowed:
            errors.append(f"{key}: Unknown field")

    for rule in schema["conditional_rules"]:
        if _condition_matches(rule, data):
            for key in rule.get("requires", []):
                if _blank(data.get(key)):
                    errors.append(f"{key}: Required because earlier answers require it")

    for group_definition in schema["repeatable_groups"]:
        key = group_definition["key"]
        items = data.get(key, [])
        if not isinstance(items, list):
            errors.append(f"{key}: Must be a list")
            continue
        if len(items) < group_definition.get("min_items", 0):
            errors.append(f"{key}: At least {group_definition['min_items']} entries are required")
        if len(items) > group_definition.get("max_items", 20):
            errors.append(f"{key}: At most {group_definition['max_items']} entries are allowed")
        group_keys = {definition["key"] for definition in group_definition["fields"]}
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(f"{key}[{index}]: Must be an object")
                continue
            _validate_fields(group_definition["fields"], item, f"{key}[{index}]", errors)
            for item_key in item:
                if item_key not in group_keys:
                    errors.append(f"{key}[{index}].{item_key}: Unknown field")

    if errors:
        raise ValidationError(errors)
    return data
