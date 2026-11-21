import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({
  useQuery: vi.fn(),
  useMutation: vi.fn(),
  useQueryClient: vi.fn(),
}));
vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  listData: (payload) => payload?.results ?? payload ?? [],
}));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ push: vi.fn() }) }));

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import CatalogAdmin from "./CatalogAdmin";

const product = {
  id: "product-1",
  name: "Health Select",
  code: "HEALTH-001",
  status: "submitted",
  version: 1,
  insurer_detail: { display_name: "Alpha Insurer" },
  category_profile_detail: { display_name: "Health & Medical Insurance", icon: "HeartPulse" },
};

describe("CatalogAdmin", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => ({
      isLoading: false,
      isError: false,
      data: queryKey[0] === "catalog-admin-products" ? [product] : [],
    }));
  });

  it("renders platform-only moderation controls", () => {
    vi.mocked(useMutation).mockReturnValue({ mutate: vi.fn(), isPending: false });
    render(<CatalogAdmin />);
    expect(screen.getByText("Multi-line catalogue control")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start review" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve" })).toBeInTheDocument();
  });

  it("submits an approval action for platform review", () => {
    const mutate = vi.fn();
    vi.mocked(useMutation).mockReturnValue({ mutate, isPending: false });
    render(<CatalogAdmin />);
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Approve" })[1]);
    expect(mutate).toHaveBeenCalled();
  });
});
