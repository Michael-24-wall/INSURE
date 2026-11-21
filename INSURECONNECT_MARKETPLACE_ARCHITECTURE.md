# INSURECONNECT Marketplace Architecture

## Overview

INSURECONNECT extends the existing motor insurance platform into a multi-line marketplace. Motor remains the only fully transactional line. Other classes are discoverable as `expanding`, `coming_soon` or request-a-quote offerings until underwriting, application, payment and policy engines are built and tested for them.

## Categories

Seeded insurance categories:

| Slug | Name | Transactional |
| --- | --- | --- |
| motor | Motor | Yes |
| health | Health & Medical | No |
| life | Life | No |
| business | Business & Commercial | No |
| property | Property & Home | No |
| travel | Travel | No |
| marine | Marine & Cargo | No |
| agriculture | Agriculture | No |
| personal-accident | Personal Accident | No |
| liability | Liability | No |

`InsuranceCategory` includes active and display metadata. Customer interest is captured through `CategoryInterest`.

## Domain model

- `InsuranceCategory`: marketplace insurance class.
- `InsurerCategoryAuthorisation`: class-specific regulatory authorisation with status, reference and expiry.
- `InsurerApplication`, `InsurerDocument`, `InsurerStatusHistory`: onboarding and verification.
- `Product`: nullable `line` FK; legacy motor products are backfilled to Motor.
- `ProductVersion`: product snapshots for lifecycle history.
- `ProductDeal`: approved, scheduled offers linked to approved products.
- `CategoryInterest`: customer demand capture for unlaunched classes.
- `Organization`, `Membership`: tenancy and insurer roles.

## Product and deal eligibility

Public products require all of the following:

- Product status `published`.
- Product `is_active=True`.
- Insurer `is_active=True`.
- Organisation `is_verified=True`.
- Approved, unexpired class authorisation for the product line.

Public deals additionally require:

- Deal status `published`.
- Deal within `starts_at` and `ends_at`.
- Approved product and the same eligibility checks as public products.

## API layout

Authenticated provider/admin:

- `/api/v1/insurer-applications/`
- `/api/v1/insurer-category-authorisations/`
- `/api/v1/products/`
- `/api/v1/product-deals/`
- `/api/v1/category-interests/`
- `/api/v1/quotations/`, `/api/v1/applications/`, existing motor endpoints

Public, unauthenticated, read-only:

| Endpoint | Content |
| --- | --- |
| `/api/v1/public/categories/` | Categories with live provider and product counts |
| `/api/v1/public/categories/{slug}/` | Category detail and eligible products |
| `/api/v1/public/insurers/` | Verified insurer directory with live product counts |
| `/api/v1/public/insurers/{slug}/` | Insurer profile, products and deals |
| `/api/v1/public/products/` | Searchable, filterable eligible products |
| `/api/v1/public/products/{id}/` | Product detail |
| `/api/v1/public/deals/` | Eligible live deals |
| `/api/v1/public/marketplace/summary/` | Homepage counts, featured products and deals |

Public products and deals are returned without pagination so the marketplace pages can render complete discovery sets. They are not writable.

## Frontend routes

Public:

- `/marketplace`
- `/marketplace/:slug`
- `/marketplace/product/:id`
- `/marketplace/insurers`
- `/marketplace/insurer/:slug`
- `/` (search, live summary and category discovery)

Provider:

- `/provider/onboarding`
- `/provider/products`
- `/provider/deals`
- `/provider/settings`

Admin:

- `/admin/verification`
- `/admin/products`
- existing admin areas

## Multi-tenancy and permissions

Organisation roles are Owner, Insurer Administrator, Staff, Product Manager, Underwriter, Sales Manager, Finance Officer, Analyst, Agent, Inspector and Claims Officer. `organizations/permissions.py` maps roles to permissions such as `onboarding`, `products`, `deals`, `verification`, `quotations`, `policies`, `claims`, `finance` and `analytics`.

Provider product and deal queries are filtered by insurer membership. `_assert_manage` checks both membership and the relevant insurer permission. Platform administrators are the only users who can review, approve or publish insurer applications, products and deals.

## Motor integration

`generate_quotes` only offers products that are published and linked to the Motor category. Vehicle-based quotation, application, payment, policy and claims flows continue to use the existing models. Non-motor products are not passed into the motor engine.

## Data migration

Migration `insurance.0007` adds the marketplace schema and backfills existing products to Motor. Existing products, quotations, applications, policies, payments and claims are preserved.

## Honest limitations

- Non-motor underwriting and fulfilment are not implemented.
- `Application.vehicle` and `QuotationRequest.vehicle` remain mandatory, so non-motor products cannot enter the transactional pipeline.
- Public discovery does not claim regulator integration.
- External payment, SMS and private object storage integrations remain subject to credentials, security review and testing.
