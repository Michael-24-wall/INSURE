from django.db import migrations

CATEGORY_REGISTRY = [
    {
        "slug": "motor",
        "stable_code": "motor",
        "display_name": "Motor Insurance",
        "icon": "Car",
        "classification": "general",
        "publication_available": True,
        "coverage_types": ["third_party", "own_damage", "comprehensive", "passenger_liability", "windscreen"],
    },
    {
        "slug": "health",
        "stable_code": "health_medical",
        "display_name": "Health & Medical Insurance",
        "icon": "HeartPulse",
        "classification": "health",
        "publication_available": False,
        "coverage_types": ["inpatient", "outpatient", "maternity", "dental", "optical", "chronic_care"],
    },
    {
        "slug": "life",
        "stable_code": "life",
        "display_name": "Life Insurance",
        "icon": "Users",
        "classification": "life",
        "publication_available": False,
        "coverage_types": ["death_benefit", "critical_illness", "disability", "funeral", "education"],
    },
    {
        "slug": "business",
        "stable_code": "business_commercial",
        "display_name": "Business & Commercial Insurance",
        "icon": "Building2",
        "classification": "commercial",
        "publication_available": False,
        "coverage_types": ["property_damage", "business_interruption", "public_liability", "employers_liability", "stock"],
    },
    {
        "slug": "property",
        "stable_code": "property_home",
        "display_name": "Property & Home Insurance",
        "icon": "House",
        "classification": "property",
        "publication_available": False,
        "coverage_types": ["building", "contents", "fire", "flood", "theft", "liability"],
    },
    {
        "slug": "travel",
        "stable_code": "travel",
        "display_name": "Travel Insurance",
        "icon": "Plane",
        "classification": "travel",
        "publication_available": False,
        "coverage_types": ["trip_cancellation", "medical", "baggage", "delay", "personal_liability"],
    },
    {
        "slug": "marine",
        "stable_code": "marine_cargo",
        "display_name": "Marine & Cargo Insurance",
        "icon": "Ship",
        "classification": "marine",
        "publication_available": False,
        "coverage_types": ["cargo", "hull", "freight", "third_party_liability", "transit_delay"],
    },
    {
        "slug": "agriculture",
        "stable_code": "agriculture",
        "display_name": "Agriculture Insurance",
        "icon": "Wheat",
        "classification": "agriculture",
        "publication_available": False,
        "coverage_types": ["crops", "livestock", "farm_property", "machinery", "weather_index"],
    },
    {
        "slug": "accident",
        "stable_code": "personal_accident",
        "display_name": "Personal Accident Insurance",
        "icon": "ShieldPlus",
        "classification": "accident",
        "publication_available": False,
        "coverage_types": ["accidental_death", "permanent_disability", "temporary_disability", "medical_expenses"],
    },
    {
        "slug": "liability",
        "stable_code": "liability",
        "display_name": "Liability Insurance",
        "icon": "Scale",
        "classification": "liability",
        "publication_available": False,
        "coverage_types": ["public_liability", "professional_indemnity", "product_liability", "directors_officers"],
    },
]


