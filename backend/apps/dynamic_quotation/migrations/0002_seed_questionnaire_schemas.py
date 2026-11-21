from django.db import migrations


def question(key, label, field_type, required=True, **kwargs):
    value = {"key": key, "label": label, "type": field_type, "required": required}
    value.update(kwargs)
    return value


def group(key, label, questions, description="", **kwargs):
    value = {"key": key, "label": label, "description": description, "questions": questions}
    value.update(kwargs)
    return value


def definition(title, description, groups, consent=None):
    value = {"title": title, "description": description, "version": 1, "groups": groups}
    if consent:
        value["consent"] = consent
    return value


HEALTH_CONSENT = {
    "purpose": "Collecting health information for insurer quotation assessment",
    "text": "I consent to the selected insurers receiving only the health information required to assess this quotation. This is not a request for insurance coverage.",
    "version": "health_sensitive_v1",
    "data_categories": ["health", "medical_history", "medication"],
    "required": True,
}


def build_definitions():
    common = group(
        "customer_profile",
        "Customer profile",
        [
            question("customer_type", "Who is this quotation for?", "select", options=[
                {"value": "individual", "label": "Individual"},
                {"value": "business", "label": "Business"},
            ]),
            question("full_name", "Full name", "text", validators={"min_length": 2, "max_length": 120}),
            question("email", "Email address", "text", validators={"max_length": 180}),
            question("phone", "Phone number", "text", validators={"min_length": 7, "max_length": 30}),
            question("country", "Country", "country"),
            question("address", "Address", "address"),
        ],
        "Information required by every insurer quotation workflow.",
    )

    return {
        "motor": definition(
            "Motor quotation information",
            "Initial information required to prepare a motor insurance quotation.",
            [
                common,
                group("vehicle_details", "Vehicle details", [
                    question("vehicle_registration", "Vehicle registration", "text", validators={"max_length": 30}),
                    question("vehicle_make", "Make", "text", validators={"max_length": 60}),
                    question("vehicle_model", "Model", "text", validators={"max_length": 60}),
                    question("vehicle_year", "Manufacturing year", "number", validators={"min": 1900, "max": 2100}),
                    question("vehicle_value", "Current vehicle value", "currency", validators={"min": 1}),
                    question("vehicle_usage", "Vehicle usage", "select", options=[
                        {"value": "private", "label": "Private"},
                        {"value": "commercial", "label": "Commercial"},
                        {"value": "ride_hailing", "label": "Ride hailing"},
                    ]),
                    question("garaging_location", "Usual garaging location", "text", validators={"max_length": 180}),
                ]),
                group("driving_history", "Driving history", [
                    question("licence_held_years", "Years licensed", "number", validators={"min": 0, "max": 80}),
                    question("claims_last_three_years", "Claims in the last three years", "number", validators={"min": 0, "max": 50}),
                    question("coverage_type", "Requested coverage", "select", options=[
                        {"value": "comprehensive", "label": "Comprehensive"},
                        {"value": "third_party", "label": "Third party"},
                    ]),
                    question("desired_start_date", "Desired cover start date", "date"),
                ]),
            ],
        ),
        "health_medical": definition(
            "Medical quotation information",
            "Initial information required to prepare a medical insurance quotation.",
            [
                common,
                group("member_details", "Member details", [
                    question("date_of_birth", "Date of birth", "date", sensitive=True),
                    question("occupation", "Occupation", "text", sensitive=True, validators={"max_length": 120}),
                    question("height_cm", "Height in centimetres", "number", sensitive=True, validators={"min": 30, "max": 250}),
                    question("weight_kg", "Weight in kilograms", "number", sensitive=True, validators={"min": 2, "max": 400}),
                    question("smoking_status", "Tobacco use", "select", sensitive=True, options=[
                        {"value": "never", "label": "Never"},
                        {"value": "former", "label": "Former"},
                        {"value": "current", "label": "Current"},
                    ]),
                    question("pre_existing_conditions", "Known medical conditions", "textarea", required=False, sensitive=True),
                    question("current_medication", "Current medication", "textarea", required=False, sensitive=True),
                    question("medical_report", "Medical report, if already available", "file_upload", required=False, sensitive=True),
                ], "Health information is collected only for insurer assessment and requires explicit consent."),
                group("coverage_request", "Coverage request", [
                    question("coverage_start_date", "Requested start date", "date"),
                    question("requested_cover_amount", "Requested cover amount", "currency", validators={"min": 1}),
                    question("coverage_basis", "Requested cover basis", "select", options=[
                        {"value": "individual", "label": "Individual"},
                        {"value": "family", "label": "Family"},
                    ]),
                    question("dependants", "Dependants to include", "repeating_section", required=False, questions=[
                        question("dependant_name", "Full name", "text", validators={"max_length": 120}),
                        question("dependant_relationship", "Relationship", "text", validators={"max_length": 60}),
                        question("dependant_date_of_birth", "Date of birth", "date"),
                    ]),
                ]),
            ],
            HEALTH_CONSENT,
        ),
        "life": definition(
            "Life quotation information",
            "Initial information required to prepare a life insurance quotation.",
            [
                common,
                group("life_details", "Life details", [
                    question("date_of_birth", "Date of birth", "date"),
                    question("occupation", "Occupation", "text", validators={"max_length": 120}),
                    question("smoking_status", "Tobacco use", "select", options=[
                        {"value": "never", "label": "Never"},
                        {"value": "former", "label": "Former"},
                        {"value": "current", "label": "Current"},
                    ]),
                    question("requested_sum_assured", "Requested sum assured", "currency", validators={"min": 1}),
                    question("policy_term_years", "Requested term in years", "number", validators={"min": 1, "max": 60}),
                    question("beneficiaries", "Proposed beneficiaries", "repeating_section", required=False, questions=[
                        question("beneficiary_name", "Full name", "text", validators={"max_length": 120}),
                        question("beneficiary_relationship", "Relationship", "text", validators={"max_length": 60}),
                    ]),
                ]),
            ],
        ),
        "business_commercial": definition(
            "Commercial quotation information",
            "Initial information required to prepare a commercial insurance quotation.",
            [
                common,
                group("business_details", "Business details", [
                    question("business_name", "Registered business name", "text", validators={"max_length": 160}),
                    question("registration_number", "Registration number", "text", validators={"max_length": 80}),
                    question("industry", "Industry", "text", validators={"max_length": 120}),
                    question("annual_turnover", "Annual turnover", "currency", validators={"min": 0}),
                    question("employee_count", "Number of employees", "number", validators={"min": 0, "max": 100000}),
                    question("premises_address", "Premises address", "address"),
                    question("requested_cover_type", "Requested cover", "select", options=[
                        {"value": "property", "label": "Property"},
                        {"value": "liability", "label": "Liability"},
                        {"value": "combined", "label": "Combined"},
                    ]),
                ]),
            ],
        ),
        "property_home": definition(
            "Property quotation information",
            "Initial information required to prepare a property insurance quotation.",
            [
                common,
                group("property_details", "Property details", [
                    question("property_type", "Property type", "select", options=[
                        {"value": "house", "label": "House"},
                        {"value": "apartment", "label": "Apartment"},
                        {"value": "commercial", "label": "Commercial building"},
                    ]),
                    question("property_address", "Property address", "address"),
                    question("construction_type", "Construction type", "text", validators={"max_length": 120}),
                    question("occupancy", "Occupancy", "select", options=[
                        {"value": "owner_occupied", "label": "Owner occupied"},
                        {"value": "tenant_occupied", "label": "Tenant occupied"},
                        {"value": "vacant", "label": "Vacant"},
                    ]),
                    question("sum_insured", "Requested sum insured", "currency", validators={"min": 1}),
                    question("security_features", "Security features", "multiselect", required=False, options=[
                        {"value": "alarm", "label": "Alarm"},
                        {"value": "guard", "label": "Guard"},
                        {"value": "cctv", "label": "CCTV"},
                        {"value": "gated", "label": "Gated compound"},
                    ]),
                ]),
            ],
        ),
        "travel": definition(
            "Travel quotation information",
            "Initial information required to prepare a travel insurance quotation.",
            [
                common,
                group("travel_details", "Travel details", [
                    question("travel_dates", "Travel dates", "date_range"),
                    question("destinations", "Destinations", "textarea", validators={"max_length": 500}),
                    question("trip_purpose", "Trip purpose", "select", options=[
                        {"value": "leisure", "label": "Leisure"},
                        {"value": "business", "label": "Business"},
                        {"value": "study", "label": "Study"},
                    ]),
                    question("travellers", "Travellers", "repeating_section", questions=[
                        question("traveller_name", "Full name", "text", validators={"max_length": 120}),
                        question("traveller_age", "Age", "number", validators={"min": 0, "max": 120}),
                        question("pre_existing_condition", "Known medical condition", "textarea", required=False),
                    ]),
                    question("planned_activities", "Planned activities", "multiselect", required=False, options=[
                        {"value": "standard", "label": "Standard tourism"},
                        {"value": "adventure", "label": "Adventure"},
                        {"value": "sports", "label": "Organised sports"},
                    ]),
                    question("traveller_medical_notes", "Traveller medical information", "textarea", required=False, sensitive=True),
                ], "Traveller medical information is collected only with explicit consent." ,),
            ],
            HEALTH_CONSENT,
        ),
        "marine_cargo": definition(
            "Marine cargo quotation information",
            "Initial information required to prepare a marine cargo insurance quotation.",
            [
                common,
                group("cargo_details", "Cargo details", [
                    question("cargo_type", "Cargo type", "text", validators={"max_length": 160}),
                    question("cargo_value", "Cargo value", "currency", validators={"min": 1}),
                    question("transport_mode", "Transport mode", "select", options=[
                        {"value": "road", "label": "Road"},
                        {"value": "sea", "label": "Sea"},
                        {"value": "air", "label": "Air"},
                        {"value": "rail", "label": "Rail"},
                    ]),
                    question("route_from", "From", "text", validators={"max_length": 180}),
                    question("route_to", "To", "text", validators={"max_length": 180}),
                    question("packaging", "Packaging", "text", validators={"max_length": 160}),
                    question("vessel_or_carrier", "Vessel or carrier", "text", required=False, validators={"max_length": 160}),
                    question("incoterm", "Incoterm", "text", required=False, validators={"max_length": 40}),
                ]),
            ],
        ),
        "agriculture": definition(
            "Agriculture quotation information",
            "Initial information required to prepare an agriculture insurance quotation.",
            [
                common,
                group("farm_details", "Farm details", [
                    question("farm_type", "Farm type", "select", options=[
                        {"value": "crop", "label": "Crop"},
                        {"value": "livestock", "label": "Livestock"},
                        {"value": "mixed", "label": "Mixed"},
                    ]),
                    question("farm_location", "Farm location", "address"),
                    question("farm_size_hectares", "Farm size in hectares", "decimal", validators={"min": 0.01}),
                    question("primary_enterprise", "Primary crop or livestock", "text", validators={"max_length": 160}),
                    question("irrigation_method", "Irrigation method", "select", required=False, options=[
                        {"value": "rainfed", "label": "Rain fed"},
                        {"value": "irrigated", "label": "Irrigated"},
                        {"value": "mixed", "label": "Mixed"},
                    ]),
                    question("previous_losses", "Previous losses", "textarea", required=False, validators={"max_length": 500}),
                ]),
            ],
        ),
        "personal_accident": definition(
            "Personal accident quotation information",
            "Initial information required to prepare a personal accident insurance quotation.",
            [
                common,
                group("accident_details", "Personal details", [
                    question("date_of_birth", "Date of birth", "date"),
                    question("occupation", "Occupation", "text", validators={"max_length": 120}),
                    question("occupation_class", "Occupation class", "select", options=[
                        {"value": "low", "label": "Low"},
                        {"value": "medium", "label": "Medium"},
                        {"value": "high", "label": "High"},
                    ]),
                    question("requested_sum_insured", "Requested sum insured", "currency", validators={"min": 1}),
                    question("hazardous_activities", "Hazardous activities", "textarea", required=False, validators={"max_length": 500}),
                    question("beneficiary_name", "Beneficiary name", "text", validators={"max_length": 120}),
                ]),
            ],
        ),
        "liability": definition(
            "Liability quotation information",
            "Initial information required to prepare a liability insurance quotation.",
            [
                common,
                group("liability_details", "Liability details", [
                    question("business_activity", "Business activity", "text", validators={"max_length": 160}),
                    question("annual_turnover", "Annual turnover", "currency", validators={"min": 0}),
                    question("premises_address", "Premises address", "address"),
                    question("employee_count", "Number of employees", "number", validators={"min": 0, "max": 100000}),
                    question("prior_claims", "Prior claims", "textarea", required=False, validators={"max_length": 500}),
                    question("requested_limit", "Requested liability limit", "currency", validators={"min": 1}),
                ]),
            ],
        ),
    }


def seed_questionnaires(apps, schema_editor):
    category_model = apps.get_model("product_catalog", "CategoryProfile")
    schema_model = apps.get_model("dynamic_quotation", "QuestionnaireSchema")
    definitions = build_definitions()
    for stable_code, definition_data in definitions.items():
        category = category_model.objects.filter(stable_code=stable_code).first()
        if not category:
            continue
        schema_model.objects.get_or_create(
            category_profile=category,
            version=1,
            insurer=None,
            product=None,
            defaults={
                "status": "approved",
                "definition": definition_data,
                "approved_at": None,
            },
        )


def remove_questionnaires(apps, schema_editor):
    schema_model = apps.get_model("dynamic_quotation", "QuestionnaireSchema")
    schema_model.objects.filter(insurer__isnull=True, product__isnull=True, version=1).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("product_catalog", "0002_seed_category_registry"),
        ("dynamic_quotation", "0001_initial"),
    ]

    operations = [migrations.RunPython(seed_questionnaires, remove_questionnaires)]
