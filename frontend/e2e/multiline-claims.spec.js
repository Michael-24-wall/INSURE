import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";
import { backendDir } from "./backend-config.mjs";
import { newLoggedInPage } from "./helpers";

const accounts = JSON.parse(
  readFileSync(path.join(backendDir, ".test-accounts.e2e.json"), "utf8")
).accounts.filter((account) => account.password);

const views = [
  { key: "customer", label: "Customer", path: "/inspections/multiline-assessments", heading: "Multiline assessments" },
  { key: "insurer_admin", label: "Insurer admin", path: "/claims/multiline-assessments", heading: "Multiline assessments" },
  { key: "claims", label: "Claims officer", path: "/claims/multiline-assessments", heading: "Multiline assessments" },
  { key: "inspector", label: "Inspector", path: "/inspector/multiline-assessments", heading: "My assessments" },
  { key: "admin", label: "Platform admin", path: "/claims/multiline-assessments", heading: "Multiline assessments" },
];

for (const view of views) {
  test(`${view.label} can open the multiline assessment workspace`, async ({ browser }) => {
    const account = accounts.find((item) => item.key === view.key);
    expect(account, `Missing ${view.key} test account`).toBeTruthy();

    const session = await newLoggedInPage(browser, account);
    await session.page.goto(view.path);
    await expect(session.page.getByRole("main").getByRole("heading", { name: view.heading, level: 2, exact: true })).toBeVisible();
    await expect(session.page.getByRole("link", { name: "Multiline assessments", exact: true })).toBeVisible();
    await session.context.close();
  });
}
