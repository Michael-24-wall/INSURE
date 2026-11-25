import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({ useQuery: vi.fn() }));
vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn() },
  listData: (payload) => payload?.results ?? payload ?? [],
}));

import { useQuery } from "@tanstack/react-query";
import PublicProductDetail from "./ProductDetail";

const workflow = {
  renewal_modes: ["renew"],
  default_renewal_mode: "renew",
  claim_types: ["hospitalization", "illness"],
  sensitive_data: true,
  underwriting_focus: "age, dependants and declared medical history",
  required_documents: ["identity_document", "member_schedule"],
};

const healthProduct = {
  id: "legacy-health-1",
  name: "Health Protect",
  line_slug: "health",
  line_name: "Health and medical",
  line_status: "expanding",
  insurer_name: "Alpha Insurer",
  insurer_slug: "alpha-insurer",
  pricing_mode: "request_quote",
  quote_available: false,
  benefits: ["Inpatient care"],
  exclusions: ["Pre-existing conditions"],
  category: { supported_configuration: { lifecycle_workflow: workflow } },
};

const motorProduct = {
  ...healthProduct,
  id: "legacy-motor-1",
  name: "Motor Protect",
  line_slug: "motor",
  line_name: "Motor",
  line_status: "live",
  pricing_mode: "calculated",
  minimum_premium: 6500,
  quote_available: true,
  category: undefined,
};

describe("PublicProductDetail", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => ({
      isLoading: false,
      isError: false,
      data: queryKey[0] === "public-product"
        ? healthProduct
        : { count: 1, results: [{ id: "generic-1", name: "Insurer Health Plan", insurer: { display_name: "Beta Insurer" } }] },
    }));
  });

  it("offers discovery and a quotation route for a non-motor product", () => {
    render(<MemoryRouter><PublicProductDetail /></MemoryRouter>);

    expect(screen.getByRole("heading", { name: "Health Protect" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Browse Health and medical products/ })[0]).toHaveAttribute("href", "/marketplace/catalog/category/health_medical");
    expect(screen.getByRole("link", { name: /Start a generic quotation/ })).toHaveAttribute("href", "/marketplace/quotations?category=health_medical");
    expect(screen.getAllByText(/Available through insurer-configured products/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/not yet available|Motor only|expanding line|unavailable/i)).not.toBeInTheDocument();
  });

  it("shows category workflow metadata supplied in supported_configuration", () => {
    render(<MemoryRouter><PublicProductDetail /></MemoryRouter>);

    expect(screen.getByText("Renewal mode")).toBeInTheDocument();
    expect(screen.getByText("Renew")).toBeInTheDocument();
    expect(screen.getByText("Claim types")).toBeInTheDocument();
    expect(screen.getByText("Hospitalization, Illness")).toBeInTheDocument();
    expect(screen.getByText("Required documents")).toBeInTheDocument();
    expect(screen.getByText("Identity Document, Member Schedule")).toBeInTheDocument();
    expect(screen.getByText("Underwriting focus")).toBeInTheDocument();
    expect(screen.getByText(workflow.underwriting_focus)).toBeInTheDocument();
    expect(screen.getByText(/Explicit consent and restricted handling apply/)).toBeInTheDocument();
  });

  it("offers direct links to published generic products", () => {
    render(<MemoryRouter><PublicProductDetail /></MemoryRouter>);

    expect(screen.getByText("Insurer Health Plan")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /View definition/ })).toHaveAttribute("href", "/marketplace/catalog/product/generic-1");
    expect(screen.getByRole("link", { name: /Start quote/ })).toHaveAttribute("href", "/marketplace/quotations/generic-1");
  });

  it("keeps the legacy motor quotation CTA", () => {
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => ({
      isLoading: false,
      isError: false,
      data: queryKey[0] === "public-product" ? motorProduct : { count: 0, results: [] },
    }));
    render(<MemoryRouter><PublicProductDetail /></MemoryRouter>);

    expect(screen.getByRole("link", { name: /Request a quotation/ })).toHaveAttribute("href", "/app/marketplace?line=motor");
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByText(/From KES\s*6,500/)).toBeInTheDocument();
  });
});
