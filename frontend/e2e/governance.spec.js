import { expect, test } from "@playwright/test";
import { ACCOUNTS, apiLogin, bearer, login } from "./helpers";

const runSuffix = Date.now().toString(36);
const dealTitle = `Governance Offer ${runSuffix}`;

async function waitForPost(page, urlPart) {
  return page.waitForResponse(
    (response) => response.url().includes(urlPart) && response.request().method() === "POST"
  );
}

test("platform admin governs deal approvals and analytics reflect real marketplace activity", async ({
  browser,
  request,
}) => {
  test.setTimeout(300_000);

  const context = await browser.newContext();
  const page = await context.newPage();

  try {
    const adminToken = await apiLogin(request, ACCOUNTS.admin);
    const providerToken = await apiLogin(request, ACCOUNTS.provider);

    const productsResponse = await request.get("/api/v1/products/?search=E2E%20Comprehensive%20Cover", {
      headers: bearer(providerToken),
    });
    expect(productsResponse.ok(), `Product lookup failed: ${await productsResponse.text()}`).toBeTruthy();
    const products = await productsResponse.json();
    expect(products.results.length).toBeGreaterThan(0);
    const productId = products.results[0].id;

    const createResponse = await request.post("/api/v1/product-deals/", {
      headers: bearer(providerToken),
      data: {
        product: productId,
        title: dealTitle,
        description: "Isolated governance test promotion.",
        discount_type: "percentage",
        discount_value: "12.00",
        starts_at: new Date(Date.now() - 3_600_000).toISOString(),
        ends_at: new Date(Date.now() + 7 * 86_400_000).toISOString(),
      },
    });
    expect(createResponse.ok(), `Deal creation failed: ${await createResponse.text()}`).toBeTruthy();
    const deal = await createResponse.json();

    const submitResponse = await request.post(`/api/v1/product-deals/${deal.id}/submit/`, {
      headers: bearer(providerToken),
    });
    expect(submitResponse.ok(), `Deal submission failed: ${await submitResponse.text()}`).toBeTruthy();

    await login(page, ACCOUNTS.admin);
    await page.goto("/admin/deals");
    await expect(page.getByRole("heading", { name: "Deal approvals", level: 1 })).toBeVisible();
    await page.getByPlaceholder("Search deals").fill(dealTitle);
    const card = page.locator(".surface").filter({ hasText: dealTitle }).first();
    await expect(card.getByText("Submitted", { exact: true })).toBeVisible();

    await card.getByRole("button", { name: "Request information" }).click();
    const reasonDialog = page.getByRole("dialog");
    await reasonDialog.getByLabel("Reason").fill("Confirm the promotion period before approval.");
    const requestInfoPromise = waitForPost(page, "/request_information/");
    await reasonDialog.getByRole("button", { name: "Request information" }).click();
    expect((await requestInfoPromise).ok()).toBeTruthy();

    const resubmitResponse = await request.post(`/api/v1/product-deals/${deal.id}/submit/`, {
      headers: bearer(providerToken),
    });
    expect(resubmitResponse.ok(), `Deal resubmission failed: ${await resubmitResponse.text()}`).toBeTruthy();

    await page.reload();
    await page.getByRole("tab", { name: "Submitted", exact: true }).click();
    await page.getByPlaceholder("Search deals").fill(dealTitle);
    const reviewCard = page.locator(".surface").filter({ hasText: dealTitle }).first();
    await expect(reviewCard).toBeVisible();

    await reviewCard.getByRole("button", { name: "Start review" }).click();
    const reviewDialog = page.getByRole("dialog");
    const reviewPromise = waitForPost(page, "/start_review/");
    await reviewDialog.getByRole("button", { name: "Start Review" }).click();
    expect((await reviewPromise).ok()).toBeTruthy();

    await page.getByRole("tab", { name: "Under Review", exact: true }).click();
    await page.getByPlaceholder("Search deals").fill(dealTitle);
    const approveCard = page.locator(".surface").filter({ hasText: dealTitle }).first();
    await approveCard.getByRole("button", { name: "Approve" }).click();
    const approveDialog = page.getByRole("dialog");
    const approvePromise = waitForPost(page, "/approve/");
    await approveDialog.getByRole("button", { name: "Approve" }).click();
    expect((await approvePromise).ok()).toBeTruthy();

    await page.getByRole("tab", { name: "Approved", exact: true }).click();
    await page.getByPlaceholder("Search deals").fill(dealTitle);
    const publishCard = page.locator(".surface").filter({ hasText: dealTitle }).first();
    await publishCard.getByRole("button", { name: "Publish" }).click();
    const publishDialog = page.getByRole("dialog");
    const publishPromise = waitForPost(page, "/publish/");
    await publishDialog.getByRole("button", { name: "Publish" }).click();
    expect((await publishPromise).ok()).toBeTruthy();

    const publicDeals = await request.get("/api/v1/public/deals/");
    expect(publicDeals.ok()).toBeTruthy();
    expect((await publicDeals.json()).map((row) => row.id)).toContain(deal.id);

    const dealDetail = await request.get(`/api/v1/public/deals/${deal.id}/`);
    expect(dealDetail.ok()).toBeTruthy();

    const eventsResponse = await request.get("/api/v1/analytics/marketplace-events/?event_type=deal_view", {
      headers: bearer(adminToken),
    });
    expect(eventsResponse.ok(), `Analytics lookup failed: ${await eventsResponse.text()}`).toBeTruthy();
    const events = await eventsResponse.json();
    expect(events.some((event) => event.deal === deal.id)).toBeTruthy();

    await page.getByRole("tab", { name: "Published", exact: true }).click();
    await page.getByPlaceholder("Search deals").fill(dealTitle);
    const publishedCard = page.locator(".surface").filter({ hasText: dealTitle }).first();
    await publishedCard.getByRole("button", { name: "Expire" }).click();
    const expireDialog = page.getByRole("dialog");
    await expireDialog.getByLabel("Reason").fill("Promotional period ended.");
    const expirePromise = waitForPost(page, "/expire/");
    await expireDialog.getByRole("button", { name: "Expire" }).click();
    expect((await expirePromise).ok()).toBeTruthy();

    const expiredPublicDeals = await request.get("/api/v1/public/deals/");
    expect(expiredPublicDeals.ok()).toBeTruthy();
    expect((await expiredPublicDeals.json()).map((row) => row.id)).not.toContain(deal.id);
  } finally {
    await context.close();
  }
});
