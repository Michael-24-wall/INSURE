from django.db import migrations

STABLE_CODES = (
    "motor",
    "health_medical",
    "life",
    "business_commercial",
    "property_home",
    "travel",
    "marine_cargo",
    "agriculture",
    "personal_accident",
    "liability",
)

WORKFLOW_METADATA = {
    "motor": {
        "legacy_slug": "motor",
        "questionnaire_group": "vehicle_details",
        "application_group": "drivers",
        "renewal_modes": ["renew"],
        "default_renewal_mode": "renew",
        "claim_types": ["accident", "third_party", "theft", "fire", "windscreen", "other"],
        "sensitive_data": False,
        "underwriting_focus": "vehicle, driver and usage risk",
        "required_documents": ["identity_document", "vehicle_registration", "inspection_report_if_required"],
    },
    "health_medical": {
        "legacy_slug": "health",
        "questionnaire_group": "member_details",
        "application_group": "members",
        "renewal_modes": ["renew"],
        "default_renewal_mode": "renew",
        "claim_types": ["illness", "hospitalization", "treatment", "other"],
        "sensitive_data": True,
        "underwriting_focus": "age, dependants, declared medical history and consent scope",
        "required_documents": ["identity_document", "member_schedule", "medical_report_if_requested"],
    },
    "life": {
        "legacy_slug": "life",
        "questionnaire_group": "life_details",
        "application_group": "beneficiaries",
        "renewal_modes": ["renew"],
        "default_renewal_mode": "renew",
        "claim_types": ["death", "covered_event", "critical_illness", "other"],
        "sensitive_data": False,
        "underwriting_focus": "age, sum assured, term, smoking status and beneficiary data",
        "required_documents": ["identity_document", "medical_declaration", "beneficiary_schedule"],
    },
    "business_commercial": {
        "legacy_slug": "business",
        "questionnaire_group": "business_details",
        "application_group": "locations",
        "renewal_modes": ["renew", "exposure_update"],
        "default_renewal_mode": "renew",
        "claim_types": ["property_damage", "business_interruption", "liability", "theft", "other"],
        "sensitive_data": False,
        "underwriting_focus": "industry, turnover, employees, locations and exposure",
        "required_documents": ["identity_document", "company_registration", "premises_or_asset_schedule"],
    },
    "property_home": {
        "legacy_slug": "property",
        "questionnaire_group": "property_details",
        "application_group": "high_value_items",
        "renewal_modes": ["renew", "valuation_update"],
        "default_renewal_mode": "renew",
        "claim_types": ["fire", "theft", "flood", "storm", "property_damage", "other"],
        "sensitive_data": False,
        "underwriting_focus": "construction, occupancy, valuation, perils and security",
        "required_documents": ["identity_document", "proof_of_interest", "valuation_or_inspection_report"],
    },
    "travel": {
        "legacy_slug": "travel",
        "questionnaire_group": "travel_details",
        "application_group": "travellers",
        "renewal_modes": ["new_trip"],
        "default_renewal_mode": "new_trip",
        "claim_types": ["medical", "baggage", "cancellation", "delay", "personal_liability", "other"],
        "sensitive_data": True,
        "underwriting_focus": "dates, destinations, travellers, activities and medical declaration",
        "required_documents": ["identity_document", "travel_itinerary", "traveller_schedule"],
    },
    "marine_cargo": {
        "legacy_slug": "marine",
        "questionnaire_group": "cargo_details",
        "application_group": "consignments",
        "renewal_modes": ["repeat_shipment"],
        "default_renewal_mode": "repeat_shipment",
        "claim_types": ["cargo_loss", "cargo_damage", "delay", "third_party", "other"],
        "sensitive_data": False,
        "underwriting_focus": "commodity, value, route, carrier, packaging and transit exposure",
        "required_documents": ["identity_document", "commercial_invoice", "packing_list", "bill_of_lading_or_waybill"],
    },
    "agriculture": {
        "legacy_slug": "agriculture",
        "questionnaire_group": "farm_details",
        "application_group": "parcels",
        "renewal_modes": ["seasonal"],
        "default_renewal_mode": "seasonal",
        "claim_types": ["crop_damage", "livestock_loss", "farm_property", "weather_event", "other"],
        "sensitive_data": False,
        "underwriting_focus": "enterprise, location, acreage or quantities, season and prior losses",
        "required_documents": ["identity_document", "farm_or_land_document", "enterprise_schedule", "inspection_report_if_required"],
    },
    "personal_accident": {
        "legacy_slug": "accident",
        "questionnaire_group": "accident_details",
        "application_group": "occupation",
        "renewal_modes": ["renew"],
        "default_renewal_mode": "renew",
        "claim_types": ["accident", "disability", "medical_expenses", "death", "other"],
        "sensitive_data": False,
        "underwriting_focus": "age, occupation class, activities and benefit limits",
        "required_documents": ["identity_document", "occupation_declaration", "beneficiary_document"],
    },
    "liability": {
        "legacy_slug": "liability",
        "questionnaire_group": "liability_details",
        "application_group": "claims",
        "renewal_modes": ["renew", "exposure_update"],
        "default_renewal_mode": "renew",
        "claim_types": ["third_party", "legal_notice", "property_damage", "bodily_injury", "other"],
        "sensitive_data": False,
        "underwriting_focus": "activity, exposure basis, limits, retroactive terms and prior claims",
        "required_documents": ["identity_document", "business_registration", "exposure_schedule", "prior_claims_declaration"],
    },
}

