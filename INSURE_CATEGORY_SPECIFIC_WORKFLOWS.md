# INSURE CATEGORY-SPECIFIC WORKFLOWS

## Status

`LOCAL IMPLEMENTATION COMPLETE — PRODUCTION READINESS NOT CLAIMED.`

Source of truth: `backend/apps/common/category_workflows.py`. The generic `CategoryProfile` registry and legacy `InsuranceCategory` registry remain explicitly mapped; legacy slugs are preserved for existing Motor and category-interest behavior.

## Stable Code Map

| Required category | Stable code | Legacy slug | Questionnaire group | Application group |
|---|---|---|---|---|
| Motor | `motor` | `motor` | `vehicle_details` | `drivers` |
| Health & Medical | `health_medical` | `health` | `member_details` | `members` |
| Life | `life` | `life` | `life_details` | `beneficiaries` |
| Business & Commercial | `business_commercial` | `business` | `business_details` | `locations` |
| Property & Home | `property_home` | `property` | `property_details` | `high_value_items` |
| Travel | `travel` | `travel` | `travel_details` | `travellers` |
| Marine & Cargo | `marine_cargo` | `marine` | `cargo_details` | `consignments` |
| Agriculture | `agriculture` | `agriculture` | `farm_details` | `parcels` |
| Personal Accident | `personal_accident` | `accident` | `accident_details` | `occupation` |
| Liability | `liability` | `liability` | `liability_details` | `claims` |

## Lifecycle Metadata

| Stable code | Renewal modes | Default renewal mode | Sensitive data | Underwriting focus |
|---|---|---|---|---|
| `motor` | `renew` | `renew` | No | vehicle, driver and usage risk |
| `health_medical` | `renew` | `renew` | Yes | age, dependants, declared medical history and consent scope |
| `life` | `renew` | `renew` | No | age, sum assured, term, smoking status and beneficiary data |
| `business_commercial` | `renew`, `exposure_update` | `renew` | No | industry, turnover, employees, locations and exposure |
| `property_home` | `renew`, `valuation_update` | `renew` | No | construction, occupancy, valuation, perils and security |
| `travel` | `new_trip` | `new_trip` | Yes | dates, destinations, travellers, activities and medical declaration |
| `marine_cargo` | `repeat_shipment` | `repeat_shipment` | No | commodity, value, route, carrier, packaging and transit exposure |
| `agriculture` | `seasonal` | `seasonal` | No | enterprise, location, acreage or quantities, season and prior losses |
| `personal_accident` | `renew` | `renew` | No | age, occupation class, activities and benefit limits |
| `liability` | `renew`, `exposure_update` | `renew` | No | activity, exposure basis, limits, retroactive terms and prior claims |

## Claim Types and Required Documents

| Stable code | Claim types | Required documents |
|---|---|---|
| `motor` | `accident`, `third_party`, `theft`, `fire`, `windshield`, `other` | `identity_document`, `vehicle_registration`, `inspection_report_if_required` |
| `health_medical` | `illness`, `hospitalization`, `treatment`, `other` | `identity_document`, `member_schedule`, `medical_report_if_requested` |
| `life` | `death`, `covered_event`, `critical_illness`, `other` | `identity_document`, `medical_declaration`, `beneficiary_schedule` |
| `business_commercial` | `property_damage`, `business_interruption`, `liability`, `theft`, `other` | `identity_document`, `company_registration`, `premises_or_asset_schedule` |
| `property_home` | `fire`, `theft`, `flood`, `storm`, `property_damage`, `other` | `identity_document`, `proof_of_interest`, `valuation_or_inspection_report` |
| `travel` | `medical`, `baggage`, `cancellation`, `delay`, `personal_liability`, `other` | `identity_document`, `travel_itinerary`, `traveller_schedule` |
| `marine_cargo` | `cargo_loss`, `cargo_damage`, `delay`, `third_party`, `other` | `identity_document`, `commercial_invoice`, `packing_list`, `bill_of_lading_or_waybill` |
| `agriculture` | `crop_damage`, `livestock_loss`, `farm_property`, `weather_event`, `other` | `identity_document`, `farm_or_land_document`, `enterprise_schedule`, `inspection_report_if_required` |
| `personal_accident` | `accident`, `disability`, `medical_expenses`, `death`, `other` | `identity_document`, `occupation_declaration`, `beneficiary_document` |
| `liability` | `third_party`, `legal_notice`, `property_damage`, `bodily_injury`, `other` | `identity_document`, `business_registration`, `exposure_schedule`, `prior_claims_declaration` |

## Product Configuration Fields

| Stable code | Required fields | Optional fields |
|---|---|---|
| `motor` | none beyond the common product record | `inspection_required`, `third_party_limit` |
| `health_medical` | `coverage_basis`, `waiting_period_days` | `maternity_included`, `dental_optical_included`, `provider_network_notes` |
| `life` | `sum_assured_basis`, `beneficiary_change_requires_endorsement`, `policy_term_months` | `medical_referral_required` |
| `business_commercial` | `exposure_basis` | `business_interruption_included`, `location_count_basis`, `risk_questionnaire_reference` |
| `property_home` | `perils`, `valuation_basis`, `occupancy_basis` | `inspection_required` |
| `travel` | `trip_type`, `destination_band` | `emergency_medical_limit`, `baggage_limit` |
| `marine_cargo` | `transit_mode`, `cargo_class` | `survey_required`, `warehouse_to_warehouse` |
| `agriculture` | `season`, `enterprise_type`, `area_unit` | `external_data_source` |
| `personal_accident` | `occupation_class`, `benefit_schedule_reference` | `medical_expense_included` |
| `liability` | `liability_subtype`, `claims_basis`, `limit_basis` | `retroactive_date_required` |

## Workflow Implementation Notes

- Publication: all ten stable codes are publishable through `CategoryProfile.publication_available`; legacy `InsuranceCategory` slugs remain unchanged.
- Quotation: questionnaire definitions and category product-field metadata drive insurer configuration and dynamic quotation. Health & Medical and Travel are flagged as sensitive-data categories; required consent is enforced by the questionnaire workflow.
- Applications: category-specific repeatable groups are used for members, beneficiaries, locations, high-value items, travellers, consignments, parcels, occupation, and prior claims.
- Underwriting: one active seeded assessment module exists per category, and rule-set definitions carry the category underwriting focus.
- Documents: required-document records are created per product from `REQUIRED_DOCUMENTS` and `CATEGORY_DOCUMENT_FIELDS`; category claim types are asserted in claim tests.
- Direct payment: all category applications can use insurer-owned direct payment settings. Gateway success remains blocked by external sandbox configuration.
- Policy issuance: category-aware multiline policies are issued with snapshots, payment gating, certificate generation, and tenant-scoped access.
- Renewals: `MultilineRenewalCase` carries the category code and renewal mode. Travel, Marine & Cargo, and Agriculture use new-contract-style modes instead of conventional renewal wording.
- Frontend: public category pages expose the lifecycle metadata, and quotation links normalize stable codes and legacy slugs through `?category=`.

## External Boundaries

Live gateway sandbox, callbacks, IP allowlist, insurer APIs/pricing/products, private object storage, staging/backup/rollback/monitoring, external survey/weather/legal providers, and accounting/legal/regulatory approvals remain open. See `INSURECONNECT_REMAINING_BLOCKERS.md`.
