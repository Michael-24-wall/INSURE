# INSURECONNECT Product Publishing

## Principles

- Insurers create products in their own organisation workspace.
- Every product belongs to one insurance category through `Product.line`.
- Creation always starts as `draft` and inactive, including for platform administrators.
- Approval and publication are separate platform-admin actions.
- Material changes to a published product remove it from public view until reapproved.
- Honest states are used for categories without a transactional engine.

## Product lifecycle

`draft` → `submitted` → `under_review` → `approved` → `published`

Additional states:

- `information_required`: the reviewer needs changes.
- `rejected`: the submission was declined with a reason.
- `suspended`: the product was removed from public view.
- `expired`: the product has passed its validity.
- `withdrawn`: the provider withdrew the product.

## Submission requirements

A product must have:

- Name and code.
- Insurance line.
- Motor cover type when the line is Motor.
- Description.
- An approved insurer application.
- An approved, unexpired class authorisation for its line.

Non-motor products are forced to `pricing_mode=request_quote`. They may be published for discovery but cannot be converted into motor quotations.

## Provider actions

| Endpoint | Purpose |
| --- | --- |
| `POST /api/v1/products/` | Create a draft product |
| `PATCH /api/v1/products/{id}/` | Update an editable product |
| `POST /api/v1/products/{id}/submit/` | Submit for review |
| `POST /api/v1/products/{id}/withdraw/` | Withdraw from marketplace |
| `GET /api/v1/products/{id}/versions/` | View version history |
| `GET/POST /api/v1/products/{id}/coverage-options/` | Manage coverage options |
| `DELETE /api/v1/products/{id}/coverage-options/{option_id}/` | Remove a coverage option |

Creating or editing a product increments its version and records a snapshot.

## Admin actions

| Endpoint | Purpose |
| --- | --- |
| `GET /api/v1/products/?status=submitted` | Review queue |
| `POST /api/v1/products/{id}/start_review/` | Move submitted product into review |
| `POST /api/v1/products/{id}/request_information/` | Request changes with a reason |
| `POST /api/v1/products/{id}/approve/` | Approve a reviewed product |
| `POST /api/v1/products/{id}/publish/` | Publish an approved product |
| `POST /api/v1/products/{id}/reject/` | Reject with a reason |
| `POST /api/v1/products/{id}/suspend/` | Suspend with a reason |
| `POST /api/v1/products/{id}/expire/` | Expire a product |

## Reapproval on edit

When a published product is edited, the API increments its version, moves it to `under_review`, sets `is_active=False`, clears the previous rejection reason and records a version snapshot. The product returns to public view only after approval and publication again.

## Deals

Deals are linked to a provider-owned product. Providers create drafts, submit, and withdraw. Administrators approve, publish, reject or suspend.

Submission requires:

- The product is published and marketplace-visible.
- The deal end is in the future.
- Start is before end.
- Percentage discounts do not exceed 100.

Public deals require published status and a current start/end window.

Endpoints:

- `POST /api/v1/product-deals/`
- `POST /api/v1/product-deals/{id}/submit/`
- `POST /api/v1/product-deals/{id}/withdraw/`
- `POST /api/v1/product-deals/{id}/approve/`
- `POST /api/v1/product-deals/{id}/publish/`
- `POST /api/v1/product-deals/{id}/reject/`
- `POST /api/v1/product-deals/{id}/suspend/`

## Public visibility

Public products require published status, active product, active insurer, verified organisation and valid class authorisation. Public category, product and deal pages use the `/api/v1/public/` endpoints.

## Screens

- Provider: `/provider/products`, `/provider/deals`
- Admin: `/admin/products`, `/admin/verification`

## Branding

Primary blue `#174A8B`, navy `#102F59`, secondary blue `#2868B2`, light blue `#EAF2FC`, orange `#F47B20`, page background `#F5F8FC`.
