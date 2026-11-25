import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({ useQuery: vi.fn() }));
vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn() },
  listData: (payload) => payload?.results ?? payload ?? [],
}));

import { useQuery } from "@tanstack/react-query";
import CatalogProductDetail from "./CatalogProductDetail";

const workflow = {
  renewal_modes: ["new_trip"],
  claim_types: ["cancellation", "baggage_delay"],
  sensitive_data: true,
  underwriting_focus: "dates, destinations, travellers and activities",
  required_documents: ["identity_document", "travel_itinerary"],
};

const travelProduct = {
  id: "catalog-travel-1",
  name: "Traveller Choice",
  code: "TRV-001",
  version: 2,
  insurer: { display_name: "Beta Insurer", license_number: "LIC-12" },
  category: {
    stable_code: "travel",
    display_name: "Travel Insurance",
    icon: "Plane",
    supported_configuration: { lifecycle_workflow: workflow },
  },
  product_features: ["Annual multi-trip"],
  coverage_items: [],
  coverage_packages: [],
  exclusions: [],
  required_documents: [{ id: "doc-1", name: "Passport copy", is_mandatory: true }],
};

describe("CatalogProductDetail", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQuery).mockReturnValue({ isLoading: false, isError: false, data: travelProduct });
  });

  it("routes non-motor definitions into the generic quotation lifecycle", () => {
    render(<MemoryRouter><CatalogProductDetail /></MemoryRouter>);

    expect(screen.getByRole("heading", { name: "Traveller Choice" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Start a quotation/ })).toHaveAttribute("href", "/marketplace/quotations/catalog-travel-1");
    expect(screen.getByRole("link", { name: /More Travel Insurance products/ })).toHaveAttribute("href", "/marketplace/catalog/category/travel");
    expect(screen.getAllByText(/Available through insurer-configured products/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Motor products remain available|not yet available|unavailable/i)).not.toBeInTheDocument();
  });

  it("shows category-specific workflow metadata when supplied", () => {
    render(<MemoryRouter><CatalogProductDetail /></MemoryRouter>);

    expect(screen.getByText("Renewal mode")).toBeInTheDocument();
    expect(screen.getByText("New Trip")).toBeInTheDocument();
    expect(screen.getByText("Claim types")).toBeInTheDocument();
    expect(screen.getByText("Cancellation, Baggage Delay")).toBeInTheDocument();
    expect(screen.getAllByText("Required documents").length).toBeGreaterThan(0);
    expect(screen.getByText("Identity Document, Travel Itinerary")).toBeInTheDocument();
    expect(screen.getByText("Underwriting focus")).toBeInTheDocument();
    expect(screen.getByText(workflow.underwriting_focus)).toBeInTheDocument();
    expect(screen.getByText(/Explicit consent and restricted handling apply/)).toBeInTheDocument();
  });

  it("keeps a link to the legacy motor marketplace for motor products", () => {
    vi.mocked(useQuery).mockReturnValue({
      isLoading: false,
      isError: false,
      data: { ...travelProduct, category: { ...travelProduct.category, stable_code: "motor" } },
    });
    render(<MemoryRouter><CatalogProductDetail /></MemoryRouter>);

    expect(screen.getByRole("link", { name: "Visit motor marketplace" })).toHaveAttribute("href", "/app/marketplace?line=motor");
  });
});
