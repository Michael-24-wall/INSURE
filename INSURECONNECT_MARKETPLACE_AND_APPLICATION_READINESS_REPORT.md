# INSURECONNECT — Marketplace And Application Readiness Report

Date: 2026-11-22
Base HEAD: `b146e14c45b3c746cf8b4ad90cf61212a0a3aa23`

## Scope And Business Boundary

This report covers marketplace publishing, public discovery, broker content, customer engagement, application handoff, and the current local readiness classification.

INSURECONNECT is a marketplace/intermediary only. It is not an insurer, underwriter, premium custodian, escrow, settlement agent, or claims payer. Customers pay the relevant insurer directly. The platform holds no premiums and makes no automatic commission deduction, pooling, distribution, claims settlement, or unauthorized accounting posting.

Platform verification is distinct from independent regulatory authorization. Licensing, privacy/data protection, insurer/broker/dealer agreements, payment terms, customer terms, and KYC/AML remain unresolved and are not implied by verified status in the platform.

## Can Insurers Publish?

Yes, within the implemented local scope.

- Insurer-controlled publishing remains available through organization profiles, products, deals, catalog products, provider pages, admin moderation, and public product/deal endpoints.
- Insurers control their organization profiles, products, descriptions/coverage, approved premiums/pricing, eligibility, underwriting/application requirements, payment channels/instructions, applications, documents, decisions, policy workflows, renewals, claims, and reports.
- Public product/deal/catalog queries expose published or active records only.
- Insurer product/deal publication is moderated through existing lifecycle flows and is not equivalent to a production acceptance claim.

## Can Brokers Publish?

Yes, for governed marketplace content, within the implemented local scope.

- `backend/apps/broker_content` implements models, serializers, services, permissions, views, `urls.py`, `admin_urls.py`, `public_urls.py`, tests, and migration `0001_initial`.
- Supported content types are `article`, `guide`, `educational`, `announcement`, and `offer_update`.
- Broker authorship requires a verified broker. Insurer-linked offers require an active insurer-broker appointment that is within effective dates and permits referrals.
- Unverified, suspended, or rejected brokers cannot publish.
- Broker content can link to one publicly available insurer, product, deal, or catalog product. A linked offer must belong to the selected insurer.
- Brokers must never change insurer-owned premiums, policy conditions, exclusions, underwriting rules, or payment destinations.
- Verified/approved brokers may publish marketing, educational, announcement, and offer content without a claim of blanket insurer per-post manual approval, subject to moderation, reporting, takedown, audit, and fraud controls.

## Can Customers Browse And Apply?

Yes, within the implemented local scope.

- Public surfaces expose products, deals, catalog products, broker directory entries, publisher profiles, broker articles/guides/educational content, announcements, and offer updates.
- Frontend routes include `/marketplace`, `/marketplace/catalog`, `/marketplace/brokers`, `/marketplace/brokers/:brokerId`, `/marketplace/learn`, `/marketplace/announcements`, and `/marketplace/broker-content/:slug`.
- Customer routes include `/app/broker-content` for saved items, followed publishers, and content enquiries.
- Quotation requests and applications continue into insurer-controlled workflow, underwriting, documents, decisions, and policy issuance.
- Customer payments are directed to the relevant insurer; the platform does not custody premiums.

## Category Completeness

- Ten insurance categories remain represented across registries, questionnaires, underwriting, application schemas, quotation, workflow, policy issuance, claims, and assessments.
- Marketplace publication categories are insurer products, deals, and catalog products, plus broker content types `article`, `guide`, `educational`, `announcement`, and `offer_update`.
- Category-specific insurer-owned terms, pricing, eligibility, underwriting, and policy conditions remain insurer-controlled.
- The new broker content subsystem does not create or modify insurer-owned policy terms or payment destinations.

## Moderation, Reporting And Takedown