PRODUCT_FIELDS = {
    "motor": [
        ("inspection_required", "Inspection required", "boolean", False, None),
        ("third_party_limit", "Third-party limit", "decimal", False, None),
    ],
    "health_medical": [
        ("coverage_basis", "Coverage basis", "select", True, ["individual", "family", "corporate"]),
        ("waiting_period_days", "Waiting period (days)", "number", True, None),
        ("maternity_included", "Maternity included", "boolean", False, None),
        ("dental_optical_included", "Dental/optical included", "boolean", False, None),
        ("provider_network_notes", "Provider/network notes", "textarea", False, None),
    ],
    "life": [
        ("sum_assured_basis", "Sum assured basis", "select", True, ["fixed", "income_multiple", "schedule"]),
        ("beneficiary_change_requires_endorsement", "Beneficiary changes require endorsement", "boolean", True, None),
        ("medical_referral_required", "Medical referral required", "boolean", False, None),
        ("policy_term_months", "Policy term (months)", "number", True, None),
    ],
    "business_commercial": [
        ("business_interruption_included", "Business interruption included", "boolean", False, None),
        ("exposure_basis", "Exposure basis", "select", True, ["turnover", "payroll", "assets", "mixed"]),
        ("location_count_basis", "Location count basis", "number", False, None),
        ("risk_questionnaire_reference", "Risk questionnaire reference", "text", False, None),
    ],
    "property_home": [
        ("perils", "Insured perils", "multiselect", True, ["fire", "theft", "flood", "storm", "other"]),
        ("valuation_basis", "Valuation basis", "select", True, ["replacement", "market", "agreed", "declared"]),
        ("occupancy_basis", "Occupancy basis", "select", True, ["owner_occupied", "tenant_occupied", "vacant", "commercial"]),
        ("inspection_required", "Inspection required", "boolean", False, None),
    ],
    "travel": [
        ("trip_type", "Trip type", "select", True, ["single", "multi_trip", "annual"]),
        ("destination_band", "Destination band", "text", True, None),
        ("emergency_medical_limit", "Emergency medical limit", "decimal", False, None),
        ("baggage_limit", "Baggage limit", "decimal", False, None),
    ],
    "marine_cargo": [
        ("transit_mode", "Transit mode", "select", True, ["road", "sea", "air", "rail", "multimodal"]),
        ("cargo_class", "Cargo class", "text", True, None),
        ("survey_required", "Survey required", "boolean", False, None),
        ("warehouse_to_warehouse", "Warehouse-to-warehouse", "boolean", False, None),
    ],
    "agriculture": [
        ("season", "Season", "text", True, None),
        ("enterprise_type", "Enterprise type", "select", True, ["crop", "livestock", "mixed"]),
        ("area_unit", "Area unit", "select", True, ["hectare", "acre", "livestock_count"]),
        ("external_data_source", "External data source reference", "text", False, None),
    ],
    "personal_accident": [
        ("occupation_class", "Occupation class", "select", True, ["low", "medium", "high"]),
        ("benefit_schedule_reference", "Benefit schedule reference", "text", True, None),
        ("medical_expense_included", "Medical expense benefit included", "boolean", False, None),
    ],
    "liability": [
        ("liability_subtype", "Liability subtype", "select", True, ["public", "professional", "product", "directors_officers"]),
        ("claims_basis", "Claims basis", "select", True, ["claims_made", "occurrence"]),
        ("retroactive_date_required", "Retroactive date required", "boolean", False, None),
        ("limit_basis", "Limit basis", "select", True, ["per_claim", "aggregate", "both"]),
    ],
}

