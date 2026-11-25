# INSURECONNECT — Deployment Runbook

Date: 2026-11-22  
Base HEAD: `b146e14c45b3c746cf8b4ad90cf61212a0a3aa23`  
Status: PREPARED — DO NOT DEPLOY WITHOUT APPROVAL.

This runbook was prepared only. No commit, push, staging deployment, production deployment, external call, database reset, or production change was performed in this reporting pass.

## 1. Authority and scope

Deployment is authorized only after all of the following are explicitly approved:

- Controlled staging acceptance for the current baseline.
- Production go-live authorization.
- Payment sandbox verification for M-Pesa and Flutterwave; no live calls without separate approval.
- Real insurer API contracts, endpoints, credentials, and webhook arrangements.
- Private object storage dependency/provider approval and provisioning.
- Backup/restore rehearsal, monitoring/alerting validation, rollback proof, and production deployment rehearsal.
- Accounting, licensing, privacy/data protection, partner agreement, payment term, customer term, and KYC/AML approvals.

Business scope remains marketplace/intermediary only. INSURECONNECT is not an insurer, underwriter, premium custodian, escrow, settlement agent, or claims payer. Customers pay the relevant insurer directly. The platform does not hold or distribute premiums, pool funds, automatically deduct commission, settle claims, or make unauthorized accounting postings.

## 2. Architecture to deploy

- Application server: Gunicorn serving `config.wsgi:application` with the approved worker/timeout settings from the backend image command.
- Background work: Celery worker and Celery beat for reconciliation, expiry, renewal reminders, and scheduled tasks.
- Reverse proxy: nginx serves the built SPA and proxies API, media, static, and admin paths to the backend service.
- Data services: PostgreSQL for the application database and Redis for cache, broker, and Celery result storage.
- File storage: local protected media delivery exists. Private object storage is blocked by dependency/provider approval and provisioning; do not assume `django-storages` or `boto3`.
- Observability: structured application logs and optional error reporting. Monitoring/alerting is not accepted until explicitly configured and tested.

## 3. Prerequisites

### 3.1 Approvals and evidence

- Approved image tags tied to the accepted artifact.
- Accepted staging test evidence for the current baseline.
- Approved migration list; confirm all migrations are additive and review any non-additive change before proceeding.
- Verified backup and restore evidence.
- Approved secrets delivery through the secret store.
- Approved TLS certificate and domain configuration.
- Approved network/firewall rules, including webhook callback and IP allowlist requirements.
- Approved accounting position; no journal, account mapping, reclassification, or settlement posting change is authorized without professional approval plus separate user authorization.

### 3.2 Infrastructure

- Separate staging and production databases, credentials, and volumes. Never share them.
- PostgreSQL database and role prepared with least privilege.
- Redis instance(s) prepared for cache, broker, and result backend.
- SMTP relay prepared for notification email.
- Backup destination and retention policy prepared.
- Log aggregation and alerting destinations prepared.
- Private object storage prepared only if approval and provisioning are complete.

## 4. Required environment variable names only

No values, credentials, or secrets are included here. Supply values only through the approved secret store or protected deployment environment. Never commit them to source control.

### 4.1 Core backend

- `DJANGO_SETTINGS_MODULE`
- `DJANGO_DEBUG`
- `DJANGO_SECRET_KEY`
- `DJANGO_ALLOWED_HOSTS`
- `FRONTEND_URL`
- `SITE_URL`
- `CORS_ALLOWED_ORIGINS`
- `CSRF_TRUSTED_ORIGINS`
- `DATABASE_URL`
- `MEDIA_ROOT`
- `REDIS_URL`
- `CACHE_URL`
- `CELERY_BROKER_URL`
- `CELERY_RESULT_BACKEND`
- `CELERY_TASK_ALWAYS_EAGER`
- `CREDENTIAL_ENCRYPTION_KEY`
- `CREDENTIAL_ENCRYPTION_PREVIOUS_KEYS`
- `KYC_REQUIRED_FOR_POLICY_ISSUANCE`
- `SECURE_SSL_REDIRECT`
- `SESSION_COOKIE_SECURE`
- `CSRF_COOKIE_SECURE`
- `SECURE_HSTS_SECONDS`
- `SECURE_HSTS_INCLUDE_SUBDOMAINS`
- `SECURE_HSTS_PRELOAD`
- `SECURE_REFERRER_POLICY`
- `LOG_LEVEL`

### 4.2 Payment integration, only after approval

