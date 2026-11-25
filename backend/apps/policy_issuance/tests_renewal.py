from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework import status

from apps.accounts.models import User
from apps.application_workflows.models import ApplicationWorkflow
from apps.audit.models import AuditLog
from apps.common.category_workflows import DEFAULT_RENEWAL_MODE, RENEWAL_MODES, REQUIRED_DOCUMENTS, STABLE_CODES
from apps.common.tests_utils import (
    add_member,
    auth_client,
    create_multiline_policy,
    make_insurer,
    make_org,
    make_user,
)
from apps.dynamic_quotation.models import DynamicQuotation, EligibilityRuleSet, PricingConfiguration
from apps.insurance.models import InsurerCategoryAuthorisation
from apps.notifications.models import Notification
from apps.organizations.models import Membership
from apps.payments.models import Payment
from apps.product_catalog.models import CategoryProfile

from .models import MultilinePolicy
from .renewal_models import MultilineRenewalCase
from .tasks import send_multiline_renewal_reminders


BASE = "/api/v1/multiline-policies/renewal-cases/"


class RenewalTestCaseMixin:
    def setUp(self):
        self.organization = make_org("Multiline Renewal Insurer")
        self.insurer = make_insurer(self.organization, "Multiline Renewal Insurer")
        self.admin = make_user("mlr-admin@example.com", role=User.Role.ADMIN)
        self.provider = make_user("mlr-provider@example.com", role=User.Role.PROVIDER_ADMIN)
        add_member(self.provider, self.organization, Membership.Role.ADMIN)
        self.staff = make_user("mlr-staff@example.com", role=User.Role.PROVIDER_STAFF)
        add_member(self.staff, self.organization, Membership.Role.STAFF)
        self.readonly = make_user("mlr-readonly@example.com", role=User.Role.PROVIDER_STAFF)
        add_member(self.readonly, self.organization, Membership.Role.ANALYST)
        self.customer = make_user("mlr-customer@example.com")
        self.other_customer = make_user("mlr-other-customer@example.com")
        self.other_org = make_org("Multiline Renewal Other")
        self.other_insurer = make_insurer(self.other_org, "Multiline Renewal Other")
        self.other_provider = make_user("mlr-other-provider@example.com", role=User.Role.PROVIDER_ADMIN)
        add_member(self.other_provider, self.other_org, Membership.Role.OWNER)
        self.admin_client = auth_client(self.admin)
        self.provider_client = auth_client(self.provider)
        self.staff_client = auth_client(self.staff)
        self.readonly_client = auth_client(self.readonly)
        self.customer_client = auth_client(self.customer)
        self.other_customer_client = auth_client(self.other_customer)
        self.other_provider_client = auth_client(self.other_provider)

    def make_policy(self, category_code="motor", customer=None, insurer=None, end_date=None, with_pricing=True):
        customer = customer or self.customer
        insurer = insurer or self.insurer
        profile = CategoryProfile.objects.get(stable_code=category_code)
        InsurerCategoryAuthorisation.objects.update_or_create(
            insurer=insurer,
            category=profile.category,
            defaults={"status": InsurerCategoryAuthorisation.Status.APPROVED},
        )
        policy = create_multiline_policy(
            customer,
            insurer,
            provider=self.provider,
            category_code=category_code,
        )
        if with_pricing:
            EligibilityRuleSet.objects.create(
                insurer=insurer,
                product=policy.product,
                category_profile=profile,
                version=1,
                status="approved",
                definition={
                    "default_result": "eligible",
                    "rules": [
                        {
                            "id": "adult",
                            "field": "full_name",
                            "operator": "required",
                            "result": "eligible",
                            "reason": "Applicant name supplied",
                        }
                    ],
                },
                created_by=self.provider,
            )
            PricingConfiguration.objects.create(
                insurer=insurer,
                product=policy.product,
                category_profile=profile,
                version=1,
                status="approved",
                strategy="fixed_premium",
                definition={"currency": "KES", "amount": "1000.00", "validity_days": 30, "adjustments": []},
                created_by=self.provider,
            )
        if end_date:
            policy.end_date = end_date
            policy.save(update_fields=["end_date"])
        return policy

    def create_case(self, policy, client=None, **extra):
        payload = {"source_policy": str(policy.id)}
        payload.update(extra)
        return (client or self.customer_client).post(BASE, payload, format="json")

    def issue_renewal_policy(self, case):
        workflow = case.renewal_workflow
        application = workflow.application
        start_date = timezone.now().date()
        return MultilinePolicy.objects.create(
            workflow=workflow,
            application=application,
            customer=case.customer,
            insurer=case.insurer,
            product=case.source_policy.product,
            product_version=application.product_version,
            category_profile=case.category_profile,
            category_code=case.category_code,
            start_date=start_date,
            end_date=start_date + timedelta(days=30),
            premium=Decimal("1000.00"),
            currency="KES",
            issued_at=timezone.now(),
            issued_by=self.provider,
        )


