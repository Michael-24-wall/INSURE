import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({
  useQuery: vi.fn(),
  useMutation: vi.fn(),
  useQueryClient: vi.fn(),
}));

vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  listData: (payload) => payload?.results ?? payload ?? [],
}));

vi.mock("../../context/ToastContext", () => ({
  useToast: () => ({ push: vi.fn() }),
}));

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import AdminDealModeration from "./DealModeration";

const deal = {
  id: "deal-1",
  title: "Launch offer",
  insurer_name: "Test Insurer",
  product_name: "Motor Comprehensive",
  status: "submitted",
  discount_type: "percentage",
  discount_value: "10.00",
  starts_at: "2026-11-01T00:00:00Z",
  ends_at: "2026-12-01T00:00:00Z",
};

describe("AdminDealModeration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    vi.mocked(useQuery).mockReturnValue({ isLoading: false, isError: false, data: [deal] });
  });

  it("renders governance actions for a submitted deal", () => {
    vi.mocked(useMutation).mockReturnValue({ mutate: vi.fn(), isPending: false });

    render(
      <MemoryRouter>
        <AdminDealModeration />
      </MemoryRouter>
    );

    expect(screen.getByText("Deal approvals")).toBeInTheDocument();
    expect(screen.getByText("Launch offer")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start review" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Request information" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject" })).toBeInTheDocument();
  });

  it("submits an approval action through the deal governance API", () => {
    const mutate = vi.fn();
    vi.mocked(useMutation).mockReturnValue({ mutate, isPending: false });

    render(
      <MemoryRouter>
        <AdminDealModeration />
      </MemoryRouter>
    );

    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Approve" })[1]);

    expect(mutate).toHaveBeenCalledWith(expect.objectContaining({ deal, name: "approve" }));
  });
});
