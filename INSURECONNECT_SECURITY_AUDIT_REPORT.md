# INSURECONNECT — Security Audit Report

Date: 2026-11-22  
Base HEAD: `b146e14c45b3c746cf8b4ad90cf61212a0a3aa23`  
Scope: local baseline security review. No staging acceptance, production acceptance, penetration test, or go-live approval is claimed.

## Conclusion

**No open Critical or High findings from prior audits remain.** Resolved controls are regression-tested at the local baseline. New subsystem work introduces low and informational considerations plus external/professional gates; it does not establish staging or production security acceptance.

## Classification labels used

- IMPLEMENTED AND TESTED.
- IMPLEMENTED BUT NOT FULLY TESTED.
- PARTIALLY IMPLEMENTED.
- NOT IMPLEMENTED.
- BLOCKED BY EXTERNAL DEPENDENCY.
- REQUIRES PROFESSIONAL APPROVAL.

## Resolved areas from prior audits

| Area | Classification | Control/evidence |
| --- | --- | --- |
| Inspections cross-tenant leak | IMPLEMENTED AND TESTED. | Unassigned fallback removed; protected report/photo download and inspector-only AI scoping. |
| Claim document download | IMPLEMENTED AND TESTED. | Explicit claimant, insurer-organization, and admin authorization checks. |
| Finance read exposure | IMPLEMENTED AND TESTED. | Chart, rates, currency, fees, and platform-only controls restricted to platform administrators. |
| Platform settings read/write | IMPLEMENTED AND TESTED. | Platform-only authorization on GET and mutation paths. |
| Payment refund claim branch | IMPLEMENTED AND TESTED. | Insurer resolution required for claim-linked payments. |
| AI risk scoping | IMPLEMENTED AND TESTED. | Insurer identifiers are scoped to authorized organizations. |
| SSRF controls | IMPLEMENTED AND TESTED. | Literal IP blocking, DNS resolution checks, pinned validated connections, and no-redirect handling. |
| Webhook fail-closed | IMPLEMENTED AND TESTED. | M-Pesa allowlist and Flutterwave hash required outside development; invalid/missing configuration rejects callbacks. |
| Dealer PII | IMPLEMENTED AND TESTED. | Active partnership required; phone returned only with consent. |
| Claim messaging | IMPLEMENTED AND TESTED. | Participant and recipient authorization enforced. |
| File content | IMPLEMENTED AND TESTED. | Executable magic-byte rejection on uploads. |
| Redirect handling defect from independent verification | IMPLEMENTED AND TESTED. | Redirects are deterministically rejected instead of silently re-added by the opener. |

## Current controls

| Control area | Classification | Evidence/basis |
| --- | --- | --- |
| Authentication | IMPLEMENTED AND TESTED. | JWT rotation, blacklist, token versioning, TOTP 2FA, lockout, and login rate limiting. |
| Object-level authorization | IMPLEMENTED AND TESTED. | Tenant isolation and IDOR checks across claims, vehicles, inspections, finance, documents, and organizations. |
| Protected documents | IMPLEMENTED AND TESTED. | Authenticated, object-level checked, private/non-cacheable delivery; no public document URLs. Protected multiline policy certificate downloads and renewal status guard remain in place. |
| Payment negative controls | IMPLEMENTED AND TESTED. | Backend tests cover webhook fail-closed, invalid/missing signatures, replay/duplicate protection, invalid confirmations, and amount/currency validation. No live payment calls were made. |
| Audit logging | IMPLEMENTED AND TESTED. | Sensitive state changes and moderation events are recorded. |
| Notification rendering regression | IMPLEMENTED AND TESTED. | Introduced NotificationSettings infinite render loop was fixed with derived `useMemo` state; frontend rerun passed 70/70. |

## Cross-tenant and RBAC evidence

The following denial behaviors were exercised locally:

- Another customer's quotation returns 404.
- Another customer's application returns 404.
- Another customer's vehicle returns 404.
- Dealer cannot see an unrelated customer quotation.
- Customer cannot access platform ledger controls; returns 403.
- Anonymous payments return 401.
- Finance test account cannot access platform-only ledger controls; returns 403.

These results support local authorization correctness. They do not replace staging acceptance or production security verification.

## New considerations from current work

### Broker content and public marketplace

