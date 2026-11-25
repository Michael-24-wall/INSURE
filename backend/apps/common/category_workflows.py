from dataclasses import dataclass

MOTOR = "motor"
HEALTH_MEDICAL = "health_medical"
LIFE = "life"
BUSINESS_COMMERCIAL = "business_commercial"
PROPERTY_HOME = "property_home"
TRAVEL = "travel"
MARINE_CARGO = "marine_cargo"
AGRICULTURE = "agriculture"
PERSONAL_ACCIDENT = "personal_accident"
LIABILITY = "liability"

STABLE_CODES = (
    MOTOR,
    HEALTH_MEDICAL,
    LIFE,
    BUSINESS_COMMERCIAL,
    PROPERTY_HOME,
    TRAVEL,
    MARINE_CARGO,
    AGRICULTURE,
    PERSONAL_ACCIDENT,
    LIABILITY,
)

LEGACY_SLUGS = {
    MOTOR: "motor",
    HEALTH_MEDICAL: "health",
    LIFE: "life",
    BUSINESS_COMMERCIAL: "business",
    PROPERTY_HOME: "property",
    TRAVEL: "travel",
    MARINE_CARGO: "marine",
    AGRICULTURE: "agriculture",
    PERSONAL_ACCIDENT: "accident",
    LIABILITY: "liability",
}

RENEWAL_MODES = {
    MOTOR: ("renew",),
    HEALTH_MEDICAL: ("renew",),
    LIFE: ("renew",),
    BUSINESS_COMMERCIAL: ("renew", "exposure_update"),
    PROPERTY_HOME: ("renew", "valuation_update"),
    TRAVEL: ("new_trip",),
    MARINE_CARGO: ("repeat_shipment",),
    AGRICULTURE: ("seasonal",),
    PERSONAL_ACCIDENT: ("renew",),
    LIABILITY: ("renew", "exposure_update"),
}

DEFAULT_RENEWAL_MODE = {
    MOTOR: "renew",
    HEALTH_MEDICAL: "renew",
    LIFE: "renew",
    BUSINESS_COMMERCIAL: "renew",
    PROPERTY_HOME: "renew",
    TRAVEL: "new_trip",
    MARINE_CARGO: "repeat_shipment",
    AGRICULTURE: "seasonal",
    PERSONAL_ACCIDENT: "renew",
    LIABILITY: "renew",
}

QUESTIONNAIRE_GROUPS = {
    MOTOR: "vehicle_details",
    HEALTH_MEDICAL: "member_details",
    LIFE: "life_details",
    BUSINESS_COMMERCIAL: "business_details",
    PROPERTY_HOME: "property_details",
    TRAVEL: "travel_details",
    MARINE_CARGO: "cargo_details",
    AGRICULTURE: "farm_details",
    PERSONAL_ACCIDENT: "accident_details",
    LIABILITY: "liability_details",
}

APPLICATION_GROUPS = {
    MOTOR: "drivers",
    HEALTH_MEDICAL: "members",
    LIFE: "beneficiaries",
    BUSINESS_COMMERCIAL: "locations",
    PROPERTY_HOME: "high_value_items",
    TRAVEL: "travellers",
    MARINE_CARGO: "consignments",
    AGRICULTURE: "parcels",
    PERSONAL_ACCIDENT: "occupation",
    LIABILITY: "claims",
}

CLAIM_TYPES = {
    MOTOR: ("accident", "third_party", "theft", "fire", "windshield", "other"),
    HEALTH_MEDICAL: ("illness", "hospitalization", "treatment", "other"),
    LIFE: ("death", "covered_event", "critical_illness", "other"),
    BUSINESS_COMMERCIAL: ("property_damage", "business_interruption", "liability", "theft", "other"),
    PROPERTY_HOME: ("fire", "theft", "flood", "storm", "property_damage", "other"),
    TRAVEL: ("medical", "baggage", "cancellation", "delay", "personal_liability", "other"),
    MARINE_CARGO: ("cargo_loss", "cargo_damage", "delay", "third_party", "other"),
    AGRICULTURE: ("crop_damage", "livestock_loss", "farm_property", "weather_event", "other"),
    PERSONAL_ACCIDENT: ("accident", "disability", "medical_expenses", "death", "other"),
    LIABILITY: ("third_party", "legal_notice", "property_damage", "bodily_injury", "other"),
}

