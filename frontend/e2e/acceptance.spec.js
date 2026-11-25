import { existsSync, mkdirSync, rmSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { frontendDir } from "./backend-config.mjs";
import {
  ACCOUNTS,
  apiLogin,
  bearer,
  login,
} from "./helpers";

const runSuffix = Date.now().toString(36);
const companyName = `Acceptance Assure ${runSuffix}`;
const providerEmail = `acceptance.provider.${runSuffix}@example.com`;
const providerPassword = "AcceptanceProvider@12345";
const productName = `Acceptance Motor Shield ${runSuffix}`;
const productCode = `ACC-${runSuffix.toUpperCase()}`;
const registrationNumber = `ACC-REG-${runSuffix}`;
const artifactsDir = path.resolve(frontendDir, "..", "acceptance-artifacts", "insurer-marketplace");

rmSync(artifactsDir, { recursive: true, force: true });
if (!existsSync(artifactsDir)) {
  mkdirSync(artifactsDir, { recursive: true });
}

const diagnostics = {
  consoleErrors: [],
  pageErrors: [],
  serverErrors: [],
};

function observe(page, label) {
  page.on("console", (message) => {
    if (message.type() === "error") diagnostics.consoleErrors.push(`${label}: ${message.text()}`);
  });
  page.on("pageerror", (error) => diagnostics.pageErrors.push(`${label}: ${error.message}`));
  page.on("response", (response) => {
    if (response.status() >= 500) diagnostics.serverErrors.push(`${label}: ${response.status()} ${response.url()}`);
  });
}

async function shot(page, name) {
  await page.screenshot({ path: path.join(artifactsDir, `${name}.png`), fullPage: true });
}

function documentFile(name) {
  return {
    name,
    mimeType: "application/pdf",
    buffer: Buffer.from(`%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n${name}\n`),
  };
}

async function waitForPost(page, urlPart) {
  return page.waitForResponse(
    (response) => response.url().includes(urlPart) && response.request().method() === "POST"
  );
}

test("insurer marketplace acceptance: onboarding, moderation, publication, public discovery and customer quoting", async ({ browser, request }) => {
  test.setTimeout(420_000);

  const publicContext = await browser.newContext();
  const publicPage = await publicContext.newPage();
  observe(publicPage, "public");

  const providerContext = await browser.newContext();
  const providerPage = await providerContext.newPage();
  observe(providerPage, "provider");

  const adminContext = await browser.newContext();
  const adminPage = await adminContext.newPage();
  observe(adminPage, "admin");

  const customerContext = await browser.newContext();
  const customerPage = await customerContext.newPage();
  observe(customerPage, "customer");

  let publicProductCountBefore = 0;
  let quoteRequestId = "";

  try {
    await test.step("Public baseline and clean registration", async () => {
      await publicPage.goto("/");
      await expect(publicPage.getByRole("heading", { name: "Insurance for every part of life and business." })).toBeVisible();
      await shot(publicPage, "01-public-landing");

      const summaryResponse = await request.get("/api/v1/public/marketplace/summary/");
      expect(summaryResponse.ok()).toBeTruthy();
      const summary = await summaryResponse.json();
      publicProductCountBefore = summary.stats.published_products;

      await providerPage.goto("/register?type=provider");
      await providerPage.getByRole("button", { name: "Insurer", exact: true }).click();
      await providerPage.getByLabel("First name").fill("Acceptance");
      await providerPage.getByLabel("Last name").fill("Insurer");
      await providerPage.getByLabel(/^Email address/).fill(providerEmail);
      await providerPage.getByLabel("Phone number").fill("+254711000222");
      await providerPage.getByLabel(/^Password/).fill(providerPassword);
      await providerPage.getByLabel("Registered company name").fill(companyName);
      await providerPage.getByLabel("Trading name").fill(companyName);
      await providerPage.getByLabel("Registration number").fill(registrationNumber);
      await providerPage.getByLabel("Tax ID").fill(`TAX-${runSuffix}`);
      await providerPage.getByLabel("Organization phone").fill("+254711000333");
      await providerPage.getByLabel("Organization email").fill(providerEmail);
      await providerPage.getByLabel("Country").fill("Kenya");
      await providerPage.getByLabel("County / region").fill("Nairobi");
      await providerPage.getByLabel("Your position").fill("Managing Director");
      await providerPage.getByLabel("Website").fill(`https://${runSuffix}.acceptance.example`);
      await providerPage.getByLabel("Address", { exact: true }).fill("Acceptance Plaza, Nairobi");
      await providerPage.getByLabel("Description", { exact: true }).fill("Fictional insurer created by the isolated browser acceptance test.");
      await providerPage.getByRole("checkbox").check();
      await providerPage.getByRole("button", { name: "Create provider account" }).click();
      await expect(providerPage.getByRole("dialog").getByRole("heading", { name: "Account created" })).toBeVisible();
      await shot(providerPage, "02-provider-registered");
      await providerPage.getByRole("button", { name: "Verify email now" }).click();
      await expect(providerPage.getByRole("dialog").getByRole("heading", { name: "Email verified" })).toBeVisible();
      await providerPage.getByRole("button", { name: "Continue to sign in" }).click();
      await expect(providerPage).toHaveURL(/\/login$/);

      await login(providerPage, { email: providerEmail, password: providerPassword, home: "/provider" });
      await expect(providerPage.getByText("Manage your insurance business.")).toBeVisible();
    });

    await test.step("Pending insurer completes onboarding and uploads evidence", async () => {
      await providerPage.goto("/provider/onboarding");
      await expect(providerPage.getByRole("heading", { name: "Insurer onboarding" })).toBeVisible();

      await providerPage.getByLabel("Legal company name").fill(companyName);
      await providerPage.getByLabel("Trading name").fill(companyName);
      await providerPage.getByLabel("Registration number").fill(registrationNumber);
      await providerPage.getByLabel("Year established").fill("2018");
      await providerPage.getByLabel("Tax ID").fill(`TAX-${runSuffix}`);
      await providerPage.getByLabel("Incorporation country").fill("Kenya");
      await providerPage.getByLabel("Email").first().fill(providerEmail);
      await providerPage.getByLabel("Phone").first().fill("+254711000333");
      await providerPage.getByLabel("Website").fill(`https://${runSuffix}.acceptance.example`);
      await providerPage.getByLabel("County / region").fill("Nairobi");
      await providerPage.getByLabel("Address", { exact: true }).fill("Acceptance Plaza, Nairobi");
      await providerPage.getByLabel("About the company", { exact: true }).fill("Fictional insurer used to exercise the complete marketplace acceptance workflow.");
      await providerPage.getByLabel("Regulator", { exact: true }).fill("Insurance Regulatory Authority");
      await providerPage.getByLabel("Jurisdiction", { exact: true }).fill("Kenya");
      await providerPage.getByLabel("Regulator reference").fill(`IRA-REF-${runSuffix}`);
      await providerPage.getByLabel("Licence number").fill(`IRA-LIC-${runSuffix}`);
      await providerPage.getByLabel("Licence issue date").fill("2025-01-15");
      await providerPage.getByLabel("Licence expiry date").fill("2031-12-31");
      await providerPage.getByLabel("Full name").fill("Acceptance Representative");
      await providerPage.getByLabel("Position").fill("Managing Director");
      await providerPage.getByLabel("Email").last().fill(`representative.${runSuffix}@example.com`);
      await providerPage.getByLabel("Phone").last().fill("+254711000444");
      await providerPage.getByLabel("National ID / passport").fill(`ID-${runSuffix}`);

      const motorCheckbox = providerPage.getByRole("checkbox", { name: /Motor/ });
      if (!(await motorCheckbox.isChecked())) await motorCheckbox.check();

      const saveResponsePromise = providerPage.waitForResponse(
        (response) => response.url().includes("/insurer-applications/") && response.request().method() === "PATCH"
      );
      await providerPage.getByRole("button", { name: "Save application" }).click();
      expect((await saveResponsePromise).ok()).toBeTruthy();
      await expect(providerPage.getByText("Verification application saved.")).toBeVisible();

      const evidence = [
        ["Certificate of incorporation", "certificate-of-incorporation.pdf"],
        ["Regulatory / IRA licence", "regulatory-licence.pdf"],
        ["Authorised representative ID", "representative-id.pdf"],
      ];
      for (const [label, filename] of evidence) {
        await providerPage.getByLabel("Document type").selectOption({ label });
        await providerPage.getByLabel("File").setInputFiles(documentFile(filename));
        const uploadPromise = waitForPost(providerPage, "/documents/");
        await providerPage.getByRole("button", { name: "Upload evidence" }).click();
        expect((await uploadPromise).ok()).toBeTruthy();
      }
      await expect(providerPage.getByText("Certificate of Incorporation", { exact: true })).toBeVisible();
      await expect(providerPage.getByText("Regulatory / IRA Licence", { exact: true })).toBeVisible();
      await expect(providerPage.getByText("Authorised Representative ID", { exact: true })).toBeVisible();
      await shot(providerPage, "03-onboarding-evidence-ready");

      await expect(providerPage.getByRole("button", { name: "Submit application" })).toBeEnabled();
      const submitPromise = waitForPost(providerPage, "/submit/");
      await providerPage.getByRole("button", { name: "Submit application" }).click();
      expect((await submitPromise).ok()).toBeTruthy();
      await expect(providerPage.getByText("Application submitted. Platform review can begin.")).toBeVisible();
      await shot(providerPage, "04-onboarding-submitted");

      const publicInsurers = await request.get("/api/v1/public/insurers/");
      expect(publicInsurers.ok()).toBeTruthy();
      expect(JSON.stringify(await publicInsurers.json())).not.toContain(companyName);
    });

    await test.step("Unapproved insurer cannot publish a product", async () => {
      await providerPage.goto("/provider/products");
      await providerPage.getByRole("button", { name: "New product" }).first().click();
      await providerPage.getByLabel("Product name").fill(`Pending Product ${runSuffix}`);
      await providerPage.getByLabel("Product code").fill(`PEND-${runSuffix}`);
      await providerPage.getByLabel("Description").fill("Must not be publishable before verification.");
      await providerPage.getByRole("button", { name: "Create product" }).click();
      await expect(providerPage.getByRole("dialog").getByText("No insurer profile is linked to your organization. Ask an administrator to verify your organization.")).toBeVisible();
      await shot(providerPage, "05-pending-product-blocked");
      await providerPage.getByRole("button", { name: "Cancel" }).click();
    });

    await test.step("Platform admin reviews evidence and approves the insurer", async () => {
      await login(adminPage, ACCOUNTS.admin);
      await adminPage.goto("/notifications");
      await expect(adminPage.getByText("Insurer application submitted")).toBeVisible();
      await expect(adminPage.getByText(new RegExp(companyName))).toBeVisible();
      await shot(adminPage, "06-admin-submission-notification");

      await adminPage.goto("/admin/verification");
      await adminPage.getByPlaceholder("Search applications").fill(companyName);
      const applicationCard = adminPage.locator(".surface").filter({ hasText: companyName }).first();
      await expect(applicationCard).toBeVisible();
      await applicationCard.getByRole("button", { name: "Start review" }).click();
      const reviewDialog = adminPage.getByRole("dialog");
      await expect(reviewDialog.getByRole("heading", { name: "Start Review" })).toBeVisible();
      const startReviewPromise = waitForPost(adminPage, "/verification/");
      await reviewDialog.getByRole("button", { name: "Start Review" }).click();
      expect((await startReviewPromise).ok()).toBeTruthy();
      await expect(applicationCard.getByText("Under Review")).toBeVisible();
      await shot(adminPage, "07-admin-under-review");

      await applicationCard.getByRole("button", { name: "Review" }).click();
      const detailDialog = adminPage.getByRole("dialog");
      await expect(detailDialog.getByText("Evidence documents")).toBeVisible();
      const verifyButtons = detailDialog.getByRole("button", { name: "Verify", exact: true });
      for (let index = 0; index < 3; index += 1) {
        await expect(verifyButtons).toHaveCount(3 - index);
        const verifyPromise = waitForPost(adminPage, "/review/");
        await verifyButtons.first().click();
        expect((await verifyPromise).ok()).toBeTruthy();
        await expect(verifyButtons).toHaveCount(2 - index);
      }
      await shot(adminPage, "08-admin-evidence-verified");

      await detailDialog.getByRole("button", { name: "Approve", exact: true }).click();
      const approveDialog = adminPage.getByRole("dialog");
      await expect(approveDialog.getByRole("heading", { name: "Approve" })).toBeVisible();
      await approveDialog.getByLabel("Review note (optional)").fill("Acceptance evidence verified.");
      const approvePromise = waitForPost(adminPage, "/verification/");
      await approveDialog.getByRole("button", { name: "Approve", exact: true }).click();
      expect((await approvePromise).ok()).toBeTruthy();
      await expect(applicationCard.getByText("Approved")).toBeVisible();
      await shot(adminPage, "09-admin-insurer-approved");
    });

    await test.step("Provider receives approval notification and audit trail is recorded", async () => {
      await providerPage.goto("/notifications");
      await expect(providerPage.getByText("Insurer application approved")).toBeVisible();
      await expect(providerPage.getByRole("button", { name: "Insurer application approved" }).filter({ hasText: companyName })).toBeVisible();
      await shot(providerPage, "10-provider-approval-notification");

      await providerPage.goto("/provider/onboarding");
      await expect(providerPage.getByText("Approved", { exact: true }).first()).toBeVisible();
      await shot(providerPage, "11-provider-onboarding-approved");

      await adminPage.goto("/admin/audit");
      await expect(adminPage.getByText("insurer_application.approve").first()).toBeVisible();
      await expect(adminPage.getByText("insurer_application.document_verify").first()).toBeVisible();
      await shot(adminPage, "12-admin-audit-trail");
    });

    await test.step("Approved insurer creates a draft product", async () => {
      await providerPage.goto("/provider/products");
      await expect(providerPage.getByText(companyName).first()).toBeVisible();
      await providerPage.getByRole("button", { name: "New product" }).first().click();
      await providerPage.getByLabel("Product name").fill(productName);
      await providerPage.getByLabel("Product code").fill(productCode);
      const motorLineSelect = providerPage.getByLabel("Insurance line");
      const motorOptionValue = await motorLineSelect.locator("option", { hasText: /^Motor/ }).first().getAttribute("value");
      await motorLineSelect.selectOption({ value: motorOptionValue });
      await providerPage.getByLabel("Description").fill("Acceptance comprehensive motor cover from a newly verified fictional insurer.");
      await providerPage.getByLabel("Base rate (%)").fill("4.5000");
      await providerPage.getByLabel("Minimum premium").fill("6500.00");
      await providerPage.getByLabel("Excess amount").fill("7500.00");
      await providerPage.getByLabel("Benefits (one per line)").fill("Own damage\nThird-party liability\nFire and theft");
      await providerPage.getByLabel("Exclusions (one per line)").fill("Racing\nUnlicensed drivers");
      await providerPage.getByLabel("Eligibility").fill("Owners of private passenger vehicles registered in Kenya.");
      await providerPage.getByLabel("Terms").fill("Acceptance terms apply. Cover is subject to underwriting and policy issuance.");
      const createPromise = waitForPost(providerPage, "/products/");
      await providerPage.getByRole("button", { name: "Create product" }).click();
      expect((await createPromise).ok()).toBeTruthy();
      await expect(providerPage.getByText("Product created.")).toBeVisible();
      const productCard = providerPage.locator(".surface").filter({ hasText: productName }).first();
      await expect(productCard.getByText("Draft", { exact: true })).toBeVisible();
      await shot(providerPage, "13-provider-product-draft");
    });

    await test.step("Draft and submitted products remain hidden from the public", async () => {
      const draftResponse = await request.get(`/api/v1/public/products/?search=${encodeURIComponent(productName)}`);
      expect(draftResponse.ok()).toBeTruthy();
      expect((await draftResponse.json()).count).toBe(0);

      await publicPage.goto(`/marketplace?search=${encodeURIComponent(productName)}`);
      await expect(publicPage.getByText("No published products matched. Try a different term or browse an insurance line below.")).toBeVisible();
      await shot(publicPage, "14-public-draft-hidden");

      const productCard = providerPage.locator(".surface").filter({ hasText: productName }).first();
      const submitPromise = waitForPost(providerPage, "/submit/");
      await productCard.getByRole("button", { name: "Submit" }).click();
      expect((await submitPromise).ok()).toBeTruthy();
      await expect(productCard.getByText("Submitted", { exact: true })).toBeVisible();
      await shot(providerPage, "15-provider-product-submitted");

      const submittedResponse = await request.get(`/api/v1/public/products/?search=${encodeURIComponent(productName)}`);
      expect(submittedResponse.ok()).toBeTruthy();
      expect((await submittedResponse.json()).count).toBe(0);
    });

    await test.step("Platform admin reviews, approves and publishes the product", async () => {
      await adminPage.goto("/admin/products");
      await adminPage.getByPlaceholder("Search products").fill(productName);
      const moderationCard = adminPage.locator(".surface").filter({ hasText: productName }).first();
      await expect(moderationCard.getByText("Submitted", { exact: true })).toBeVisible();
      await moderationCard.getByRole("button", { name: "Start review" }).click();
      const reviewDialog = adminPage.getByRole("dialog");
      await reviewDialog.getByLabel("Note (optional)").fill("Acceptance product review started.");
      const reviewPromise = waitForPost(adminPage, "/start_review/");
      await reviewDialog.getByRole("button", { name: "Start Review" }).click();
      expect((await reviewPromise).ok()).toBeTruthy();
      await shot(adminPage, "16-admin-product-in-review");

      await adminPage.getByRole("tab", { name: "Under Review", exact: true }).click();
      await adminPage.getByPlaceholder("Search products").fill(productName);
      const underReviewCard = adminPage.locator(".surface").filter({ hasText: productName }).first();
      await expect(underReviewCard.getByText("Under review", { exact: true })).toBeVisible();
      await underReviewCard.getByRole("button", { name: "Approve", exact: true }).click();
      const approveDialog = adminPage.getByRole("dialog");
      await approveDialog.getByLabel("Note (optional)").fill("Acceptance product approved.");
      const approvePromise = waitForPost(adminPage, "/approve/");
      await approveDialog.getByRole("button", { name: "Approve", exact: true }).click();
      expect((await approvePromise).ok()).toBeTruthy();
      await shot(adminPage, "17-admin-product-approved");

      await adminPage.getByRole("tab", { name: "Approved", exact: true }).click();
      await adminPage.getByPlaceholder("Search products").fill(productName);
      const approvedCard = adminPage.locator(".surface").filter({ hasText: productName }).first();
      await expect(approvedCard.getByText("Approved", { exact: true })).toBeVisible();
      await approvedCard.getByRole("button", { name: "Publish" }).click();
      const publishDialog = adminPage.getByRole("dialog");
      await publishDialog.getByLabel("Note (optional)").fill("Acceptance publication.");
      const publishPromise = waitForPost(adminPage, "/publish/");
      await publishDialog.getByRole("button", { name: "Publish" }).click();
      expect((await publishPromise).ok()).toBeTruthy();
      await shot(adminPage, "18-admin-product-published");
    });

    await test.step("Public marketplace exposes the verified insurer and published product", async () => {
      const summaryResponse = await request.get("/api/v1/public/marketplace/summary/");
      expect(summaryResponse.ok()).toBeTruthy();
      const summary = await summaryResponse.json();
      expect(summary.stats.published_products).toBe(publicProductCountBefore + 1);

      await publicPage.goto("/marketplace");
      await expect(publicPage.getByRole("heading", { name: "Find the right cover from insurers you can verify." })).toBeVisible();
      await expect(publicPage.getByText(productName).first()).toBeVisible();
      await shot(publicPage, "19-public-marketplace-published");

      await publicPage.goto("/marketplace/motor");
      await expect(publicPage.getByRole("heading", { name: "Motor", exact: true })).toBeVisible();
      await expect(publicPage.getByText(productName).first()).toBeVisible();
      await shot(publicPage, "20-public-motor-category");

      await publicPage.goto("/marketplace/insurers");
      await expect(publicPage.getByText(companyName).first()).toBeVisible();
      await publicPage.getByRole("link", { name: new RegExp(companyName) }).first().click();
      await expect(publicPage.getByRole("heading", { name: companyName, exact: true })).toBeVisible();
      await expect(publicPage.getByText("Verified provider", { exact: true })).toBeVisible();
      await expect(publicPage.getByText(productName).first()).toBeVisible();
      await shot(publicPage, "21-public-verified-insurer");

      await publicPage.goto(`/marketplace?search=${encodeURIComponent(productName)}`);
      await expect(publicPage.getByText("Results for", { exact: false })).toBeVisible();
      await publicPage.getByRole("link", { name: new RegExp(productName) }).first().click();
      await expect(publicPage.getByRole("heading", { name: productName, exact: true })).toBeVisible();
      await expect(publicPage.getByText(companyName).first()).toBeVisible();
      await expect(publicPage.getByText("From KES 6,500")).toBeVisible();
      await expect(publicPage.getByText("Own damage")).toBeVisible();
      await expect(publicPage.getByText("Racing")).toBeVisible();
      await expect(publicPage.getByText("Owners of private passenger vehicles registered in Kenya.")).toBeVisible();
      await expect(publicPage.getByText("Live", { exact: true }).first()).toBeVisible();
      const quotationLink = publicPage.getByRole("link", { name: /Request a quotation/ });
      await expect(quotationLink).toHaveAttribute("href", /\/app\/marketplace\?line=motor/);
      await shot(publicPage, "22-public-product-detail");
    });

    await test.step("Existing customer requests a live quotation and selects the new insurer", async () => {
      await login(customerPage, ACCOUNTS.customer);
      await customerPage.goto("/app/marketplace?line=motor");
      await expect(customerPage.getByRole("heading", { name: "Request live motor quotations" })).toBeVisible();
      await customerPage.getByLabel("Vehicle").selectOption({ label: "KDE 100E · Toyota Corolla (2020)" });
      await expect(customerPage.getByLabel("Sum insured (KES)")).not.toHaveValue("");
      const quotePromise = waitForPost(customerPage, "/quotation-requests/");
      await customerPage.getByRole("button", { name: "Request quotations" }).click();
      expect((await quotePromise).ok()).toBeTruthy();
      await expect(customerPage).toHaveURL(/\/app\/quotes\/[0-9a-f-]+$/);
      quoteRequestId = customerPage.url().split("/").pop();
      await expect(customerPage.getByText(companyName).first()).toBeVisible();
      await expect(customerPage.getByText(productName).first()).toBeVisible();
      await shot(customerPage, "23-customer-quotes-received");

      const quoteCard = customerPage.locator(".surface").filter({ hasText: companyName }).filter({
        has: customerPage.getByRole("button", { name: /Select offer/ }),
      }).first();
      await expect(quoteCard).toBeVisible();
      await quoteCard.getByRole("button", { name: /Select offer/ }).click();
      await expect(customerPage).toHaveURL(/\/app\/applications\/[0-9a-f-]+$/);
      await expect(customerPage.getByRole("heading", { name: new RegExp(companyName) })).toBeVisible();
      await expect(customerPage.getByText(productName).first()).toBeVisible();
      await shot(customerPage, "24-customer-application-started");

      const submitApplicationPromise = waitForPost(customerPage, "/submit/");
      await customerPage.getByRole("button", { name: "Submit application" }).click();
      expect((await submitApplicationPromise).ok()).toBeTruthy();
      await expect(customerPage.getByText("Submitted", { exact: true }).first()).toBeVisible();
      await shot(customerPage, "25-customer-application-submitted");
    });

    await test.step("Anonymous and cross-role security checks", async () => {
      const anonymousProducts = await request.get("/api/v1/products/");
      expect(anonymousProducts.status()).toBe(401);
      const publicProducts = await request.get("/api/v1/public/products/");
      expect(publicProducts.status()).toBe(200);

      const customerToken = await apiLogin(request, ACCOUNTS.customer);
      const customerAdmin = await request.get("/api/v1/admin/dashboard/", { headers: bearer(customerToken) });
      expect(customerAdmin.status()).toBe(403);
      const customerProductCreate = await request.post("/api/v1/products/", {
        headers: bearer(customerToken),
        data: {
          name: "Forbidden product",
          code: `NOPE-${runSuffix.toUpperCase()}`,
          category: "comprehensive",
          description: "A customer must never be allowed to create this product.",
          base_premium_rate: "4.5000",
          minimum_premium: "6500.00",
          excess_amount: "7500.00",
        },
      });
      expect(customerProductCreate.status()).toBe(403);

      const providerToken = await apiLogin(request, { email: providerEmail, password: providerPassword });
      const providerAdmin = await request.get("/api/v1/admin/dashboard/", { headers: bearer(providerToken) });
      expect(providerAdmin.status()).toBe(403);
      const providerPublicDeals = await request.get("/api/v1/public/deals/");
      expect(providerPublicDeals.status()).toBe(200);

      const otherCustomerToken = await apiLogin(request, ACCOUNTS.customer2);
      const crossTenantQuote = await request.get(`/api/v1/quotation-requests/${quoteRequestId}/`, {
        headers: bearer(otherCustomerToken),
      });
      expect(crossTenantQuote.status()).toBe(404);

      await customerPage.goto("/admin/verification");
      await expect(customerPage).toHaveURL(/\/app$/);
      await shot(customerPage, "26-customer-admin-route-blocked");
    });

    await test.step("Analytics data reflects real actions and no console/server errors occurred", async () => {
      const adminToken = await apiLogin(request, ACCOUNTS.admin);
      const dashboardResponse = await request.get("/api/v1/admin/dashboard/", { headers: bearer(adminToken) });
      expect(dashboardResponse.ok()).toBeTruthy();
      const dashboard = await dashboardResponse.json();
      expect(dashboard.catalogue.products).toBeGreaterThan(0);
      expect(dashboard.marketplace.quotation_requests).toBeGreaterThan(0);

      const auditResponse = await request.get("/api/v1/admin/audit-logs/?limit=200", { headers: bearer(adminToken) });
      expect(auditResponse.ok()).toBeTruthy();
      const auditActions = (await auditResponse.json()).map((row) => row.action);
      expect(auditActions).toContain("insurer_application.approve");
      expect(auditActions).toContain("product.published");

      await adminPage.goto("/admin");
      await expect(adminPage.getByRole("heading", { name: "Your InsureConnect control centre." })).toBeVisible();
      await shot(adminPage, "27-admin-dashboard");

      expect(diagnostics.consoleErrors, diagnostics.consoleErrors.join("\n")).toEqual([]);
      expect(diagnostics.pageErrors, diagnostics.pageErrors.join("\n")).toEqual([]);
      expect(diagnostics.serverErrors, diagnostics.serverErrors.join("\n")).toEqual([]);
    });
  } finally {
    await providerContext.close();
    await adminContext.close();
    await customerContext.close();
    await publicContext.close();
  }
});
