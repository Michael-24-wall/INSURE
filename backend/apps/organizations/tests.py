import shutil
import tempfile
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.common.models import user_org_ids
from apps.common.tests_utils import add_member, auth_client, make_org, make_user
from apps.insurance.models import Insurer
from apps.notifications.models import Notification
from apps.organizations.models import Membership, Organization, OrganizationInvitation
from apps.organizations.permissions import has_org_permission


class ProviderRegistrationTests(TestCase):
    def test_provider_registration_creates_pending_org(self):
        resp = self.client.post(
            "/api/v1/auth/register/provider/",
            {
                "email": "newinsurer@example.com",
                "password": "Strong@12345",
                "first_name": "New",
                "last_name": "Insurer",
                "organization_name": "New Mutual Insurance",
                "registration_number": "REG-999",
            },
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        org = Organization.objects.get(name="New Mutual Insurance")
        self.assertEqual(org.status, Organization.Status.PENDING)
        user = User.objects.get(email="newinsurer@example.com")
        self.assertTrue(Membership.objects.filter(user=user, organization=org, role=Membership.Role.OWNER).exists())


class VerificationTests(TestCase):
    def setUp(self):
        self.admin = make_user("admin@example.com", role=User.Role.ADMIN)
        self.provider = make_user("provider@example.com", role=User.Role.PROVIDER_ADMIN)
        self.org = make_org("Pending Insurer", status=Organization.Status.PENDING)
        add_member(self.provider, self.org, Membership.Role.OWNER)

    def test_admin_verification_creates_insurer_profile(self):
        client = auth_client(self.admin)
        resp = client.post(f"/api/v1/organizations/{self.org.id}/verify/", {"action": "verify"}, content_type="application/json")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.org.refresh_from_db()
        self.assertEqual(self.org.status, Organization.Status.VERIFIED)
        self.assertTrue(Insurer.objects.filter(organization=self.org).exists())

    def test_provider_cannot_verify_org(self):
        client = auth_client(self.provider)
        resp = client.post(f"/api/v1/organizations/{self.org.id}/verify/", {"action": "verify"}, content_type="application/json")
        self.assertEqual(resp.status_code, 403)

    def test_provider_cannot_delete_organization(self):
        client = auth_client(self.provider)
        resp = client.delete(f"/api/v1/organizations/{self.org.id}/")
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(Organization.objects.filter(pk=self.org.pk).exists())

    def test_reject_org(self):
        client = auth_client(self.admin)
        resp = client.post(
            f"/api/v1/organizations/{self.org.id}/verify/",
            {"action": "reject", "reason": "Documents incomplete"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.org.refresh_from_db()
        self.assertEqual(self.org.status, Organization.Status.REJECTED)


class MembershipIsolationTests(TestCase):
    def setUp(self):
        self.provider = make_user("owner@example.com", role=User.Role.PROVIDER_ADMIN)
        self.org_a = make_org("Org A")
        self.org_b = make_org("Org B")
        add_member(self.provider, self.org_a, Membership.Role.OWNER)
        self.agent_user = make_user("agent2@example.com")

    def test_provider_only_sees_own_organizations(self):
        client = auth_client(self.provider)
        resp = client.get("/api/v1/organizations/")
        self.assertEqual(resp.status_code, 200)
        names = [o["name"] for o in resp.json()["results"]]
        self.assertIn("Org A", names)
        self.assertNotIn("Org B", names)

    def test_provider_cannot_read_other_org(self):
        client = auth_client(self.provider)
        self.assertEqual(client.get(f"/api/v1/organizations/{self.org_b.id}/").status_code, 404)

    def test_add_member_updates_role(self):
        client = auth_client(self.provider)
        resp = client.post(
            f"/api/v1/organizations/{self.org_a.id}/members/",
            {"email": self.agent_user.email, "role": "agent"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        self.agent_user.refresh_from_db()
        self.assertEqual(self.agent_user.role, User.Role.AGENT)
        self.assertTrue(hasattr(self.agent_user, "agent_profile"))


class OrganizationDocumentAccessTests(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media_root)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.addCleanup(shutil.rmtree, self.media_root, True)
        self.provider = make_user("orgdoc@example.com", role=User.Role.PROVIDER_ADMIN)
        self.other_provider = make_user("otherorgdoc@example.com", role=User.Role.PROVIDER_ADMIN)
        self.org = make_org("Document Org")
        self.other_org = make_org("Other Document Org")
        add_member(self.provider, self.org, Membership.Role.OWNER)
        add_member(self.other_provider, self.other_org, Membership.Role.OWNER)
        self.client_auth = auth_client(self.provider)
        self.other_client = auth_client(self.other_provider)

    def upload(self):
        return self.client_auth.post(
            f"/api/v1/organizations/{self.org.id}/documents/",
            {
                "document_type": "Tax compliance certificate",
                "file": SimpleUploadedFile("tax.pdf", b"%PDF-1.4 tax", content_type="application/pdf"),
            },
            format="multipart",
        )

    def test_organization_document_download_is_scoped_and_audited(self):
        uploaded = self.upload()
        self.assertEqual(uploaded.status_code, 201, uploaded.content)
        body = uploaded.json()
        self.assertNotIn("file", body)
        path = urlparse(body["download_url"]).path
        downloaded = self.client_auth.get(path)
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(downloaded["Cache-Control"], "private, no-store")
        self.assertTrue(AuditLog.objects.filter(action="organization.document_downloaded").exists())
        self.assertEqual(self.other_client.get(path).status_code, 404)


class WorkforceInvitationTests(TestCase):
    def setUp(self):
        self.owner = make_user("workforce-owner@example.com", role=User.Role.PROVIDER_ADMIN)
        self.employee = make_user("workforce-employee@example.com")
        self.other_member = make_user("workforce-other@example.com", role=User.Role.PROVIDER_STAFF)
        self.org = make_org("Workforce Insurer")
        add_member(self.owner, self.org, Membership.Role.OWNER)
        add_member(self.other_member, self.org, Membership.Role.STAFF)
        self.client_auth = auth_client(self.owner)
        self.employee_client = auth_client(self.employee)

    def invite(self, email=None, role=Membership.Role.HR_MANAGER):
        response = self.client_auth.post(
            "/api/v1/organizations/invitations/",
            {"organization": str(self.org.id), "email": email or self.employee.email, "role": role},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        token = parse_qs(urlparse(body["invitation_url"]).query)["token"][0]
        return body, token

    def test_invitation_lifecycle_is_hashed_expiring_and_single_use(self):
        body, token = self.invite()
        invitation = OrganizationInvitation.objects.get(pk=body["id"])
        self.assertNotEqual(invitation.token_hash, token)
        self.assertFalse(Membership.objects.filter(user=self.employee, organization=self.org).exists())
        self.assertTrue(
            Notification.objects.filter(user=self.employee, title="Organisation invitation").exists()
        )
        self.assertFalse(
            Notification.objects.filter(user=self.other_member, title="Organisation invitation").exists()
        )

        accepted = self.employee_client.post(
            "/api/v1/organizations/invitations/accept/", {"token": token}, format="json"
        )
        self.assertEqual(accepted.status_code, 201, accepted.content)
        membership = Membership.objects.get(user=self.employee, organization=self.org)
        self.assertEqual(membership.role, Membership.Role.HR_MANAGER)
        self.assertEqual(membership.status, Membership.Status.ACTIVE)
        invitation.refresh_from_db()
        self.assertEqual(invitation.status, OrganizationInvitation.Status.ACCEPTED)
        self.assertNotEqual(invitation.token_hash, body["id"])

        reused = self.employee_client.post(
            "/api/v1/organizations/invitations/accept/", {"token": token}, format="json"
        )
        self.assertEqual(reused.status_code, 400)
        self.assertTrue(AuditLog.objects.filter(action="organization.invitation_created").exists())
        self.assertTrue(AuditLog.objects.filter(action="organization.invitation_accepted").exists())

    def test_expired_invitation_is_rejected(self):
        body, token = self.invite()
        invitation = OrganizationInvitation.objects.get(pk=body["id"])
        invitation.expires_at = timezone.now() - timedelta(minutes=1)
        invitation.save(update_fields=["expires_at"])
        response = self.employee_client.post(
            "/api/v1/organizations/invitations/accept/", {"token": token}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        invitation.refresh_from_db()
        self.assertEqual(invitation.status, OrganizationInvitation.Status.EXPIRED)
        self.assertFalse(Membership.objects.filter(user=self.employee, organization=self.org).exists())

    def test_invitation_for_another_email_cannot_be_accepted(self):
        body, token = self.invite(email="different-employee@example.com")
        response = self.employee_client.post(
            "/api/v1/organizations/invitations/accept/", {"token": token}, format="json"
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Membership.objects.filter(user=self.employee, organization=self.org).exists())

    def test_revoke_and_resend_are_audited(self):
        body, token = self.invite()
        invitation_id = body["id"]
        revoke = self.client_auth.post(
            f"/api/v1/organizations/invitations/{invitation_id}/revoke/", format="json"
        )
        self.assertEqual(revoke.status_code, 200, revoke.content)
        invitation = OrganizationInvitation.objects.get(pk=invitation_id)
        self.assertEqual(invitation.status, OrganizationInvitation.Status.REVOKED)
        self.assertNotEqual(invitation.token_hash, "")
        self.assertTrue(AuditLog.objects.filter(action="organization.invitation_revoked").exists())
        self.assertNotEqual(token, invitation.token_hash)

    def test_resend_issues_a_new_single_use_token(self):
        body, token = self.invite()
        invitation_id = body["id"]
        resend = self.client_auth.post(
            f"/api/v1/organizations/invitations/{invitation_id}/resend/", format="json"
        )
        self.assertEqual(resend.status_code, 200, resend.content)
        invitation = OrganizationInvitation.objects.get(pk=invitation_id)
        self.assertNotEqual(invitation.token_hash, "")
        self.assertTrue(AuditLog.objects.filter(action="organization.invitation_resent").exists())
        old_token_response = self.employee_client.post(
            "/api/v1/organizations/invitations/accept/", {"token": token}, format="json"
        )
        self.assertEqual(old_token_response.status_code, 400)


class WorkforcePermissionTests(TestCase):
    def setUp(self):
        self.owner = make_user("grant-owner@example.com", role=User.Role.PROVIDER_ADMIN)
        self.admin = make_user("grant-admin@example.com", role=User.Role.PROVIDER_STAFF)
        self.hr = make_user("grant-hr@example.com", role=User.Role.PROVIDER_STAFF)
        self.analyst = make_user("grant-analyst@example.com", role=User.Role.PROVIDER_STAFF)
        self.org = make_org("Grant Matrix Insurer")
        add_member(self.owner, self.org, Membership.Role.OWNER)
        add_member(self.admin, self.org, Membership.Role.ADMIN)
        add_member(self.hr, self.org, Membership.Role.HR_MANAGER)
        add_member(self.analyst, self.org, Membership.Role.ANALYST)
        self.owner_client = auth_client(self.owner)
        self.admin_client = auth_client(self.admin)
        self.hr_client = auth_client(self.hr)
        self.analyst_client = auth_client(self.analyst)

    def test_hr_manager_cannot_grant_finance_underwriting_or_owner_roles(self):
        for role in (
            Membership.Role.FINANCE_OFFICER,
            Membership.Role.UNDERWRITER,
            Membership.Role.ADMIN,
            Membership.Role.OWNER,
        ):
            response = self.hr_client.post(
                "/api/v1/organizations/invitations/",
                {
                    "organization": str(self.org.id),
                    "email": f"blocked-{role}@example.com",
                    "role": role,
                },
                format="json",
            )
            self.assertEqual(response.status_code, 403, response.content)

        allowed = self.hr_client.post(
            "/api/v1/organizations/invitations/",
            {
                "organization": str(self.org.id),
                "email": "hr-customer-service@example.com",
                "role": Membership.Role.CUSTOMER_SERVICE,
            },
            format="json",
        )
        self.assertEqual(allowed.status_code, 201, allowed.content)

    def test_admin_cannot_grant_owner_but_can_assign_other_sensitive_roles(self):
        blocked = self.admin_client.post(
            "/api/v1/organizations/invitations/",
            {
                "organization": str(self.org.id),
                "email": "new-owner@example.com",
                "role": Membership.Role.OWNER,
            },
            format="json",
        )
        self.assertEqual(blocked.status_code, 403)
        allowed = self.admin_client.post(
            "/api/v1/organizations/invitations/",
            {
                "organization": str(self.org.id),
                "email": "new-finance@example.com",
                "role": Membership.Role.FINANCE_OFFICER,
            },
            format="json",
        )
        self.assertEqual(allowed.status_code, 201, allowed.content)

    def test_analyst_is_read_only_and_cannot_manage_workforce(self):
        self.assertTrue(has_org_permission(self.analyst, self.org.id, "policies"))
        self.assertFalse(has_org_permission(self.analyst, self.org.id, "policies", write=True))
        response = self.analyst_client.post(
            f"/api/v1/organizations/{self.org.id}/members/",
            {"email": "analyst-added@example.com", "role": Membership.Role.STAFF},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_workforce_summary_is_permission_aware(self):
        owner_summary = self.owner_client.get(f"/api/v1/organizations/{self.org.id}/workforce/")
        self.assertEqual(owner_summary.status_code, 200)
        self.assertTrue(owner_summary.json()["can_manage"])
        self.assertIn("workforce", owner_summary.json()["permissions"])

        analyst_summary = self.analyst_client.get(f"/api/v1/organizations/{self.org.id}/workforce/")
        self.assertEqual(analyst_summary.status_code, 403)


class WorkforceStatusTests(TestCase):
    def setUp(self):
        self.owner = make_user("status-owner@example.com", role=User.Role.PROVIDER_ADMIN)
        self.employee = make_user("status-employee@example.com", role=User.Role.PROVIDER_STAFF)
        self.org = make_org("Status Insurer")
        self.owner_membership = add_member(self.owner, self.org, Membership.Role.OWNER)
        self.employee_membership = add_member(self.employee, self.org, Membership.Role.FINANCE_OFFICER)
        self.client_auth = auth_client(self.owner)

    def test_last_active_owner_cannot_be_suspended_or_deleted(self):
        suspend = self.client_auth.patch(
            f"/api/v1/organizations/{self.org.id}/members/{self.owner_membership.id}/",
            {"status": Membership.Status.SUSPENDED},
            format="json",
        )
        self.assertEqual(suspend.status_code, 400)
        delete = self.client_auth.delete(
            f"/api/v1/organizations/{self.org.id}/members/{self.owner_membership.id}/"
        )
        self.assertEqual(delete.status_code, 400)
        self.owner_membership.refresh_from_db()
        self.assertEqual(self.owner_membership.status, Membership.Status.ACTIVE)

    def test_owner_can_be_replaced_after_another_owner_is_added(self):
        second_owner = make_user("second-owner@example.com", role=User.Role.PROVIDER_STAFF)
        second_membership = add_member(second_owner, self.org, Membership.Role.OWNER)
        response = self.client_auth.patch(
            f"/api/v1/organizations/{self.org.id}/members/{self.owner_membership.id}/",
            {"status": Membership.Status.SUSPENDED},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.owner_membership.refresh_from_db()
        second_membership.refresh_from_db()
        self.assertEqual(self.owner_membership.status, Membership.Status.SUSPENDED)
        self.assertFalse(self.owner_membership.is_active)
        self.assertEqual(second_membership.status, Membership.Status.ACTIVE)
        self.assertFalse(has_org_permission(self.owner, self.org.id, "finance"))

    def test_suspension_immediately_removes_organisation_access(self):
        self.assertTrue(has_org_permission(self.employee, self.org.id, "finance"))
        self.assertIn(str(self.org.id), [str(value) for value in user_org_ids(self.employee)])
        response = self.client_auth.patch(
            f"/api/v1/organizations/{self.org.id}/members/{self.employee_membership.id}/",
            {"status": Membership.Status.SUSPENDED},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.employee_membership.refresh_from_db()
        self.assertEqual(self.employee_membership.status, Membership.Status.SUSPENDED)
        self.assertFalse(self.employee_membership.is_active)
        self.assertFalse(has_org_permission(self.employee, self.org.id, "finance"))
        self.assertNotIn(str(self.org.id), [str(value) for value in user_org_ids(self.employee)])
        self.assertTrue(AuditLog.objects.filter(action="organization.member_updated").exists())
        self.assertTrue(
            Notification.objects.filter(user=self.employee, title="Organization membership updated").exists()
        )

    def test_cross_organisation_invitations_are_not_listed(self):
        other_owner = make_user("other-owner@example.com", role=User.Role.PROVIDER_ADMIN)
        other_org = make_org("Other Insurer")
        add_member(other_owner, other_org, Membership.Role.OWNER)
        other_client = auth_client(other_owner)
        created = other_client.post(
            "/api/v1/organizations/invitations/",
            {"organization": str(other_org.id), "email": "outsider@example.com", "role": Membership.Role.STAFF},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.content)
        response = self.client_auth.get(f"/api/v1/organizations/invitations/?organization={other_org.id}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"], [])
