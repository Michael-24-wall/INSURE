import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { backendDir } from "./backend-config.mjs";
import { apiLogin, bearer, listResult, newLoggedInPage } from "./helpers";

const credentials = JSON.parse(
  readFileSync(path.join(backendDir, ".test-accounts.e2e.json"), "utf8")
).accounts;

function account(key) {
  const account = credentials.find((item) => item.key === key);
  expect(account, `Missing ${key} E2E account`).toBeTruthy();
  return account;
}

async function postJson(request, url, token, data = {}) {
  const response = await request.post(url, { headers: bearer(token), data });
  expect(response.ok(), `POST ${url} failed: ${await response.text()}`).toBeTruthy();
  return response.json();
}

test("broker can reach every broker workspace page", async ({ browser }) => {
  const session = await newLoggedInPage(browser, account("broker"));
  await expect(session.page).toHaveURL(/\/broker\/?$/);
  await expect(session.page.getByRole("heading", { name: /Welcome, QA Broker/ })).toBeVisible();

  await session.page.goto("/broker/applications");
  await expect(session.page.getByRole("heading", { name: "Insurer applications" })).toBeVisible();

  await session.page.goto("/broker/appointments");
  await expect(session.page.getByRole("heading", { name: "Insurer appointments" })).toBeVisible();

  await session.page.goto("/broker/documents");
  await expect(session.page.getByRole("heading", { name: "Broker documents" })).toBeVisible();

  await session.context.close();
});

test("insurer admin can reach broker network management", async ({ browser }) => {
  const session = await newLoggedInPage(browser, account("insurer_admin"));
  await session.page.goto("/provider/brokers");
  await expect(session.page.getByRole("heading", { name: "Broker network" })).toBeVisible();
  await session.context.close();
});

test("insurer approvals remain independent across suspension, expiry and renewal", async ({ request }) => {
  const brokerToken = await apiLogin(request, account("broker"));
  const insurerToken = await apiLogin(request, account("insurer_admin"));

  const insurers = await listResult(
    request,
    brokerToken,
    "/api/v1/broker-network/insurers/?page_size=200"
  );
  const insurer = insurers.results.find((item) => item.display_name === "QA Test Insurer") || insurers.results[0];
  expect(insurer).toBeTruthy();

  const application = await postJson(request, "/api/v1/broker-network/applications/", brokerToken, {
    insurer: insurer.id,
    notes: "E2E appointment request",
  });
  expect(application.status).toBe("draft");

  const submitted = await postJson(
    request,
    `/api/v1/broker-network/applications/${application.id}/submit/`,
    brokerToken
  );
  expect(submitted.status).toBe("submitted");

  const appointment = await postJson(
    request,
    `/api/v1/broker-network/applications/${application.id}/approve/`,
    insurerToken,
    {
      notes: "Approved by QA Test Insurer",
      expires_at: "2027-12-31",
    }
  );
  expect(appointment.status).toBe("active");

  const appointments = await listResult(request, brokerToken, "/api/v1/broker-network/appointments/");
  expect(appointments.results.some((item) => item.id === appointment.id)).toBeTruthy();

  const suspended = await postJson(
    request,
    `/api/v1/broker-network/appointments/${appointment.id}/suspend/`,
    insurerToken,
    { reason: "E2E compliance review" }
  );
  expect(suspended.status).toBe("suspended");

  const blocked = await request.get("/api/v1/broker-network/referral-eligibility/", {
    headers: bearer(brokerToken),
  });
  expect(blocked.status()).toBe(403);

  const expired = await postJson(
    request,
    `/api/v1/broker-network/appointments/${appointment.id}/expire/`,
    insurerToken,
    { notes: "E2E expiry" }
  );
  expect(expired.status).toBe("expired");

  const renewed = await postJson(
    request,
    `/api/v1/broker-network/appointments/${appointment.id}/renew/`,
    insurerToken,
    { expires_at: "2028-12-31", notes: "E2E renewal" }
  );
  expect(renewed.status).toBe("active");

  const renewedAppointments = await listResult(
    request,
    brokerToken,
    "/api/v1/broker-network/appointments/?page_size=200"
  );
  expect(
    renewedAppointments.results.find((item) => item.id === appointment.id)?.status
  ).toBe("renewed");

  const allowed = await listResult(request, brokerToken, "/api/v1/broker-network/referral-eligibility/");
  expect(allowed.appointments.some((item) => item.id === renewed.id)).toBeTruthy();
});