- Broker content lifecycle: `draft -> submitted -> under_review -> approved -> published`, with `information_required`, `rejected`, `suspended`, `expired`, `withdrawn`, and `taken_down` states.
- Admin moderation endpoints handle moderation, reports, takedowns, and enquiries under `/api/v1/admin/broker-content/`.
- Public reporting is available under `/api/v1/public/broker-content/reports/`.
- Version snapshots, moderation events, audit logging, prohibited-claim checks, and actor/status history are implemented.
- Reports cover misleading information, prohibited claims, outdated information, inappropriate content, and other reasons.
- Takedowns remove public visibility; public queries require published, active, not-taken-down, date-valid content with a verified broker and publicly available linked offers.
- Analytics additions record `content_view`, `content_save`, `content_follow`, `content_enquiry`, and `content_report` with generic target/publisher fields.

## Appointment Enforcement

- Broker authorship is role-gated to authenticated broker users with a broker profile.
- Insurer-linked content checks for an `ACTIVE` `InsurerBrokerAppointment` with the selected insurer, valid effective dates, no expiry, and `can_create_referrals`.
- Only one linked offer may be assigned, and the linked offer insurer must match the selected insurer.
- Only publicly available products, deals, and catalog products can be linked.
- Public visibility additionally checks broker verification, active broker user, license date validity, and linked-offer availability.
- Regulatory authorization of any broker remains a separate external/legal determination.

## Public Surfaces

- API: `/api/v1/public/broker-content/content/`, `/api/v1/public/broker-content/publishers/`, `/api/v1/public/broker-content/reports/`, `/api/v1/public/products/`, `/api/v1/public/deals/`, and `/api/v1/catalog/public/products/`.
- Frontend: broker directory, publisher profile, content list/detail, learning, announcements, marketplace, catalog marketplace, and customer broker content hub.
- Analytics dashboards were refreshed with marketplace/content links.
- Public surfaces are local implementation evidence only; they are not staging or production acceptance evidence.

## Known Gaps And Classifications

| # | Area | Classification |
| --- | --- | --- |
| 1 | Complete Phase 7 marketplace publishing for insurers and brokers | IMPLEMENTED BUT NOT FULLY TESTED. |
| 2 | Mandatory moderation for every publication | IMPLEMENTED AND TESTED. |
| 3 | Organization profiles and public directories | IMPLEMENTED BUT NOT FULLY TESTED. |
| 4 | Public offers, educational content and announcements | IMPLEMENTED BUT NOT FULLY TESTED. |
| 5 | Customer follows, saves, enquiries and quotation requests | IMPLEMENTED AND TESTED. |
| 6 | Marketplace search, filters and publisher analytics | IMPLEMENTED BUT NOT FULLY TESTED. |
| 7 | Renewal management | PARTIALLY IMPLEMENTED. |
| 8 | Notification and communications infrastructure | PARTIALLY IMPLEMENTED. |
| 9 | M-Pesa and Flutterwave sandbox integration | BLOCKED BY EXTERNAL DEPENDENCY. |
| 10 | Insurer API integrations | BLOCKED BY EXTERNAL DEPENDENCY. |
| 11 | Private document storage and backup/restore readiness | PARTIALLY IMPLEMENTED. |
| 12 | Accounting approval and posting readiness | REQUIRES PROFESSIONAL APPROVAL. |
| 13 | Security, regulatory and operational launch readiness | REQUIRES PROFESSIONAL APPROVAL. |

Specific marketplace gaps: exhaustive cross-publisher E2E is outstanding; full publisher analytics funnel acceptance is absent; insurer API, real sandbox payments, private storage, backup/restore, monitoring/rollback, staging acceptance, and professional regulatory/accounting approvals remain open.

## Readiness Conclusion

The marketplace and application layer is implemented and locally validated, with broker publishing now present and governed. It is not ready for staging acceptance, production go-live, or claims of regulatory authorization. The authoritative validation baseline and full 13-area detail are in `INSURECONNECT_MASTER_PLATFORM_COMPLETION_REPORT.md` and `INSURECONNECT_FINAL_GAP_AUDIT_REPORT.md`.
