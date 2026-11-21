import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { backendDir } from "./backend-config.mjs";
import { apiLogin, bearer, listResult, newLoggedInPage } from "./helpers";

const credentials = JSON.parse(
  readFileSync(path.join(backendDir, ".test-accounts.e2e.json"), "utf8")
).accounts;

function account(key) {
  const found = credentials.find((item) => item.key === key);
  expect(found, `Missing ${key} E2E account`).toBeTruthy();
  return found;
}

async function postJson(request, url, token, data = {}) {
  const response = await request.post(url, { headers: bearer(token), data });
  expect(response.ok(), `POST ${url} failed: ${await response.text()}`).toBeTruthy();
  return response.json();
}

test("broker referral attribution follows a referred customer into the workspace", async ({ browser, request }) => {
  const brokerAccount = account("broker");
  const insurerAccount = account("insurer_admin");
  const brokerToken = await apiLogin(request, brokerAccount);
  const insurerToken = await apiLogin(request, insurerAccount);

  const insurers = await listResult(
    request,
    brokerToken,
    "/api/v1/broker-network/insurers/?page_size=200"
  );
  const insurer = insurers.results.find((item) => item.display_name === "QA Test Insurer") || insurers.results[0];
  expect(insurer).toBeTruthy();

  const appointments = await listResult(
    request,
    brokerToken,
    "/api/v1/broker-network/appointments/?page_size=200"
  );
  const hasActiveAppointment = appointments.results.some(
    (item) =>
      item.insurer === insurer.id &&
      item.status === "active" &&
      item.can_create_referrals
  );
  if (!hasActiveAppointment) {
    const application = await postJson(request, "/api/v1/broker-network/applications/", brokerToken, {
      insurer: insurer.id,
      notes: "E2E referral attribution test",
    });
    await postJson(
      request,
      `/api/v1/broker-network/applications/${application.id}/submit/`,
      brokerToken
    );
    await postJson(
      request,
      `/api/v1/broker-network/applications/${application.id}/approve/`,
      insurerToken,
      { notes: "Approved for referral attribution E2E", expires_at: "2030-12-31" }
    );
  }

  const existingCodes = await listResult(
    request,
    brokerToken,
    "/api/v1/customer-attribution/referral-codes/?page_size=200"
  );
  const activeCode = existingCodes.results.find(
    (item) => item.insurer === insurer.id && item.status === "active"
  );
  const referralCode = activeCode || await postJson(request, "/api/v1/customer-attribution/referral-codes/", brokerToken, {
    insurer: insurer.id,
    label: "E2E referral",
  });
  expect(referralCode.code).toMatch(/^REF-/);

  const lookup = await request.get(
    `/api/v1/customer-attribution/public/referrals/${referralCode.code}/?insurer=${insurer.id}`
  );
  expect(lookup.ok(), `Referral lookup failed: ${await lookup.text()}`).toBeTruthy();
  const lookupBody = await lookup.json();
  expect(lookupBody.broker_name).toBe(brokerAccount.display_name || "QA Broker");
  expect(lookupBody.insurer_name).toBe(insurer.display_name);

  const page = await browser.newPage();
  const email = `e2e.referral.${Date.now()}@example.com`;
  await page.goto(`/register?ref=${referralCode.code}&insurer=${insurer.id}`);
  await expect(page.getByText(`${lookupBody.broker_name} referred you for ${lookupBody.insurer_name}.`)).toBeVisible();
  await page.getByLabel("First name").fill("Referral");
  await page.getByLabel("Last name").fill("Customer");
  await page.getByLabel(/^Email address/).fill(email);
  await page.getByLabel("Phone number").fill("+254700000999");
  await page.getByLabel(/^Password/).fill("E2eCustomer@12345");
  await page.getByLabel("Consent to broker attribution").check();
  await page.getByLabel("Platform terms").check();
  await page.getByRole("button", { name: "Create customer account" }).click();
  await expect(page.getByText(`Broker attribution: ${lookupBody.broker_name}`)).toBeVisible();
  await page.getByRole("button", { name: "Verify email now" }).click();
  await expect(page.getByRole("dialog").getByRole("heading", { name: "Email verified" })).toBeVisible();
  await page.getByRole("button", { name: "Continue to sign in" }).click();

  const customerToken = await apiLogin(request, { email, password: "E2eCustomer@12345" });
  const attributions = await listResult(
    request,
    customerToken,
    "/api/v1/customer-attribution/me/"
  );
  const active = attributions.find((item) => item.status === "active");
  expect(active, "Expected an active broker attribution for the referred customer").toBeTruthy();
  expect(active.broker_name).toBe(lookupBody.broker_name);
  expect(active.insurer_name).toBe(lookupBody.insurer_name);

  const brokerSession = await newLoggedInPage(browser, brokerAccount);
  await brokerSession.page.goto("/broker/referrals");
  await expect(brokerSession.page.getByRole("heading", { name: "Customer referrals" })).toBeVisible();
  await expect(brokerSession.page.getByText(/e2\*+@example\.com/)).toBeVisible();
  await brokerSession.context.close();

  await page.close();
});