class MultilineRenewalCaseAccessTests(RenewalTestCaseMixin, TestCase):
    def test_customer_creates_and_reads_only_own_cases(self):
        own_policy = self.make_policy()
        other_policy = self.make_policy(customer=self.other_customer)
        own = self.create_case(own_policy)
        self.assertEqual(own.status_code, status.HTTP_201_CREATED, own.content)
        other = self.create_case(other_policy, client=self.other_customer_client)
        self.assertEqual(other.status_code, status.HTTP_201_CREATED, other.content)

        own_list = self.customer_client.get(BASE).json()["results"]
        self.assertEqual({item["id"] for item in own_list}, {own.json()["id"]})
        self.assertEqual(self.customer_client.get(f"{BASE}{other.json()['id']}/").status_code, 404)
        self.assertEqual(self.create_case(other_policy).status_code, status.HTTP_403_FORBIDDEN)

        case_id = own.json()["id"]
        self.assertEqual(
            self.customer_client.patch(f"{BASE}{case_id}/", {"notes": "x"}, format="json").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(self.customer_client.post(f"{BASE}{case_id}/claim/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.customer_client.post(f"{BASE}{case_id}/close/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(AuditLog.objects.filter(action="multiline_renewal_case.created", entity_id=case_id).exists())

    def test_cancelled_policy_cannot_be_renewed(self):
        policy = self.make_policy()
        policy.status = MultilinePolicy.Status.CANCELLED
        policy.save(update_fields=["status"])
        response = self.create_case(policy)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, response.content)
        self.assertFalse(MultilineRenewalCase.objects.exists())

    def test_duplicate_active_case_rejected(self):
        policy = self.make_policy()
        first = self.create_case(policy)
        self.assertEqual(first.status_code, status.HTTP_201_CREATED, first.content)
        duplicate = self.create_case(policy, client=self.provider_client)
        self.assertEqual(duplicate.status_code, status.HTTP_400_BAD_REQUEST, duplicate.content)

    def test_provider_queue_is_insurer_scoped(self):
        policy = self.make_policy()
        other_policy = self.make_policy(insurer=self.other_insurer, customer=self.other_customer)
        own = self.create_case(policy, client=self.provider_client)
        self.assertEqual(own.status_code, status.HTTP_201_CREATED, own.content)
        other = self.create_case(other_policy, client=self.other_provider_client)
        self.assertEqual(other.status_code, status.HTTP_201_CREATED, other.content)

        self.assertEqual(self.provider_client.get(BASE).json()["results"][0]["id"], own.json()["id"])
        self.assertEqual(self.other_provider_client.get(BASE).json()["results"][0]["id"], other.json()["id"])
        self.assertEqual(self.provider_client.get(f"{BASE}{other.json()['id']}/").status_code, 404)
        self.assertEqual(self.create_case(policy, client=self.other_provider_client).status_code, 403)

    def test_read_only_role_can_list_but_not_mutate(self):
        policy = self.make_policy()
        created = self.create_case(policy, client=self.provider_client)
        case_id = created.json()["id"]
        self.assertEqual(self.readonly_client.get(BASE).status_code, 200)
        self.assertEqual(
            self.readonly_client.patch(f"{BASE}{case_id}/", {"notes": "x"}, format="json").status_code, 403
        )
        self.assertEqual(self.readonly_client.post(f"{BASE}{case_id}/claim/").status_code, 403)
        self.assertEqual(self.readonly_client.post(f"{BASE}{case_id}/close/").status_code, 403)

    def test_transitions_are_validated_and_audited(self):
        policy = self.make_policy()
        case_id = self.create_case(policy, client=self.staff_client).json()["id"]
        contact = self.staff_client.post(f"{BASE}{case_id}/contact/")
        self.assertEqual(contact.status_code, 200, contact.content)
        self.assertEqual(contact.json()["status"], MultilineRenewalCase.Status.CONTACTED)
        self.assertTrue(AuditLog.objects.filter(action="multiline_renewal_case.contacted", entity_id=case_id).exists())

        repeated = self.staff_client.post(f"{BASE}{case_id}/contact/")
        self.assertEqual(repeated.status_code, 400, repeated.content)
        quote = self.staff_client.post(f"{BASE}{case_id}/quote-sent/")
        self.assertEqual(quote.status_code, 200, quote.content)
        self.assertTrue(quote.json()["quote_sent_at"])
        closed = self.staff_client.post(f"{BASE}{case_id}/close/")
        self.assertEqual(closed.status_code, 200, closed.content)
        self.assertEqual(closed.json()["status"], MultilineRenewalCase.Status.CLOSED)
        self.assertEqual(self.staff_client.post(f"{BASE}{case_id}/quote-sent/").status_code, 400)
        self.assertTrue(AuditLog.objects.filter(action="multiline_renewal_case.closed", entity_id=case_id).exists())

    def test_patch_allows_only_case_fields(self):
        policy = self.make_policy()
        case_id = self.create_case(policy, client=self.staff_client).json()["id"]
        updated = self.staff_client.patch(
            f"{BASE}{case_id}/",
            {"notes": "Follow up", "requested_start_date": "2027-01-01", "requested_end_date": "2027-12-31"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200, updated.content)
        self.assertEqual(updated.json()["notes"], "Follow up")
        blocked = self.staff_client.patch(f"{BASE}{case_id}/", {"status": "completed"}, format="json")
        self.assertEqual(blocked.status_code, 400, blocked.content)

    def test_claim_and_admin_assign(self):
        policy = self.make_policy()
        case_id = self.create_case(policy, client=self.provider_client).json()["id"]
        claim = self.staff_client.post(f"{BASE}{case_id}/claim/")
        self.assertEqual(claim.status_code, 200, claim.content)
        self.assertEqual(claim.json()["assigned_to"], str(self.staff.id))
        self.assertTrue(AuditLog.objects.filter(action="multiline_renewal_case.claimed", entity_id=case_id).exists())

        denied = self.staff_client.post(
            f"{BASE}{case_id}/assign/", {"assigned_to": str(self.staff.id)}, format="json"
        )
        self.assertEqual(denied.status_code, 403, denied.content)
        invalid = self.provider_client.post(
            f"{BASE}{case_id}/assign/", {"assigned_to": str(self.customer.id)}, format="json"
        )
        self.assertEqual(invalid.status_code, 400, invalid.content)
        assign = self.provider_client.post(
            f"{BASE}{case_id}/assign/", {"assigned_to": str(self.provider.id)}, format="json"
        )
        self.assertEqual(assign.status_code, 200, assign.content)
        self.assertEqual(assign.json()["assigned_to"], str(self.provider.id))
        self.assertTrue(AuditLog.objects.filter(action="multiline_renewal_case.assigned", entity_id=case_id).exists())


class MultilineRenewalCaseCategoryTests(RenewalTestCaseMixin, TestCase):
    def test_all_stable_codes_derive_server_fields_and_workflow_metadata(self):
        for code in STABLE_CODES:
            with self.subTest(category_code=code):
                policy = self.make_policy(category_code=code)
                response = self.create_case(policy, client=self.admin_client)
                self.assertEqual(response.status_code, 201, response.content)
                case = response.json()
                self.assertEqual(case["category_code"], code)
                self.assertEqual(case["category_profile"], str(policy.category_profile_id))
                self.assertEqual(case["customer"], str(self.customer.id))
                self.assertEqual(case["insurer"], str(self.insurer.id))
                self.assertEqual(case["renewal_mode"], DEFAULT_RENEWAL_MODE[code])
                metadata = case["source_snapshot"]["renewal_workflow"]
                self.assertEqual(metadata["category_code"], code)
                self.assertEqual(metadata["allowed_renewal_modes"], list(RENEWAL_MODES[code]))
                self.assertEqual(metadata["required_documents"], list(REQUIRED_DOCUMENTS[code]))

    def test_client_cannot_supply_derived_fields(self):
        policy = self.make_policy()
        response = self.create_case(
            policy,
            client=self.admin_client,
            customer=str(self.other_customer.id),
            insurer=str(self.other_insurer.id),
            category_code="motor",
            status=MultilineRenewalCase.Status.COMPLETED,
            assigned_to=str(self.provider.id),
            renewal_workflow="00000000-0000-0000-0000-000000000000",
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(MultilineRenewalCase.objects.exists())

    def test_invalid_renewal_mode_rejected_for_every_category(self):
        for code in STABLE_CODES:
            with self.subTest(category_code=code):
                policy = self.make_policy(category_code=code)
                response = self.create_case(policy, client=self.admin_client, renewal_mode="not_a_mode")
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn("renewal_mode", str(response.json()))

    def test_supported_optional_renewal_modes_accepted(self):
        policy = self.make_policy(category_code="business_commercial")
        response = self.create_case(policy, client=self.admin_client, renewal_mode="exposure_update")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["renewal_mode"], "exposure_update")

    def test_pii_removed_from_context_snapshot(self):
        policy = self.make_policy(category_code="health_medical")
        response = self.create_case(
            policy,
            client=self.admin_client,
            context_snapshot={
                "visit_reason": "annual review",
                "full_name": "Jane Doe",
                "id_number": "12345678",
                "email": "jane@example.com",
                "phone": "0712345678",
                "medical_history": {"diagnosis": "condition", "notes": "private"},
                "sensitive_answers": {"diagnosis": "condition"},
                "items": [{"note": "safe", "date_of_birth": "1990-01-01"}],
            },
        )
        self.assertEqual(response.status_code, 201, response.content)
        snapshot = response.json()["context_snapshot"]
        self.assertEqual(snapshot["visit_reason"], "annual review")
        self.assertEqual(snapshot["items"], [{"note": "safe"}])
        serialized = str(snapshot).lower()
        for marker in ("jane", "12345678", "diagnosis", "1990-01-01", "0712345678"):
            self.assertNotIn(marker, serialized)


class MultilineRenewalStartTests(RenewalTestCaseMixin, TestCase):
    def test_start_renewal_creates_fresh_quotation_application_and_workflow(self):
        policy = self.make_policy()
        case_id = self.create_case(policy, client=self.provider_client).json()["id"]
        quotation_count = DynamicQuotation.objects.count()
        workflow_count = ApplicationWorkflow.objects.count()

        response = self.provider_client.post(f"{BASE}{case_id}/start-renewal/")
        self.assertEqual(response.status_code, 200, response.content)
        case = response.json()
        self.assertEqual(case["status"], MultilineRenewalCase.Status.IN_PROGRESS)
        self.assertNotEqual(case["renewal_workflow"], str(policy.workflow_id))
        workflow = ApplicationWorkflow.objects.get(id=case["renewal_workflow"])
        self.assertNotEqual(workflow.application_id, policy.application_id)
        self.assertEqual(workflow.category_code, policy.category_code)
        self.assertEqual(DynamicQuotation.objects.count(), quotation_count + 1)
        self.assertEqual(ApplicationWorkflow.objects.count(), workflow_count + 1)
        self.assertTrue(case["context_snapshot"]["renewal_started"])
        self.assertTrue(AuditLog.objects.filter(action="multiline_renewal_case.started", entity_id=case_id).exists())

        repeated = self.provider_client.post(f"{BASE}{case_id}/start-renewal/")
        self.assertEqual(repeated.status_code, 400, repeated.content)

    def test_start_renewal_fails_closed_without_pricing_configuration(self):
        policy = self.make_policy(with_pricing=False)
        case_id = self.create_case(policy, client=self.provider_client).json()["id"]
        quotation_count = DynamicQuotation.objects.count()

        response = self.provider_client.post(f"{BASE}{case_id}/start-renewal/")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("configuration", str(response.json()))
        case = MultilineRenewalCase.objects.get(id=case_id)
        self.assertIsNone(case.renewal_workflow_id)
        self.assertEqual(case.status, MultilineRenewalCase.Status.NEW)
        self.assertEqual(DynamicQuotation.objects.count(), quotation_count)


class MultilineRenewalCompletionTests(RenewalTestCaseMixin, TestCase):
    def test_complete_requires_issued_policy_for_new_renewal_workflow(self):
        policy = self.make_policy()
        case_id = self.create_case(policy, client=self.provider_client).json()["id"]
        self.assertEqual(self.provider_client.post(f"{BASE}{case_id}/complete/").status_code, 400)
        self.assertEqual(
            self.provider_client.post(
                f"{BASE}{case_id}/complete/", {"renewed_policy": str(policy.id)}, format="json"
            ).status_code,
            400,
        )
        self.assertEqual(self.provider_client.post(f"{BASE}{case_id}/start-renewal/").status_code, 200)
        case = MultilineRenewalCase.objects.get(id=case_id)

        unrelated = self.make_policy()
        self.assertEqual(
            self.provider_client.post(
                f"{BASE}{case_id}/complete/", {"renewed_policy": str(unrelated.id)}, format="json"
            ).status_code,
            400,
        )
        payment_count = Payment.objects.count()
        renewed_policy = self.issue_renewal_policy(case)
        completed = self.provider_client.post(
            f"{BASE}{case_id}/complete/", {"renewed_policy": str(renewed_policy.id)}, format="json"
        )
        self.assertEqual(completed.status_code, 200, completed.content)
        case.refresh_from_db()
        self.assertEqual(case.status, MultilineRenewalCase.Status.COMPLETED)
        self.assertEqual(case.renewed_policy_id, renewed_policy.id)
        self.assertTrue(case.completed_at)
        self.assertEqual(Payment.objects.count(), payment_count)
        self.assertTrue(AuditLog.objects.filter(action="multiline_renewal_case.completed", entity_id=case_id).exists())

        new_case = self.create_case(policy, client=self.provider_client)
        self.assertEqual(new_case.status_code, 201, new_case.content)

    def test_complete_from_new_status_blocked(self):
        policy = self.make_policy()
        case_id = self.create_case(policy, client=self.provider_client).json()["id"]
        other_policy = self.make_policy()
        response = self.provider_client.post(
            f"{BASE}{case_id}/complete/", {"renewed_policy": str(other_policy.id)}, format="json"
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(MultilineRenewalCase.objects.get(id=case_id).completed_at)


class MultilineRenewalSensitiveConsentTests(RenewalTestCaseMixin, TestCase):
    def make_platform_policy(self, category_code):
        from apps.common.tests_utils_categories import (
            consent_for_definition,
            minimal_answers_for_definition,
            platform_questionnaire,
        )

        policy = self.make_policy(category_code=category_code)
        schema = platform_questionnaire(category_code)
        answers, sensitive = minimal_answers_for_definition(schema.definition)
        quotation = policy.application.quotation
        quotation.questionnaire_schema = schema
        quotation.answers = answers
        quotation.save(update_fields=["questionnaire_schema", "answers"])
        return policy, answers, sensitive, consent_for_definition(schema.definition)

    def test_health_renewal_fails_closed_without_customer_sensitive_answers_and_consent(self):
        policy, answers, sensitive, consent = self.make_platform_policy("health_medical")
        case_id = self.create_case(policy, client=self.provider_client).json()["id"]

        denied = self.provider_client.post(f"{BASE}{case_id}/start-renewal/")
        self.assertEqual(denied.status_code, 400, denied.content)
        case = MultilineRenewalCase.objects.get(id=case_id)
        self.assertIsNone(case.renewal_workflow_id)
        self.assertEqual(case.status, MultilineRenewalCase.Status.NEW)

        forged = self.provider_client.post(
            f"{BASE}{case_id}/start-renewal/",
            {"answers": answers, "sensitive_answers": sensitive, "consent": consent},
            format="json",
        )
        self.assertEqual(forged.status_code, 403, forged.content)
        self.assertIsNone(MultilineRenewalCase.objects.get(id=case_id).renewal_workflow_id)

        missing_consent = self.customer_client.post(
            f"{BASE}{case_id}/start-renewal/",
            {"answers": answers, "sensitive_answers": sensitive},
            format="json",
        )
        self.assertEqual(missing_consent.status_code, 400, missing_consent.content)

        started = self.customer_client.post(
            f"{BASE}{case_id}/start-renewal/",
            {"answers": answers, "sensitive_answers": sensitive, "consent": consent},
            format="json",
        )
        self.assertEqual(started.status_code, 200, started.content)
        case = MultilineRenewalCase.objects.get(id=case_id)
        self.assertEqual(case.status, MultilineRenewalCase.Status.IN_PROGRESS)
        quotation = case.renewal_workflow.application.quotation
        self.assertGreater(quotation.sensitive_answers.count(), 0)
        self.assertTrue(quotation.consents.get().is_active)
        self.assertNotEqual(quotation.pk, policy.application.quotation_id)

    def test_travel_renewal_requires_customer_consent_for_optional_sensitive_data(self):
        policy, answers, _sensitive, consent = self.make_platform_policy("travel")
        case_id = self.create_case(policy, client=self.provider_client).json()["id"]

        denied = self.provider_client.post(f"{BASE}{case_id}/start-renewal/")
        self.assertEqual(denied.status_code, 400, denied.content)

        started = self.customer_client.post(
            f"{BASE}{case_id}/start-renewal/", {"answers": answers, "consent": consent}, format="json"
        )
        self.assertEqual(started.status_code, 200, started.content)
        case = MultilineRenewalCase.objects.get(id=case_id)
        self.assertTrue(case.renewal_workflow.application.quotation.consents.get().is_active)

    def test_customer_can_start_own_non_sensitive_renewal_but_not_other_customers(self):
        policy = self.make_policy(category_code="motor")
        case_id = self.create_case(policy, client=self.provider_client).json()["id"]
        started = self.customer_client.post(f"{BASE}{case_id}/start-renewal/")
        self.assertEqual(started.status_code, 200, started.content)

        other_policy = self.make_policy(category_code="motor", customer=self.other_customer)
        other_case_id = self.create_case(other_policy, client=self.other_customer_client).json()["id"]
        denied = self.customer_client.post(f"{BASE}{other_case_id}/start-renewal/")
        self.assertEqual(denied.status_code, 404, denied.content)


class MultilineRenewalReminderTests(RenewalTestCaseMixin, TestCase):
    def test_reminder_creates_case_and_notifies_once(self):
        near_expiry = self.make_policy(end_date=timezone.now().date() + timedelta(days=7))
        self.make_policy(end_date=timezone.now().date() + timedelta(days=120))

        self.assertEqual(send_multiline_renewal_reminders(), 1)
        case = MultilineRenewalCase.objects.get(source_policy=near_expiry)
        self.assertEqual(case.renewal_mode, DEFAULT_RENEWAL_MODE[near_expiry.category_code])
        self.assertTrue(case.reminder_sent_at)
        self.assertEqual(case.context_snapshot["source"], "renewal_reminder")
        notification = Notification.objects.get(user=self.customer)
        self.assertIn(near_expiry.policy_number, notification.message)
        self.assertIn("expires", notification.message.lower())
        self.assertNotIn("vehicle", notification.message.lower())
        self.assertNotIn("registration", notification.message.lower())

        self.assertEqual(send_multiline_renewal_reminders(), 0)
        self.assertEqual(MultilineRenewalCase.objects.count(), 1)
        self.assertEqual(Notification.objects.count(), 1)

    def test_reminder_reuses_existing_case(self):
        policy = self.make_policy(end_date=timezone.now().date() + timedelta(days=3))
        created = self.create_case(policy, client=self.provider_client)
        self.assertEqual(created.status_code, 201, created.content)

        self.assertEqual(send_multiline_renewal_reminders(), 1)
        self.assertEqual(MultilineRenewalCase.objects.count(), 1)
        case = MultilineRenewalCase.objects.get(id=created.json()["id"])
        self.assertTrue(case.reminder_sent_at)
        self.assertEqual(send_multiline_renewal_reminders(), 0)
        self.assertEqual(Notification.objects.count(), 1)
