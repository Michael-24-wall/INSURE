# INSURECONNECT Insurer Onboarding

## Purpose

Insurer onboarding collects the company, regulatory and representative evidence required before an organisation can be verified and publish products. An approved organisation receives an insurer profile and class-specific authorisations. Platform verification is not government approval.

## Roles

Onboarding is managed by an organisation Owner or Insurer Administrator. Other insurer roles cannot create, edit, submit or upload application evidence.

## Workflow

1. A provider registration creates a pending insurer organisation and a draft verification application.
2. The provider completes company, regulator, licence, representative and insurance-class details.
3. The provider uploads the required evidence:
   - Certificate of incorporation
   - Regulatory / IRA licence
   - Authorised representative ID
4. The provider saves the draft and submits it when `can_submit` is true.
5. Platform administrators review documents and application details.
6. Administrators may request more information, reject, approve, suspend, reinstate or expire the application.
7. Approval verifies the organisation, creates or activates the insurer profile, and issues approved authorisations for selected insurance classes.

## Application statuses

`draft`, `submitted`, `under_review`, `information_required`, `resubmitted`, `approved`, `rejected`, `suspended`, `expired`.

## Approval requirements

- Company registration number.
- Regulatory licence reference or licence number.
- Unexpired licence expiry date.
- Authorised representative name and email.
- At least one insurance class.
- Verified certificate of incorporation, regulatory licence and representative ID.

Expired licences cannot be approved. Approval of products additionally requires a valid class authorisation.

## Provider API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/v1/insurer-applications/mine/` | Get or create the organisation's draft application |
| PATCH | `/api/v1/insurer-applications/{id}/` | Update editable application details |
| POST | `/api/v1/insurer-applications/{id}/documents/` | Upload evidence |
| GET | `/api/v1/insurer-applications/{id}/documents/{doc_id}/download/` | Private authenticated download |
| POST | `/api/v1/insurer-applications/{id}/submit/` | Submit or resubmit |
| GET | `/api/v1/insurer-applications/{id}/authorisations/` | View class authorisations |

## Admin API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/v1/insurer-applications/` | Review queue with status/search filters |
| POST | `/api/v1/insurer-applications/{id}/documents/{doc_id}/review/` | Verify or reject a document |
| POST | `/api/v1/insurer-applications/{id}/verification/` | Run a verification action |

Verification actions: `start_review`, `request_information`, `approve`, `reject`, `suspend`, `reinstate`, `expire`.

## Frontend

- Provider: `/provider/onboarding`
- Admin: `/admin/verification`

## Security and privacy

Document downloads require authentication and organisation scoping. Application and document access is restricted to the owning organisation and platform administrators. Audit events are recorded for creation, updates, uploads, reviews, submissions and verification actions.

## Limitations

- Kenya is the initial market. Regulator and jurisdiction fields already support other jurisdictions, but no government or regulator API integration is claimed.
- Email notifications are sent through the configured notification service; SMTP credentials must remain outside source control.