| Consideration | Classification | Assessment |
| --- | --- | --- |
| Verified publishers | IMPLEMENTED AND TESTED. | Unverified, suspended, or rejected brokers cannot publish. |
| Appointment enforcement for insurer-linked offers | IMPLEMENTED AND TESTED. | Insurer-linked offers require an active insurer-broker appointment. |
| Broker must not alter insurer-owned terms | IMPLEMENTED AND TESTED. | Marketplace/intermediary boundary is enforced in code paths; insurers retain control of terms, pricing, exclusions, underwriting, and payment destinations. |
| Moderation lifecycle | IMPLEMENTED AND TESTED. | Draft, submit, review, approve, publish, reject, suspend, expire, withdraw, and takedown controls are present. |
| Reporting and takedown | IMPLEMENTED BUT NOT FULLY TESTED. | Code paths and audit events exist; operational takedown SLA and staging workflow exercise are absent. |
| Saves, follows, enquiries, and analytics events | IMPLEMENTED AND TESTED. | Customer content interactions and event recording are covered by local tests. |

### Direct-to-insurer payment configuration

| Consideration | Classification | Assessment |
| --- | --- | --- |
| No raw secrets | IMPLEMENTED AND TESTED. | Configuration endpoints do not expose raw credentials; secrets belong in the approved secret store. |
| Verified methods only | IMPLEMENTED AND TESTED. | Only verified/configured payment methods are usable through the tested paths. |
| Fail-closed without gateway config | IMPLEMENTED AND TESTED. | M-Pesa and card initiation fail closed when gateway configuration is absent. |
| No platform custody or journal change | IMPLEMENTED AND TESTED. | No platform-held premiums, pooling, distribution, automatic commission deduction, settlement posting, or journal mapping was added. |
| Sandbox/live verification | BLOCKED BY EXTERNAL DEPENDENCY. | Credentials, public HTTPS callbacks, webhook config, and IP allowlist are missing; no live calls. |

### Other current controls

| Area | Classification | Assessment |
| --- | --- | --- |
| Renewal case queue and notification preferences/deliveries | IMPLEMENTED AND TESTED. | Local regression coverage is green. |
| CI frontend lint/unit steps and staging DB-name correction | IMPLEMENTED AND TESTED. | Retained from earlier pass. |
| Private object storage | BLOCKED BY EXTERNAL DEPENDENCY. | Dependency/provider approval and provisioning are outstanding; no `django-storages` or `boto3` assumption. |
| Accounting changes | REQUIRES PROFESSIONAL APPROVAL. | No postings, mappings, reclassifications, or settlement journals are authorized without approval plus separate user authorization. |

## Residual low and informational items

- `CREDENTIAL_ENCRYPTION_KEY` can fall back to `SECRET_KEY` if unset; production must set it explicitly.
- `KYC_REQUIRED_FOR_POLICY_ISSUANCE` defaults off; production must enable it explicitly.
- CORS/CSRF origins default to development origins; production must set explicit approved origins.
- File extension and magic-byte consistency is not fully enforced, although executable content is rejected.
- A dedicated egress-allowlist proxy remains optional defence in depth for outbound integrations.
- Operational moderation/takedown SLA, staging workflow exercise, and publisher abuse-handling process are not accepted.
- Monitoring/alerting, backup/restore rehearsal, rollback proof, staging acceptance, and production deployment rehearsal were not performed.
- Platform verification is distinct from independent regulatory authorization.
- `INSURECONNECT_ACCOUNTING_APPROVAL.md` conflicts with `INSURECONNECT_INDEPENDENT_STAGING_ACCEPTANCE_REPORT.md` on account codes.
- `INSURECONNECT_ACCOUNTING_CONSISTENCY_REVIEW.md` contains a stale commission claim; current tested code uses debit-based account `4000` reporting.
- Accounting Option A remains unapproved: principal-vs-agent, client-money segregation, payer of record, net settlement basis, commission account direction, and dormant `6000`/`7000` are unresolved.

## Production security gates

Production security acceptance requires all of the following:

1. Repeat Critical/High finding review after staging deployment with production-like configuration.
2. Explicit production secrets, hosts, origins, cookie/TLS/HSTS settings, and credential encryption key; no development fallbacks.
3. M-Pesa and Flutterwave sandbox verification, then separate live-payment approval; no live calls without it.
4. Real insurer API contracts, endpoints, credentials, webhook configuration, and data-sharing terms.
5. Private object storage dependency/provider approval, provisioning, and private routing proof.
6. Verified backup and restore, monitoring/alerting, rollback proof, staging acceptance, and production deployment rehearsal.
7. Approved licensing, privacy/data protection, insurer/broker/dealer agreements, payment terms, customer terms, and KYC/AML policy.
8. Approved accounting position and no unauthorized postings, mappings, reclassifications, or settlement journals.
9. Operational moderation/takedown and audit-review process accepted.
10. Confirmation that brokers cannot alter insurer-owned terms, pricing, exclusions, underwriting, or payment destinations in staging and production.

## Final security position

Local security regression: **PASSED**.  
Staging/production security acceptance: **NOT CLAIMED**.  
Production go-live: **NOT APPROVED**.
