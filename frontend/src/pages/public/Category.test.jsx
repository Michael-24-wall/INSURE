import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({ useQuery: vi.fn() }));
vi.mock("../../api/client", () => ({
  default: { get: vi.fn() },
  listData: (payload) => payload?.results ?? payload ?? [],
}));

import { useQuery } from "@tanstack/react-query";
import PublicCategory from "./Category";

const profile = {
  id: "profile-health",
  stable_code: "health_medical",
  category_slug: "health",
  display_name: "Health and medical",
  description: "Medical cover",
  active: true,
  publication_available: true,
  supported_configuration: {
    lifecycle_workflow: { renewal_modes: ["renew"], claim_types: ["illness"] },
  },
};

const legacyCategory = {
  id: "category-health",
  slug: "health",
  name: "Health and medical",
  description: "Medical cover",
  products: [],
  insurers: [],
};

const genericProduct = {
  id: "generic-health-1",
  name: "Family Health Plan",
  insurer: { display_name: "Beta Insurer" },
};

function renderCategory() {
  render(
    <MemoryRouter initialEntries={["/marketplace/health"]}>
      <Routes>
        <Route path="/marketplace/:slug" element={<PublicCategory />} />
      </Routes>
    </MemoryRouter>
  );
}

describe("PublicCategory", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => {
      const key = queryKey[0];
      if (key === "public-catalog-categories") return { isLoading: false, isError: false, data: { results: [profile] } };
      if (key === "public-category") return { isLoading: false, isError: false, data: legacyCategory };
      if (key === "public-catalog-products") return { isLoading: false, isError: false, data: { results: [genericProduct] } };
      return { isLoading: false, isError: false, data: { results: [] } };
    });
  });

  it("offers generic quotation and catalog routes for a publishable legacy line", () => {
    renderCategory();

    expect(screen.getByRole("heading", { name: "Health and medical" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Browse dynamic quotations/ })).toHaveAttribute("href", "/marketplace/quotations?category=health_medical");
    expect(screen.getAllByRole("link", { name: /Browse catalog products/ })[0]).toHaveAttribute("href", "/marketplace/catalog/category/health_medical");
    expect(screen.getByRole("link", { name: /View definition/ })).toHaveAttribute("href", "/marketplace/catalog/product/generic-health-1");
    expect(screen.getByRole("link", { name: /Start quote/ })).toHaveAttribute("href", "/marketplace/quotations/generic-health-1");
  });

  it("does not show stale expanding or register-interest copy", () => {
    renderCategory();

    expect(screen.getAllByText(/Available through insurer-configured products/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Register interest|This line is still expanding|Expanding/i)).not.toBeInTheDocument();
  });
});
