import { expect, test } from "@playwright/test";
import { ACCOUNTS, apiLogin, listResult, newLoggedInPage } from "./helpers";

test("authorised insurer manager invites an employee who gains scoped access after acceptance", async ({
  browser,
  request,
}) => {
  test.setTimeout(300_000);

  let invitationUrl;
  const { context: providerContext, page: providerPage } = await newLoggedInPage(browser, ACCOUNTS.provider);

  try {
    await providerPage.goto("/provider/workforce");
    await expect(providerPage.getByRole("heading", { name: "Workforce & permissions" })).toBeVisible();
    await providerPage.getByRole("button", { name: "Invite employee" }).click();

    const dialog = providerPage.getByRole("dialog");
    await dialog.getByLabel("Email address").fill(ACCOUNTS.customer2.email);
    await dialog.getByLabel("Organisation role").selectOption("hr_manager");

    const invitationPromise = providerPage.waitForResponse(
      (response) => response.url().includes("/api/v1/organizations/invitations/") && response.request().method() === "POST"
    );
    await dialog.getByRole("button", { name: "Send invitation" }).click();
    const invitationResponse = await invitationPromise;
    expect(invitationResponse.ok(), `Invitation creation failed: ${await invitationResponse.text()}`).toBeTruthy();
    const invitation = await invitationResponse.json();
    expect(invitation.role).toBe("hr_manager");
    expect(invitation.invitation_url).toMatch(/\/invitations\/accept\?token=/);
    invitationUrl = invitation.invitation_url;
  } finally {
    await providerContext.close();
  }

  const { context: employeeContext, page: employeePage } = await newLoggedInPage(browser, ACCOUNTS.customer2);

  try {
    await employeePage.goto(invitationUrl);
    await expect(employeePage.getByRole("heading", { name: "Join E2E Alpha Insurance" })).toBeVisible();
    await expect(employeePage.getByText("HR / Team Manager", { exact: true })).toBeVisible();

    const acceptPromise = employeePage.waitForResponse(
      (response) => response.url().includes("/api/v1/organizations/invitations/accept/") && response.request().method() === "POST"
    );
    await employeePage.getByRole("button", { name: "Accept invitation" }).click();
    const acceptResponse = await acceptPromise;
    expect(acceptResponse.ok(), `Invitation acceptance failed: ${await acceptResponse.text()}`).toBeTruthy();

    await expect(employeePage).toHaveURL(/\/provider(?:\/|$)/);

    const employeeToken = await apiLogin(request, ACCOUNTS.customer2);
    const me = await listResult(request, employeeToken, "/api/v1/auth/me/");
    const membership = (me.memberships || []).find(
      (row) => row.organization_name === "E2E Alpha Insurance" && row.role === "hr_manager" && row.status === "active"
    );
    expect(membership, `Expected active HR membership for ${ACCOUNTS.customer2.email}`).toBeTruthy();
    expect(membership.permissions).not.toContain("finance");
    expect(membership.permission_levels.finance).toBeUndefined();
  } finally {
    await employeeContext.close();
  }
});