DOCUMENT_KEYS = {
    "motor": {"vehicle_registration", "inspection_report_if_required"},
    "health_medical": {"member_schedule", "medical_report_if_requested"},
    "life": {"medical_declaration", "beneficiary_schedule"},
    "business_commercial": {"company_registration", "premises_or_asset_schedule"},
    "property_home": {"proof_of_interest", "valuation_or_inspection_report"},
    "travel": {"travel_itinerary", "traveller_schedule"},
    "marine_cargo": {"commercial_invoice", "packing_list", "bill_of_lading_or_waybill"},
    "agriculture": {"farm_or_land_document", "enterprise_schedule", "inspection_report_if_required"},
    "personal_accident": {"occupation_declaration", "beneficiary_document"},
    "liability": {"business_registration", "exposure_schedule", "prior_claims_declaration"},
}


def _field_definition(key, label, field_type, required, options):
    item = {"key": key, "label": label, "type": field_type, "required": required}
    if options is not None:
        item["options"] = options
    return item


def apply(apps, schema_editor):
    CategoryProfile = apps.get_model("product_catalog", "CategoryProfile")
    CategoryConfiguration = apps.get_model("product_catalog", "CategoryConfiguration")

    for code in STABLE_CODES:
        profile = CategoryProfile.objects.filter(stable_code=code).first()
        if not profile:
            continue
        supported = dict(profile.supported_configuration or {})
        coverage_types = supported.get("coverage_types", [])
        supported.update(
            {
                "coverage_model": "groups-items-packages",
                "configuration_schema": "category-configuration-v1",
                "coverage_types": coverage_types,
                "lifecycle_workflow": WORKFLOW_METADATA[code],
                "publication_scope": "insurer-products",
                "pricing_source": "insurer-configured",
            }
        )
        profile.publication_available = True
        profile.supported_configuration = supported
        profile.save(update_fields=["publication_available", "supported_configuration", "updated_at"])

        configuration = CategoryConfiguration.objects.filter(category_profile=profile, schema_version=1).first()
        if not configuration:
            continue
        data = dict(configuration.data or {})
        product_fields = list(data.get("product_configuration_fields", []))
        existing_keys = {item.get("key") for item in product_fields if isinstance(item, dict)}
        for key, label, field_type, required, options in PRODUCT_FIELDS[code]:
            if key not in existing_keys:
                product_fields.append(_field_definition(key, label, field_type, required, options))
        data["product_configuration_fields"] = product_fields

        documents = list(data.get("required_supporting_documents", []))
        existing_document_keys = {item.get("key") for item in documents if isinstance(item, dict)}
        for key in DOCUMENT_KEYS[code]:
            if key not in existing_document_keys:
                documents.append(
                    {
                        "key": key,
                        "label": key.replace("_", " ").title(),
                        "type": "text",
                        "required": False,
                    }
                )
        data["required_supporting_documents"] = documents
        configuration.data = data
        configuration.save(update_fields=["data", "updated_at"])


def revert(apps, schema_editor):
    CategoryProfile = apps.get_model("product_catalog", "CategoryProfile")
    CategoryConfiguration = apps.get_model("product_catalog", "CategoryConfiguration")

    for code in STABLE_CODES:
        profile = CategoryProfile.objects.filter(stable_code=code).first()
        if not profile:
            continue
        supported = dict(profile.supported_configuration or {})
        coverage_types = supported.get("coverage_types", [])
        supported.pop("lifecycle_workflow", None)
        supported.pop("publication_scope", None)
        supported.pop("pricing_source", None)
        profile.publication_available = code == "motor"
        profile.supported_configuration = {
            "coverage_model": "groups-items-packages",
            "configuration_schema": "category-configuration-v1",
            "coverage_types": coverage_types,
        }
        profile.save(update_fields=["publication_available", "supported_configuration", "updated_at"])

        configuration = CategoryConfiguration.objects.filter(category_profile=profile, schema_version=1).first()
        if not configuration:
            continue
        data = dict(configuration.data or {})
        product_fields = [
            item
            for item in data.get("product_configuration_fields", [])
            if item.get("key") not in {entry[0] for entry in PRODUCT_FIELDS[code]}
        ]
        documents = [
            item
            for item in data.get("required_supporting_documents", [])
            if item.get("key") not in DOCUMENT_KEYS[code]
        ]
        data["product_configuration_fields"] = product_fields
        data["required_supporting_documents"] = documents
        configuration.data = data
        configuration.save(update_fields=["data", "updated_at"])


class Migration(migrations.Migration):
    dependencies = [
        ("product_catalog", "0002_seed_category_registry"),
    ]

    operations = [migrations.RunPython(apply, revert)]
