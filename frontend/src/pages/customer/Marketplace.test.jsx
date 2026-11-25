import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({
  useQuery: vi.fn(),
  useMutation: vi.fn(),
  useQueryClient: vi.fn(),
}));
vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong",
  listData: (payload) => payload?.results ?? payload ?? [],
}));

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Marketplace from "./Marketplace";

const LINE_NAMES = {
  motor: "Motor",
  health: "Health and medical",
  life: "Life",
  business: "Business and commercial",
  property: "Property and home",
  travel: "Travel",
  marine: "Marine and cargo",
  agriculture: "Agriculture",
  accident: "Personal accident",
  liability: "Liability",
};

const CATALOG_CODES = {
  motor: "motor",
  health: "health_medical",
  life: "life",
  business: "business_commercial",
  property: "property_home",
  travel: "travel",
  marine: "marine_cargo",
  agriculture: "agriculture",
  accident: "personal_accident",
  liability: "liability",
};

const categories = Object.entries(LINE_NAMES).map(([slug, name], index) => ({
  id: `cat-${index}`,
  slug,
  name,
  tagline: `${name} cover`,
  description: `${name} insurance`,
  status: slug === "motor" ? "live" : "expanding",
  is_live: slug === "motor",
  product_count: 0,
  insurer_count: 0,
}));

const catalogCategories = Object.entries(CATALOG_CODES).map(([slug, stable_code]) => ({
  id: `profile-${slug}`,
  stable_code,
  display_name: LINE_NAMES[slug],
  active: true,
  publication_available: true,
  supported_configuration:
    slug === "health"
      ? {
          lifecycle_workflow: {
            renewal_modes: ["renew"],
            claim_types: ["illness", "hospitalization"],
            sensitive_data: true,
            underwriting_focus: "age and declared medical history",
            required_documents: ["identity_document", "member_schedule"],
          },
        }
      : {},
}));

describe("Customer Marketplace", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useQueryClient.mockReturnValue({ invalidateQueries: vi.fn() });
    useMutation.mockReturnValue({ mutate: vi.fn(), isPending: false });
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => {
      const key = queryKey[0];
      if (key === "insurance-categories") return { isLoading: false, isError: false, data: { results: categories } };
      if (key === "public-catalog-categories") return { isLoading: false, isError: false, data: { results: catalogCategories } };
      if (key === "public-catalog-products") {
        return {
          isLoading: false,
          isError: false,
          data: { results: [{ id: "generic-health-1", name: "Family Health Plan", insurer: { display_name: "Beta Insurer" } }] },
        };
      }
      return { isLoading: false, isError: false, data: { results: [] } };
    });
  });

  it("gives every category card a product discovery CTA", () => {
    render(<MemoryRouter initialEntries={["/app/marketplace?line=health"]}><Marketplace /></MemoryRouter>);

    Object.entries(LINE_NAMES).forEach(([slug, name]) => {
      const links = screen.getAllByRole("link", { name: `Browse ${name} products` });
      expect(links.length).toBeGreaterThan(0);
      links.forEach((link) => expect(link).toHaveAttribute("href", `/marketplace/catalog/category/${CATALOG_CODES[slug]}`));
    });
  });

  it("does not label non-motor lines unavailable and keeps interest capture secondary", () => {
    render(<MemoryRouter initialEntries={["/app/marketplace?line=health"]}><Marketplace /></MemoryRouter>);

    expect(screen.getAllByText(/Available through insurer-configured products/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/unavailable|Motor only|expanding line|until providers are ready/i)).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /Register interest in Health and medical/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Start a generic quotation/ })).toHaveAttribute("href", "/marketplace/quotations?category=health_medical");
    expect(screen.getByRole("link", { name: /Start quote/ })).toHaveAttribute("href", "/marketplace/quotations/generic-health-1");
  });

  it("displays workflow metadata from the matching catalog category", () => {
    render(<MemoryRouter initialEntries={["/app/marketplace?line=health"]}><Marketplace /></MemoryRouter>);

    expect(screen.getByText("Renewal mode")).toBeInTheDocument();
    expect(screen.getByText("Claim types")).toBeInTheDocument();
    expect(screen.getByText("Illness, Hospitalization")).toBeInTheDocument();
    expect(screen.getByText("Required documents")).toBeInTheDocument();
    expect(screen.getByText("Identity Document, Member Schedule")).toBeInTheDocument();
    expect(screen.getByText("Underwriting focus")).toBeInTheDocument();
    expect(screen.getByText("age and declared medical history")).toBeInTheDocument();
    expect(screen.getByText(/Explicit consent and restricted handling apply/)).toBeInTheDocument();
  });

  it("preserves the motor legacy quote form", () => {
    render(<MemoryRouter initialEntries={["/app/marketplace?line=motor"]}><Marketplace /></MemoryRouter>);

    expect(screen.getByRole("heading", { name: "Request live motor quotations" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Request quotations/ })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Browse Motor products" })[0]).toHaveAttribute("href", "/marketplace/catalog/category/motor");
  });
});
