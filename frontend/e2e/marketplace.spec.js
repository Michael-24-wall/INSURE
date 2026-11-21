import { expect, test } from "@playwright/test";

test("public marketplace exposes verified products, categories and insurer pages", async ({ page }) => {
  await page.goto("/marketplace");
  await expect(page.getByRole("heading", { name: "Find the right cover from insurers you can verify." })).toBeVisible();
  await expect(page.getByText("E2E Comprehensive Cover").first()).toBeVisible();

  await page.goto("/marketplace/motor");
  await expect(page.getByRole("heading", { name: "Motor", exact: true })).toBeVisible();
  await expect(page.getByText("E2E Comprehensive Cover").first()).toBeVisible();

  await page.getByRole("link", { name: /E2E Comprehensive Cover/ }).first().click();
  await expect(page).toHaveURL(/\/marketplace\/product\/[0-9a-f-]+$/);
  await expect(page.getByRole("heading", { name: "E2E Comprehensive Cover", exact: true })).toBeVisible();
  await expect(page.getByText("E2E Alpha Insurance").first()).toBeVisible();

  await page.goto("/marketplace/insurers");
  await expect(page.getByRole("heading", { name: "Insurers with verified regulatory evidence." })).toBeVisible();
  await expect(page.getByText("E2E Alpha Insurance").first()).toBeVisible();

  await page.getByRole("link", { name: /E2E Alpha Insurance/ }).first().click();
  await expect(page).toHaveURL(/\/marketplace\/insurer\/[a-z0-9-]+$/);
  await expect(page.getByRole("heading", { name: "E2E Alpha Insurance", exact: true })).toBeVisible();
});