- `M_PESA_CONSUMER_KEY`
- `M_PESA_CONSUMER_SECRET`
- `M_PESA_SHORTCODE`
- `M_PESA_PASSKEY`
- `M_PESA_CALLBACK_URL`
- `M_PESA_ENV`
- `M_PESA_ALLOWED_IPS`
- `FLW_SECRET_KEY`
- `FLW_PUBLIC_KEY`
- `FLW_ENV`
- `FLW_WEBHOOK_HASH`
- `CARD_REDIRECT_URL`
- `PAYMENT_MPESA_TIMEOUT_MINUTES`
- `PAYMENT_BANK_TIMEOUT_DAYS`
- `PAYMENT_CARD_TIMEOUT_MINUTES`

Gateway configuration is fail-closed. Without approved configuration, M-Pesa and card initiation must fail closed. No live payment calls are authorized.

### 4.3 Notifications, observability, and AI

- `EMAIL_BACKEND`
- `EMAIL_HOST`
- `EMAIL_PORT`
- `EMAIL_HOST_USER`
- `EMAIL_HOST_PASSWORD`
- `EMAIL_TIMEOUT`
- `DEFAULT_FROM_EMAIL`
- `SUPPORT_EMAIL`
- `NOTIFICATION_CHANNELS`
- `SENTRY_DSN`
- `SENTRY_ENVIRONMENT`
- `SENTRY_TRACES_SAMPLE_RATE`
- `AI_PROVIDER`
- `AI_API_KEY`
- `AI_API_URL`
- `AI_MODEL`

### 4.4 Frontend

- `VITE_API_URL`

### 4.5 Deployment controls

- `SKIP_MIGRATE`
- `SKIP_COLLECTSTATIC`

## 5. Staging versus production

| Item | Staging | Production |
| --- | --- | --- |
| Purpose | Controlled verification with synthetic data only. | Live operation only after every gate is closed. |
| Data | Separate staging database and volumes; no production customer data. | Production database and volumes; protected by tested backup/restore. |
| Secrets | Separate staging secrets from the secret store. | Separate production secrets from the secret store. No reuse from staging. |
| Payments | Gateway sandbox only after approval; otherwise fail closed. | Live gateway only after explicit separate approval. |
| Domains/TLS | Staging domain with HTTPS. | Production domain with approved TLS. |
| Acceptance | Staging acceptance must be executed and recorded. | Production go-live needs explicit authorization and rehearsal evidence. |
| Current state | Compose config passed with dummy local values; DB-name correction implemented; not deployed in this pass. | NOT PRODUCTION READY. |

## 6. Pre-deployment checks

1. Confirm the approved image tags and compose file.
2. Validate compose config with the approved environment; do not rely on dummy local values for deployment.
3. Confirm all required variable names are supplied through the secret store.
4. Confirm `DJANGO_DEBUG` is disabled, explicit hosts and origins are configured, cookie/HSTS/TLS controls are configured, and the credential encryption key is explicitly set.
5. Confirm no default or development fallback is being used for secrets.
6. Confirm no live payment credentials are present unless live use is explicitly approved.
7. Confirm no accounting postings, mappings, reclassifications, or settlement journal changes are included without approval plus separate user authorization.
8. Confirm broker-derived content cannot alter insurer-owned terms, pricing, exclusions, underwriting, or payment destinations.

## 7. Backup before migration

Backups are mandatory before any migration or image rollout that can affect data.

1. Announce the maintenance window and freeze writes where supported.
2. Take a logical database backup and a storage-volume snapshot.
3. Record timestamp, image tag, migration plan, and operator identity.
4. Verify backup integrity and restore evidence. If restore proof is absent, stop.
5. Confirm the backup is stored separately from the live database and volumes.
6. Never use a database reset as a deployment or rollback step.

## 8. Migration and static files

Run one controlled migration and one controlled static collection from the approved backend artifact. Use the existing one-off job controls (`SKIP_MIGRATE`, `SKIP_COLLECTSTATIC`) to avoid duplicate startup tasks.

```bash
docker compose -f <compose-file> config
docker compose -f <compose-file> pull
docker compose -f <compose-file> up -d db redis
docker compose -f <compose-file> run --rm web python manage.py migrate --noinput
docker compose -f <compose-file> run --rm web python manage.py collectstatic --noinput
```

After migration:

```bash
docker compose -f <compose-file> run --rm web python manage.py makemigrations --check --dry-run
```

Expected result: `No changes detected.` Any other result is a stop condition.

## 9. Service startup