SENSITIVE_DATA = {
    MOTOR: False,
    HEALTH_MEDICAL: True,
    LIFE: False,
    BUSINESS_COMMERCIAL: False,
    PROPERTY_HOME: False,
    TRAVEL: True,
    MARINE_CARGO: False,
    AGRICULTURE: False,
    PERSONAL_ACCIDENT: False,
    LIABILITY: False,
}

UNDERWRITING_FOCUS = {
    MOTOR: "vehicle, driver and usage risk",
    HEALTH_MEDICAL: "age, dependants, declared medical history and consent scope",
    LIFE: "age, sum assured, term, smoking status and beneficiary data",
    BUSINESS_COMMERCIAL: "industry, turnover, employees, locations and exposure",
    PROPERTY_HOME: "construction, occupancy, valuation, perils and security",
    TRAVEL: "dates, destinations, travellers, activities and medical declaration",
    MARINE_CARGO: "commodity, value, route, carrier, packaging and transit exposure",
    AGRICULTURE: "enterprise, location, acreage or quantities, season and prior losses",
    PERSONAL_ACCIDENT: "age, occupation class, activities and benefit limits",
    LIABILITY: "activity, exposure basis, limits, retroactive terms and prior claims",
}

REQUIRED_DOCUMENTS = {
    MOTOR: ("identity_document", "vehicle_registration", "inspection_report_if_required"),
    HEALTH_MEDICAL: ("identity_document", "member_schedule", "medical_report_if_requested"),
    LIFE: ("identity_document", "medical_declaration", "beneficiary_schedule"),
    BUSINESS_COMMERCIAL: ("identity_document", "company_registration", "premises_or_asset_schedule"),
    PROPERTY_HOME: ("identity_document", "proof_of_interest", "valuation_or_inspection_report"),
    TRAVEL: ("identity_document", "travel_itinerary", "traveller_schedule"),
    MARINE_CARGO: ("identity_document", "commercial_invoice", "packing_list", "bill_of_lading_or_waybill"),
    AGRICULTURE: ("identity_document", "farm_or_land_document", "enterprise_schedule", "inspection_report_if_required"),
    PERSONAL_ACCIDENT: ("identity_document", "occupation_declaration", "beneficiary_document"),
    LIABILITY: ("identity_document", "business_registration", "exposure_schedule", "prior_claims_declaration"),
}

CATEGORY_PRODUCT_FIELDS = {
    MOTOR: (
        ("inspection_required", "Inspection required", "boolean", False, None),
        ("third_party_limit", "Third-party limit", "decimal", False, None),
    ),
    HEALTH_MEDICAL: (
        ("coverage_basis", "Coverage basis", "select", True, ["individual", "family", "corporate"]),
        ("waiting_period_days", "Waiting period (days)", "number", True, None),
        ("maternity_included", "Maternity included", "boolean", False, None),
        ("dental_optical_included", "Dental/optical included", "boolean", False, None),
        ("provider_network_notes", "Provider/network notes", "textarea", False, None),
    ),
    LIFE: (
        ("sum_assured_basis", "Sum assured basis", "select", True, ["fixed", "income_multiple", "schedule"]),
        ("beneficiary_change_requires_endorsement", "Beneficiary changes require endorsement", "boolean", True, None),
        ("medical_referral_required", "Medical referral required", "boolean", False, None),
        ("policy_term_months", "Policy term (months)", "number", True, None),
    ),
    BUSINESS_COMMERCIAL: (
        ("business_interruption_included", "Business interruption included", "boolean", False, None),
        ("exposure_basis", "Exposure basis", "select", True, ["turnover", "payroll", "assets", "mixed"]),
        ("location_count_basis", "Location count basis", "number", False, None),
        ("risk_questionnaire_reference", "Risk questionnaire reference", "text", False, None),
    ),
    PROPERTY_HOME: (
        ("perils", "Insured perils", "multiselect", True, ["fire", "theft", "flood", "storm", "other"]),
        ("valuation_basis", "Valuation basis", "select", True, ["replacement", "market", "agreed", "declared"]),
        ("occupancy_basis", "Occupancy basis", "select", True, ["owner_occupied", "tenant_occupied", "vacant", "commercial"]),
        ("inspection_required", "Inspection required", "boolean", False, None),
    ),
    TRAVEL: (
        ("trip_type", "Trip type", "select", True, ["single", "multi_trip", "annual"]),
        ("destination_band", "Destination band", "text", True, None),
        ("emergency_medical_limit", "Emergency medical limit", "decimal", False, None),
        ("baggage_limit", "Baggage limit", "decimal", False, None),
    ),
    MARINE_CARGO: (
        ("transit_mode", "Transit mode", "select", True, ["road", "sea", "air", "rail", "multimodal"]),
        ("cargo_class", "Cargo class", "text", True, None),
        ("survey_required", "Survey required", "boolean", False, None),
        ("warehouse_to_warehouse", "Warehouse-to-warehouse", "boolean", False, None),
    ),
    AGRICULTURE: (
        ("season", "Season", "text", True, None),
        ("enterprise_type", "Enterprise type", "select", True, ["crop", "livestock", "mixed"]),
        ("area_unit", "Area unit", "select", True, ["hectare", "acre", "livestock_count"]),
        ("external_data_source", "External data source reference", "text", False, None),
    ),
    PERSONAL_ACCIDENT: (
        ("occupation_class", "Occupation class", "select", True, ["low", "medium", "high"]),
        ("benefit_schedule_reference", "Benefit schedule reference", "text", True, None),
        ("medical_expense_included", "Medical expense benefit included", "boolean", False, None),
    ),
    LIABILITY: (
        ("liability_subtype", "Liability subtype", "select", True, ["public", "professional", "product", "directors_officers"]),
        ("claims_basis", "Claims basis", "select", True, ["claims_made", "occurrence"]),
        ("retroactive_date_required", "Retroactive date required", "boolean", False, None),
        ("limit_basis", "Limit basis", "select", True, ["per_claim", "aggregate", "both"]),
    ),
}

