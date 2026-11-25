import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({ useQuery: vi.fn() }));
vi.mock("../../api/client", () => ({
  default: { get: vi.fn() },
  listData: (payload) => payload?.results ?? payload ?? [],
}));

import { useQuery } from "@tanstack/react-query";
import DynamicQuotationProducts from "./DynamicQuotationProducts";

const codes = [
  "motor",
  "health_medical",
  "life",
  "business_commercial",
  "property_home",
  "travel",
  "marine_cargo",
  "agriculture",
  "personal_accident",
  "liability",
];

const catalogCategories = codes.map((stable_code, index) => ({
  id: `cat-${index}`,
  stable_code,
  display_name: stable_code.replaceAll("_", " "),
  active: true,
  publication_available: true,
}));

const products = [
  { id: "product-motor", name: "Motor Plan", code: "M-1", category_code: "motor", insurer_name: "Alpha Insurer", version: 1 },
  { id: "product-health", name: "Family Health", code: "H-1", category_code: "health_medical", insurer_name: "Beta Insurer", version: 1 },
];

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location-search">{location.search}</div>;
}

function renderAt(search = "") {
  render(
    <MemoryRouter initialEntries={[`/marketplace/quotations${search}`]}>
      <DynamicQuotationProducts />
      <LocationProbe />
    </MemoryRouter>
  );
}

describe("DynamicQuotationProducts", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => ({
      isLoading: false,
      isError: false,
      data: queryKey[0] === "public-catalog-categories" ? { results: catalogCategories } : { results: products },
    }));
  });

  it("preselects the category filter from a stable code query parameter", () => {
    renderAt("?category=health_medical");

    expect(screen.getByLabelText("Filter by category")).toHaveValue("health_medical");
    expect(screen.getByText("Family Health")).toBeInTheDocument();
    expect(screen.queryByText("Motor Plan")).not.toBeInTheDocument();
  });

  it("accepts a legacy slug and canonicalizes the URL to the stable code", () => {
    renderAt("?category=health");

    expect(screen.getByLabelText("Filter by category")).toHaveValue("health_medical");
    expect(screen.getByTestId("location-search")).toHaveTextContent("category=health_medical");
  });

  it("clears the URL filter when All categories is chosen", () => {
    renderAt("?category=motor");
    fireEvent.change(screen.getByLabelText("Filter by category"), { target: { value: "" } });

    expect(screen.getByTestId("location-search").textContent).toBe("");
    expect(screen.getByText("Motor Plan")).toBeInTheDocument();
    expect(screen.getByText("Family Health")).toBeInTheDocument();
  });

  it("offers all ten publishable categories in the filter", () => {
    renderAt();

    const options = [...screen.getByLabelText("Filter by category").querySelectorAll("option")];
    expect(options.map((option) => option.value)).toEqual(["", ...codes]);
  });
});
