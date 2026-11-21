import { expect, test } from "@playwright/test";
import { ACCOUNTS, apiLogin, bearer, listResult, newLoggedInPage } from "./helpers";

async function postJson(request, url, token, data = {}) {
  const response = await request.post(url, { headers: bearer(token), data });
  expect(response.ok(), `POST ${url} failed: ${await response.text()}`).toBeTruthy();
  return response.json();
}

test("insurer CRM assignment and document requests appear in the customer journey", async ({ browser, request }) => {
  const providerToken = await apiLogin(request, ACCOUNTS.provider);
  const customerToken = await apiLogin(request, ACCOUNTS.customer2);

  const applications = await listResult(
    request,
    providerToken,
    "/api/v1/insurer-crm/applications/?page_size=200"
  );
  const application = applications.results.find(
    (item) => item.customer_email === ACCOUNTS.customer2.email
  );
  expect(application, "Expected a submitted E2E customer application in the CRM queue").toBeTruthy();

  const employees = await listResult(
    request,
    providerToken,
    "/api/v1/insurer-crm/employees/assignable/"
  );
  const assignee = employees.find((item) => item.email === ACCOUNTS.provider.email) || employees[0];
  expect(assignee, "Expected an assignable insurer employee").toBeTruthy();

  await postJson(
    request,
    `/api/v1/insurer-crm/applications/${application.id}/assign/`,
    providerToken,
    { user_id: assignee.id, reason: "E2E CRM assignment" }
  );

  const documentName = `E2E CRM document ${Date.now()}`;
  await postJson(
    request,
    `/api/v1/insurer-crm/applications/${application.id}/document-requests/`,
    providerToken,
    { name: documentName, description: "Provide this document for E2E verification." }
  );

  const customerJourney = await listResult(
    request,
    customerToken,
    `/api/v1/insurer-crm/customer/applications/${application.id}/journey/`
  );
  expect(customerJourney.document_requests.some((item) => item.name === documentName)).toBeTruthy();

  const provider = await newLoggedInPage(browser, ACCOUNTS.provider);
  await provider.page.goto("/provider/crm/work-queue");
  await expect(provider.page.getByRole("heading", { name: "Application work queue" })).toBeVisible();
  await provider.page.getByLabel("Search").fill(application.application_number);
  await expect(provider.page.getByText(application.application_number)).toBeVisible();

  await provider.page.goto(`/provider/crm/applications/${application.id}`);
  await expect(provider.page.getByRole("heading", { name: "Underwriting control" })).toBeVisible();
  await expect(provider.page.getByText(documentName)).toBeVisible();
  await expect(provider.page.getByRole("heading", { name: "Status history" })).toBeVisible();

  const customer = await newLoggedInPage(browser, ACCOUNTS.customer2);
  await customer.page.goto(`/app/applications/${application.id}/journey`);
  await expect(customer.page.getByRole("heading", { name: "Application status timeline" })).toBeVisible();
  const documentCard = customer.page.locator(".surface").filter({ hasText: documentName });
  await expect(documentCard).toBeVisible();
  await documentCard.getByPlaceholder("Upload or reference").fill("E2E-CRM-REF");
  await documentCard.getByRole("button", { name: "Mark submitted" }).click();
  await expect(documentCard.getByText("Submitted", { exact: true })).toBeVisible();

  await provider.context.close();
  await customer.context.close();
});
