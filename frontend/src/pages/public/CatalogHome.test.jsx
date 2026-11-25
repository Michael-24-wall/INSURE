import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({ useQuery: vi.fn() }));
vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn() },
  listData: (payload) => payload?.results ?? payload ?? [],
}));

import { useQuery } from "@tanstack/react-query";
import CatalogHome from "./CatalogHome";

const categories = [
  {
    id: "cat-motor",
    stable_code: "motor",
    display_name: "Motor Insurance",
    description: "Motor cover",
    icon: "Car",
    active: true,
    publication_available: true,
  },
  {
    id: "cat-health",
    stable_code: "health_medical",
    display_name: "Health & Medical Insurance",
    description: "Medical cover",
    icon: "HeartPulse",
    active: true,
    publication_available: true,
  },
];

const product = {
  id: "product-1",
  name: "Motor Protect",
  description: "Insurer-defined motor product",
  code: "MOTOR-001",
  version: 1,
  product_features: ["Windscreen cover"],
  category: categories[0],
  insurer: { display_name: "Alpha Insurer" },
};

describe("CatalogHome", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.removeItem("autoinssure.catalog.compare");
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => ({
      isLoading: false,
      isError: false,
      data: queryKey[0] === "public-catalog-categories" ? categories : { count: 1, results: [product] },
    }));
  });

  it("renders registry categories and genuinely published products", () => {
    render(<MemoryRouter><CatalogHome /></MemoryRouter>);
    expect(screen.getByText("Motor Insurance")).toBeInTheDocument();
    expect(screen.getByText("Health & Medical Insurance")).toBeInTheDocument();
    expect(screen.getByText("Motor Protect")).toBeInTheDocument();
    expect(screen.getAllByText("Available").length).toBeGreaterThan(0);
    expect(screen.queryByText(/Expanding|Visit motor marketplace/i)).not.toBeInTheDocument();
  });

  it("routes every category card through its stable catalog code", () => {
    render(<MemoryRouter><CatalogHome /></MemoryRouter>);
    const hrefs = screen.getAllByRole("link").map((link) => link.getAttribute("href"));
    expect(hrefs).toContain("/marketplace/catalog/category/motor");
    expect(hrefs).toContain("/marketplace/catalog/category/health_medical");
    expect(hrefs).toContain("/marketplace/quotations");
  });

  it("does not present unsupported pricing in public discovery", () => {
    render(<MemoryRouter><CatalogHome /></MemoryRouter>);
    expect(screen.queryByText(/premium/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/KES|USD|\bprice\b/i)).not.toBeInTheDocument();
  });
});
