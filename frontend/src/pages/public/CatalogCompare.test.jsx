import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({ useMutation: vi.fn() }));
vi.mock("../../api/client", () => ({
  default: { post: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  listData: (payload) => payload?.results ?? payload ?? [],
}));

import { useMutation } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import CatalogCompare from "./CatalogCompare";

const product = {
  id: "product-1",
  name: "Motor Protect",
  description: "Published motor product",
  version: 2,
  product_features: ["Core cover"],
  category: { display_name: "Motor Insurance", icon: "Car" },
  insurer: { display_name: "Alpha Insurer" },
  coverage_items: [{ id: "coverage-1" }],
  coverage_packages: [],
};

describe("CatalogCompare", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.removeItem("autoinssure.catalog.compare");
    localStorage.setItem("autoinssure.catalog.compare", JSON.stringify([product.id]));
    vi.mocked(useMutation).mockReturnValue({
      mutate: vi.fn(),
      isIdle: false,
      isLoading: false,
      isError: false,
      data: [product],
    });
  });

  it("renders selected published products without pricing claims", () => {
    render(<MemoryRouter><CatalogCompare /></MemoryRouter>);
    expect(screen.getByText("Compare published definitions")).toBeInTheDocument();
    expect(screen.getByText("Motor Protect")).toBeInTheDocument();
    expect(screen.queryByText(/premium|price|KES/i)).not.toBeInTheDocument();
  });
});