1. Start the backend web service running Gunicorn with `config.wsgi:application`.
2. Start the Celery worker.
3. Start Celery beat.
4. Start the frontend nginx service serving the built SPA and proxying API, media, static, and admin paths.
5. Confirm only one beat scheduler is active.
6. Confirm services use the same approved image tag and environment set.

```bash
docker compose -f <compose-file> up -d web worker beat frontend
docker compose -f <compose-file> ps
```

## 10. Health checks

Check both application health endpoints and infrastructure health:

- `GET /health/` returns HTTP 200.
- `GET /api/v1/health/` returns HTTP 200 with healthy database/cache state.
- PostgreSQL accepts connections from the application role.
- Redis responds for cache, broker, and result backend.
- Celery worker and beat processes are running.
- nginx serves the SPA and proxies API paths.
- Error logs contain no new authentication, authorization, migration, or payment fail-closed regressions.

## 11. Smoke tests

Perform smoke tests with synthetic or approved data only. Do not initiate live payments.

1. Login and authenticated session refresh.
2. Customer quotation request, offer selection, and application submission.
3. Insurer application review/approval where the approved test scenario permits.
4. Bank payment initiate/verify path using approved test records only; no live gateway call.
5. Policy issue and protected certificate download where the approved test scenario permits.
6. Multiline policy, claim, and assessment views.
7. Renewal case queue view and renewal status guard.
8. Broker marketplace page, content detail, reporting, save/follow, and enquiry paths.
9. Notification preferences and deliveries.
10. Role/RBAC spot checks:
   - Another customer's quotation/application/vehicle returns 404.
   - Dealer cannot see unrelated customer quotation.
   - Customer cannot access platform ledger controls; expect 403.
   - Anonymous payments return 401.
   - Finance test account cannot access platform-only ledger controls; expect 403.
11. Direct-to-insurer payment configuration endpoints are reachable only to authorized roles and fail closed without gateway configuration.
12. Confirm no journal posting, account mapping, reclassification, or settlement posting was created by smoke tests.

## 12. Monitoring

Before production, configure and verify alerting for:

- HTTP 5xx rate and request latency.
- Authentication failures and account lockouts.
- Authorization failures and cross-tenant denial spikes.
- Database connection errors and slow queries.
- Redis/Celery broker availability and queue depth.
- Failed Celery tasks and missed beat schedules.
- Payment webhook rejections and fail-closed events.
- Protected document access failures.
- Broker content moderation queue and takedown events.
- Storage capacity and backup job success/failure.
- Error-reporting integration health where configured.

Monitoring is PARTIALLY IMPLEMENTED. It is not accepted until configured, alert-tested, and accepted.

## 13. Rollback

Rollback must be fast, additive, and non-destructive.

1. Capture current logs, health state, running image tags, and migration state before rollback.
2. Stop or drain new web, worker, and beat instances.
3. Redeploy the previous known-good image tags for web, worker, beat, and frontend.
4. Keep the same database; do not reset, drop, recreate, or restore blindly.
5. Migrations are expected to be additive. Prefer forward-compatible rollback by running previous application code against the migrated schema.
6. Reverse a migration only after explicit review confirms a safe reverse path and approval is recorded.
7. If data corruption is suspected, use the verified backup/restore procedure with explicit authorization; this is not a casual rollback step.
8. Re-run health checks and smoke tests after rollback.
9. Record outcome, timing, and evidence.

## 14. Stop conditions

Stop immediately if any of the following occurs:

- Any required approval is missing.
- Backup integrity or restore proof is absent.
- Migration or `makemigrations --check --dry-run` is not clean.
- Health endpoint is degraded or returns non-200.
- New 5xx, authentication, authorization, or cross-tenant regression appears.
- A customer can access another customer's quotation, application, vehicle, or document.
- Platform-only ledger controls are reachable by customer or finance roles outside policy.
- Anonymous payment endpoints return anything other than 401.
- Payment gateway configuration is absent where the tested scenario expects fail-closed behavior, or any live payment call is attempted without approval.
- Broker content alters insurer-owned terms, pricing, exclusions, underwriting, or payment destinations.
- Protected multiline certificate download or renewal status guard fails.
- Celery worker/beat does not start or queue depth grows without recovery.
- Secrets fall back to defaults or development values.
- Any journal posting, account mapping, reclassification, or settlement posting appears without approval plus separate user authorization.
- Monitoring/alerting is not functioning.

## 15. Final decision

Prepared only. Do not deploy without explicit approval. Production readiness remains **READY FOR CONTROLLED STAGING / NOT PRODUCTION READY**.
