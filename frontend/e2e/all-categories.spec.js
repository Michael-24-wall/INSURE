import { expect, test } from "@playwright/test";

const categories = [
  { code: "motor", name: "Motor Insurance", focus: "vehicle, driver and usage risk" },
  { code: "health_medical", name: "Health & Medical Insurance", focus: "age, dependants, declared medical history and consent scope" },
  { code: "life", name: "Life Insurance", focus: "age, sum assured, term, smoking status and beneficiary data" },
  { code: "business_commercial", name: "Business & Commercial Insurance", focus: "industry, turnover, employees, locations and exposure" },
  { code: "property_home", name: "Property & Home Insurance", focus: "construction, occupancy, valuation, perils and security" },
  { code: "travel", name: "Travel Insurance", focus: "dates, destinations, travellers, activities and medical declaration" },
  { code: "marine_cargo", name: "Marine & Cargo Insurance", focus: "commodity, value, route, carrier, packaging and transit exposure" },
  { code: "agriculture", name: "Agriculture Insurance", focus: "enterprise, location, acreage or quantities, season and prior losses" },
  { code: "personal_accident", name: "Personal Accident Insurance", focus: "age, occupation class, activities and benefit limits" },
  { code: "liability", name: "Liability Insurance", focus: "activity, exposure basis, limits, retroactive terms and prior claims" },
];

for (const category of categories) {
  test(`${category.name} is discoverable with its category-specific lifecycle metadata`, async ({ page }) => {
    await page.goto(`/marketplace/catalog/category/${category.code}`);
    await expect(page.getByRole("heading", { name: category.name, level: 1 })).toBeVisible();
    await expect(page.getByText("Available", { exact: true })).toBeVisible();
    await expect(page.getByRole("link", { name: /Start a quotation/ })).toHaveAttribute(
      "href",
      `/marketplace/quotations?category=${category.code}`
    );
    await expect(page.getByText(`Focus: ${category.focus}`)).toBeVisible();
  });
}

test("dynamic quotation marketplace applies stable and legacy category query parameters", async ({ page }) => {
  await page.goto("/marketplace/quotations?category=health_medical");
  await expect(page.getByLabel("Filter by category")).toHaveValue("health_medical");

  await page.goto("/marketplace/quotations?category=marine");
  await expect(page.getByLabel("Filter by category")).toHaveValue("marine_cargo");
});
