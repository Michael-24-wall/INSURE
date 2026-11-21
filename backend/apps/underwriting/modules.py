def _module(description, sections, document_types, referral_reasons, external_assessment=False, sensitive_categories=None):
    return {
        "description": description,
        "sections": [{"key": key, "label": label, "items": items} for key, label, items in sections],
        "document_types": document_types,
        "referral_reasons": referral_reasons,
        "external_assessment": external_assessment,
        "sensitive_categories": sensitive_categories or [],
    }


CATEGORY_MODULES = {
    "motor": _module(
        "Motor risk review structure for vehicle, usage and claims history checks.",
        [
            ("vehicle", "Vehicle details", ["registration", "vehicle_condition", "value_confirmation"]),
            ("usage", "Usage profile", ["private_or_commercial_use", "driver_experience", "garaging"]),
            ("history", "History", ["prior_claims", "prior_declines", "inspection"]),
        ],
        ["vehicle_registration", "inspection_report", "driver_identification"],
        ["vehicle inspection required", "commercial usage review", "unusual claims pattern"],
    ),
    "health_medical": _module(
        "Health risk review structure for disclosed information and supporting medical evidence.",
        [
            ("disclosure", "Disclosure", ["declaration_consent", "medical_history", "current_treatment"]),
            ("activity", "Lifestyle and occupation", ["occupational_exposure", "travel_exposure", "activity_level"]),
            ("evidence", "Supporting evidence", ["practitioner_report", "test_results", "consent_scope"]),
        ],
        ["medical_questionnaire", "practitioner_report", "test_results"],
        ["medical review required", "specialist opinion required", "incomplete disclosure"],
        external_assessment=True,
        sensitive_categories=["medical", "disability", "genetic"],
    ),
    "life": _module(
        "Life risk review structure for personal details, occupation and financial context.",
        [
            ("personal", "Personal details", ["age_confirmation", "identity", "smoking_status"]),
            ("occupation", "Occupation", ["duties", "hazard_exposure", "travel"]),
            ("financial", "Financial context", ["sum_insured_reason", "beneficiary_details", "existing_cover"]),
        ],
        ["identity_document", "medical_questionnaire", "income_evidence"],
        ["medical review required", "hazardous occupation review", "high sum insured review"],
        external_assessment=True,
        sensitive_categories=["medical", "lifestyle"],
    ),
    "business_commercial": _module(
        "Commercial risk review structure for entity, operations and exposure checks.",
        [
            ("entity", "Business profile", ["registration", "ownership", "sector"]),
            ("operations", "Operations", ["premises", "employees", "supply_chain"]),
            ("controls", "Controls", ["safety_controls", "fire_controls", "management_oversight"]),
        ],
        ["business_registration", "risk_assessment_report", "premises_photographs"],
        ["site review required", "high hazard sector", "incomplete control evidence"],
    ),
    "property_home": _module(
        "Property risk review structure for construction, occupancy and protection checks.",
        [
            ("property", "Property details", ["construction", "roof_type", "occupancy"]),
            ("location", "Location", ["flood_zone", "crime_exposure", "proximity"]),
            ("protection", "Protection", ["alarm", "fire_extinguisher", "security"]),
        ],
        ["property_schedule", "valuation_report", "photographs"],
        ["valuation required", "flood or subsidence review", "high risk location"],
    ),
    "travel": _module(
        "Travel risk review structure for itinerary, traveller profile and destination checks.",
        [
            ("trip", "Trip details", ["destinations", "travel_dates", "purpose"]),
            ("traveller", "Traveller profile", ["age", "health_declaration", "activities"]),
            ("cover", "Cover context", ["baggage_value", "medical_limit", "trip_frequency"]),
        ],
        ["travel_itinerary", "medical_declaration", "identification"],
        ["high risk destination", "adventure activity review", "medical declaration review"],
        sensitive_categories=["medical"],
    ),
    "marine_cargo": _module(
        "Marine and cargo risk review structure for vessel, cargo and route checks.",
        [
            ("cargo", "Cargo details", ["commodity", "packing", "declared_value"]),
            ("route", "Route", ["origin", "destination", "transshipment"]),
            ("carrier", "Carrier", ["carrier_credentials", "vessel_age", "safety_record"]),
        ],
        ["cargo_manifest", "bill_of_lading", "carrier_certificate"],
        ["route risk review", "carrier review", "high value cargo review"],
    ),
    "agriculture": _module(
        "Agriculture risk review structure for farm, crop and weather exposure checks.",
        [
            ("farm", "Farm profile", ["holding_size", "enterprise_type", "location"]),
            ("production", "Production", ["crop_cycle", "livestock_count", "irrigation"]),
            ("exposure", "Exposure", ["flood_history", "pest_history", "storage"]),
        ],
        ["farm_schedule", "land_title", "production_records"],
        ["weather exposure review", "pest or disease review", "storage inspection"],
    ),
    "personal_accident": _module(
        "Personal accident risk review structure for occupation, activities and benefit checks.",
        [
            ("person", "Person profile", ["age", "occupation", "identity"]),
            ("activities", "Activities", ["hazardous_sports", "driving_exposure", "travel"]),
            ("benefits", "Benefit context", ["benefit_level", "existing_cover", "beneficiary"]),
        ],
        ["identity_document", "occupation_details", "benefit_schedule"],
        ["hazardous activity review", "high benefit review", "occupational exposure review"],
        sensitive_categories=["medical", "disability"],
    ),
    "liability": _module(
        "Liability risk review structure for legal exposure, operations and limits checks.",
        [
            ("exposure", "Exposure", ["activity_type", "public_access", "employee_count"]),
            ("controls", "Controls", ["safety_policy", "incident_history", "contractual_terms"]),
            ("limits", "Limits", ["requested_limit", "prior_claims", "territory"]),
        ],
        ["liability_schedule", "safety_policy", "incident_history"],
        ["high limit review", "public access review", "prior incident review"],
    ),
}


def module_definition(stable_code):
    return CATEGORY_MODULES.get(stable_code)
