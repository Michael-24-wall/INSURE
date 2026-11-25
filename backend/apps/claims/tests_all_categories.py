import shutil
import tempfile
from datetime import timedelta
from urllib.parse import urlparse

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.common.category_workflows import CATEGORY_DOCUMENT_FIELDS, CATEGORY_WORKFLOWS, STABLE_CODES
from apps.common.tests_utils import add_member, make_user
from apps.common.tests_utils_categories import (
    category_auth_client,
    claim_type_for,
    create_category_policy,
    create_claim_for_policy,
    make_category_stack,
    upload_claim_document,
)
from apps.organizations.models import Membership


class AllCategoryClaimsAcceptanceTests(APITestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp(prefix="claims-all-categories-")
        self.override = override_settings(MEDIA_ROOT=self.media_root)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)

    def test_claim_lifecycle_and_document_authorization_for_every_category(self):
        for index, code in enumerate(STABLE_CODES, start=1):
            with self.subTest(category=code):
                stack = make_category_stack(label="Claim", category_code=code, index=index)
                policy = create_category_policy(stack, code)
                officer = make_user(f"claim.officer.{code}.{index}@example.com", role="claims_officer")
                add_member(officer, stack["org"], Membership.Role.CLAIMS)
                officer_client = category_auth_client(officer)
                other_customer = make_user(f"claim.other.customer.{code}.{index}@example.com", role="customer")
                other_customer_client = category_auth_client(other_customer)
                other_stack = make_category_stack(label="ClaimOtherIns", category_code=code, index=100 + index)

                allowed_types = set(CATEGORY_WORKFLOWS[code].claim_types)
                other_code = STABLE_CODES[index % len(STABLE_CODES)]
                invalid_type = next(
                    value for value in CATEGORY_WORKFLOWS[other_code].claim_types if value not in allowed_types
                )
                invalid_claim = stack["customer_client"].post(
                    "/api/v1/claims/",
                    {
                        "multiline_policy": str(policy.id),
                        "claim_type": invalid_type,
                        "incident_date": (timezone.now().date() - timedelta(days=1)).isoformat(),
                        "location": "Nairobi",
                        "description": f"Invalid {invalid_type} claim for {code}.",
                        "amount_claimed": "1000.00",
                    },
                    format="json",
                )
                self.assertEqual(invalid_claim.status_code, status.HTTP_400_BAD_REQUEST, invalid_claim.data)

                created = create_claim_for_policy(stack["customer_client"], policy, code)
                self.assertEqual(created.status_code, status.HTTP_201_CREATED, created.data)
                claim_id = created.data["id"]
                self.assertEqual(created.data["claim_type"], claim_type_for(code))
                self.assertEqual(created.data["subject_kind"], "multiline")
                self.assertEqual(created.data["multiline_policy"], str(policy.id))

                uploaded = upload_claim_document(stack["customer_client"], claim_id, filename=f"{code}-evidence.pdf")
                self.assertEqual(uploaded.status_code, status.HTTP_201_CREATED, uploaded.content)
                doc_body = uploaded.json()
                download_path = urlparse(doc_body["download_url"]).path

                own_download = stack["customer_client"].get(download_path)
                self.assertEqual(own_download.status_code, status.HTTP_200_OK)
                self.assertEqual(own_download["Cache-Control"], "private, no-store")

                other_customer_download = other_customer_client.get(download_path)
                self.assertEqual(other_customer_download.status_code, status.HTTP_404_NOT_FOUND)

                other_insurer_download = other_stack["provider_client"].get(download_path)
                self.assertEqual(other_insurer_download.status_code, status.HTTP_404_NOT_FOUND)

                assigned = stack["provider_client"].post(
                    f"/api/v1/claims/{claim_id}/assign-officer/",
                    {"officer": str(officer.id)},
                    format="json",
                )
                self.assertEqual(assigned.status_code, status.HTTP_200_OK, assigned.content)
                reviewed = officer_client.post(f"/api/v1/claims/{claim_id}/review/")
                self.assertEqual(reviewed.status_code, status.HTTP_200_OK, reviewed.content)
                inspector = make_user(f"claim.inspector.{code}.{index}@example.com", role="inspector")
                scheduled = stack["provider_client"].post(
                    f"/api/v1/claims/{claim_id}/schedule-multiline-assessment/",
                    {
                        "inspector": str(inspector.id),
                        "scheduled_at": timezone.now().isoformat(),
                        "location": "Nairobi",
                    },
                    format="json",
                )
                self.assertEqual(scheduled.status_code, status.HTTP_201_CREATED, scheduled.content)
                assessed = officer_client.post(f"/api/v1/claims/{claim_id}/assess/")
                self.assertEqual(assessed.status_code, status.HTTP_200_OK, assessed.content)
                approved = officer_client.post(
                    f"/api/v1/claims/{claim_id}/approve/",
                    {"approved_amount": "900.00", "notes": "Approved"},
                    format="json",
                )
                self.assertEqual(approved.status_code, status.HTTP_200_OK, approved.content)
                settled = officer_client.post(
                    f"/api/v1/claims/{claim_id}/settle/",
                    {"settled_amount": "900.00", "settlement_reference": f"SET-{code}-{index}"},
                    format="json",
                )
                self.assertEqual(settled.status_code, status.HTTP_200_OK, settled.content)
                self.assertEqual(settled.json()["status"], "settled")

                tracking = stack["customer_client"].get(f"/api/v1/claims/{claim_id}/")
                self.assertEqual(tracking.status_code, status.HTTP_200_OK, tracking.content)
                self.assertEqual(tracking.json()["status"], "settled")
                self.assertEqual(tracking.json()["customer"], str(stack["customer"].id))

                denied_track = other_customer_client.get(f"/api/v1/claims/{claim_id}/")
                self.assertEqual(denied_track.status_code, status.HTTP_404_NOT_FOUND)
                denied_insurer = other_stack["provider_client"].get(f"/api/v1/claims/{claim_id}/")
                self.assertEqual(denied_insurer.status_code, status.HTTP_404_NOT_FOUND)

                # Category-specific required document metadata is available via public product catalog detail.
                product = policy.product
                detail = self.client.get(f"/api/v1/catalog/public/products/{product.id}/")
                self.assertEqual(detail.status_code, status.HTTP_200_OK, detail.data)
                names = {d["name"] for d in detail.data.get("required_documents", [])}
                self.assertTrue(set(CATEGORY_DOCUMENT_FIELDS[code]).issubset(names))