CATEGORY_DOCUMENT_FIELDS = {
    MOTOR: ("vehicle_registration", "inspection_report_if_required"),
    HEALTH_MEDICAL: ("member_schedule", "medical_report_if_requested"),
    LIFE: ("medical_declaration", "beneficiary_schedule"),
    BUSINESS_COMMERCIAL: ("company_registration", "premises_or_asset_schedule"),
    PROPERTY_HOME: ("proof_of_interest", "valuation_or_inspection_report"),
    TRAVEL: ("travel_itinerary", "traveller_schedule"),
    MARINE_CARGO: ("commercial_invoice", "packing_list", "bill_of_lading_or_waybill"),
    AGRICULTURE: ("farm_or_land_document", "enterprise_schedule", "inspection_report_if_required"),
    PERSONAL_ACCIDENT: ("occupation_declaration", "beneficiary_document"),
    LIABILITY: ("business_registration", "exposure_schedule", "prior_claims_declaration"),
}


@dataclass(frozen=True)
class CategoryWorkflow:
    stable_code: str
    legacy_slug: str
    questionnaire_group: str
    application_group: str
    renewal_modes: tuple
    default_renewal_mode: str
    claim_types: tuple
    sensitive_data: bool
    underwriting_focus: str
    required_documents: tuple

    @property
    def supports_conventional_renewal(self):
        return "renew" in self.renewal_modes


def _workflow(code):
    return CategoryWorkflow(
        stable_code=code,
        legacy_slug=LEGACY_SLUGS[code],
        questionnaire_group=QUESTIONNAIRE_GROUPS[code],
        application_group=APPLICATION_GROUPS[code],
        renewal_modes=RENEWAL_MODES[code],
        default_renewal_mode=DEFAULT_RENEWAL_MODE[code],
        claim_types=CLAIM_TYPES[code],
        sensitive_data=SENSITIVE_DATA[code],
        underwriting_focus=UNDERWRITING_FOCUS[code],
        required_documents=REQUIRED_DOCUMENTS[code],
    )


CATEGORY_WORKFLOWS = {code: _workflow(code) for code in STABLE_CODES}


def get_category_workflow(code):
    return CATEGORY_WORKFLOWS.get(code)


def assert_category_code(code):
    if code not in CATEGORY_WORKFLOWS:
        raise ValueError(f"Unsupported category code: {code}")
    return code


def allowed_renewal_modes(code):
    return CATEGORY_WORKFLOWS[assert_category_code(code)].renewal_modes


def default_renewal_mode(code):
    return CATEGORY_WORKFLOWS[assert_category_code(code)].default_renewal_mode