def configuration_schema(entry):
    coverage_types = entry["coverage_types"]
    return {
        "product_configuration_fields": [
            {"key": "policy_term_months", "label": "Policy term (months)", "type": "number", "required": True},
            {
                "key": "sum_insured_basis",
                "label": "Sum insured basis",
                "type": "select",
                "required": True,
                "options": ["declared_value", "agreed_value", "per_schedule"],
            },
            {"key": "geographic_scope", "label": "Geographic scope", "type": "text", "required": True},
            {"key": "target_segment_notes", "label": "Target segment notes", "type": "textarea", "required": False},
        ],
        "customer_information_requirements": [
            {"key": "full_name", "label": "Full legal name", "type": "text", "required": True},
            {"key": "contact_details", "label": "Contact details", "type": "text", "required": True},
            {"key": "identification", "label": "Identification details", "type": "text", "required": True},
        ],
        "risk_information_requirements": [
            {"key": "risk_description", "label": "Risk description", "type": "textarea", "required": True},
            {"key": "prior_loss_history", "label": "Prior loss history", "type": "textarea", "required": False},
            {"key": "risk_address", "label": "Risk location / address", "type": "text", "required": False},
        ],
        "required_supporting_documents": [
            {"key": "identity_document", "label": "Identity document", "type": "text", "required": True},
            {"key": "risk_evidence", "label": "Risk evidence", "type": "text", "required": False},
        ],
        "coverage_structure": [
            {"key": "coverage_group", "label": "Coverage group", "type": "text", "required": True},
            {
                "key": "coverage_type",
                "label": "Coverage type",
                "type": "select",
                "required": True,
                "options": coverage_types,
            },
            {"key": "coverage_limit", "label": "Coverage limit", "type": "decimal", "required": False},
            {"key": "excess_or_deductible", "label": "Excess or deductible", "type": "decimal", "required": False},
            {"key": "waiting_period", "label": "Waiting period (days)", "type": "number", "required": False},
        ],
        "eligibility_rules": [
            {"key": "minimum_age", "label": "Minimum age", "type": "number", "required": False},
            {"key": "maximum_age", "label": "Maximum age", "type": "number", "required": False},
            {"key": "eligibility_notes", "label": "Eligibility notes", "type": "textarea", "required": False},
        ],
        "pricing_configuration": [
            {
                "key": "pricing_reference",
                "label": "Pricing configuration reference",
                "type": "text",
                "required": False,
            },
            {"key": "rating_basis_notes", "label": "Rating basis notes", "type": "textarea", "required": False},
        ],
        "underwriting_configuration": [
            {
                "key": "underwriting_reference",
                "label": "Underwriting configuration reference",
                "type": "text",
                "required": False,
            },
            {"key": "referral_notes", "label": "Referral notes", "type": "textarea", "required": False},
        ],
        "workflow_references": [
            {"key": "claims_workflow_reference", "label": "Claims workflow reference", "type": "text", "required": False},
            {
                "key": "endorsement_workflow_reference",
                "label": "Endorsement workflow reference",
                "type": "text",
                "required": False,
            },
        ],
    }


def seed(apps, schema_editor):
    InsuranceCategory = apps.get_model("insurance", "InsuranceCategory")
    CategoryProfile = apps.get_model("product_catalog", "CategoryProfile")
    CategoryConfiguration = apps.get_model("product_catalog", "CategoryConfiguration")

    for entry in CATEGORY_REGISTRY:
        category = InsuranceCategory.objects.filter(slug=entry["slug"]).first()
        if not category:
            continue
        profile, _ = CategoryProfile.objects.update_or_create(
            stable_code=entry["stable_code"],
            defaults={
                "category": category,
                "display_name": entry["display_name"],
                "description": category.description or category.tagline,
                "icon": entry["icon"],
                "active": True,
                "publication_available": entry["publication_available"],
                "regulatory_classification": {
                    "class": entry["classification"],
                    "line_of_business": entry["display_name"],
                },
                "supported_configuration": {
                    "coverage_model": "groups-items-packages",
                    "configuration_schema": "category-configuration-v1",
                    "coverage_types": entry["coverage_types"],
                },
            },
        )
        CategoryConfiguration.objects.update_or_create(
            category_profile=profile,
            schema_version=1,
            defaults={"status": "active", "data": configuration_schema(entry)},
        )


def unseed(apps, schema_editor):
    CategoryProfile = apps.get_model("product_catalog", "CategoryProfile")
    CategoryProfile.objects.filter(stable_code__in=[entry["stable_code"] for entry in CATEGORY_REGISTRY]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("product_catalog", "0001_initial"),
    ]

    operations = [migrations.RunPython(seed, unseed)]
