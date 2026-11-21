# INSURECONNECT Verification Workflow

## Scope

Platform verification confirms that an insurer organisation supplied company and regulatory evidence. It does not represent government registration, regulatory approval, or an endorsement by the Insurance Regulatory Authority.

## Evidence model

`InsurerApplication` stores company details, regulator and licence details, representative details, status and review history. `InsurerDocument` stores private evidence with document type, file, status, expiry and reviewer details. `InsurerCategoryAuthorisation` records one authorisation per insurance class.

Required document types:

- `certificate_of_incorporation`
- `regulatory_licence`
- `representative_id`

## Status transition rules

| From | Action | To | Additional requirement |
| --- | --- | --- | --- |
| draft / information_required | submit | submitted / resubmitted | Required details and documents complete |
| submitted / resubmitted | start_review | under_review | Platform administrator |
| submitted / resubmitted / under_review | request_information | information_required | Written reason |
| submitted / resubmitted / under_review | approve | approved | Valid licence, required documents verified |
| any non-terminal | reject | rejected | Written reason |
| approved | suspend | suspended | Written reason |
| suspended / expired | reinstate | approved | Unexpired licence |
| approved / suspended | expire | expired | Licence expiry or compliance decision |

Suspended, rejected and expired insurers cannot publish products. Existing financial and policy records are not deleted.

## Approval checks

`_validate_approval` requires:

- Registration number and regulator reference or licence number.
- Licence expiry date in the future.
- Representative name and email.
- At least one interested insurance class.
- Verified certificate of incorporation, regulatory licence and representative ID.

On approval the workflow verifies the organisation, creates or activates the insurer profile, and creates approved class authorisations.

## Documents

Uploads are limited to the provider organisation. Downloads require authentication and use a private file response. Review actions are `verify` and `reject`; rejection requires a reason. Rejected documents remain auditable.

## Suspension and expiry

Suspension deactivates the insurer profile and suspends class authorisations. `refresh_compliance` finds approved applications whose licence expiry has passed and expires them. Reinstatement is blocked until the licence expiry is renewed.

## Audit and notifications

The workflow writes organisation status history and logs lifecycle actions. Provider organisation members receive notifications for review, information requests, approval, rejection, suspension, reinstatement and expiry.

## Admin and provider screens

- Admin: `/admin/verification`
- Provider: `/provider/onboarding`

## Related endpoints

Provider:

- `/api/v1/insurer-applications/mine/`
- `/api/v1/insurer-applications/{id}/submit/`
- `/api/v1/insurer-applications/{id}/documents/`
- `/api/v1/insurer-applications/{id}/documents/{doc_id}/download/`
- `/api/v1/insurer-applications/{id}/authorisations/`

Admin:

- `/api/v1/insurer-applications/`
- `/api/v1/insurer-applications/{id}/documents/{doc_id}/review/`
- `/api/v1/insurer-applications/{id}/verification/`

## Operational command

```bash
python backend/manage.py refresh_compliance
```

The Celery task `refresh_insurer_compliance` provides the same scheduled behaviour.
