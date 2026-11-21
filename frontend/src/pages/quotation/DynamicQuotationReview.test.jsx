import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({ useQuery: vi.fn(), useMutation: vi.fn(), useQueryClient: vi.fn() }));
vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  listData: (payload) => payload?.results ?? payload ?? [],
}));
vi.mock("../../context/AuthContext", () => ({
  useAuth: () => ({ user: { role: "provider_admin", memberships: [{ organization_id: "org-1" }] } }),
}));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ push: vi.fn() }) }));

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../api/client";
import DynamicQuotationReview from "./DynamicQuotationReview";

const quotation = {
  id: "quote-1",
  reference: "DQ-001",
  status: "pending_review",
  customer_type: "individual",
  category_code: "property",
  product_name: "Home Protect",
  insurer_name: "Alpha Insurer",
  message: "Quotation requires insurer assessment.",
  currency: "KES",
  created_at: "2026-11-21T08:00:00Z",
  expires_at: "2026-12-21T08:00:00Z",
};

describe("DynamicQuotationReview", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    api.post.mockResolvedValue({ data: { id: "quote-1" } });
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    vi.mocked(useQuery).mockReturnValue({ isLoading: false, isError: false, data: [quotation], refetch: vi.fn() });
    vi.mocked(useMutation).mockImplementation((config) => ({ mutate: (variables) => config.mutationFn(variables), isPending: false }));
  });

  it("posts an insurer-entered manual premium without client-side calculation", () => {
    render(<MemoryRouter><DynamicQuotationReview /></MemoryRouter>);

    fireEvent.click(screen.getByRole("button", { name: "Quote" }));
    fireEvent.change(screen.getByLabelText(/Final premium/i), { target: { value: "12500.50" } });
    fireEvent.change(screen.getByLabelText(/Notes/i), { target: { value: "Manual assessment complete" } });
    fireEvent.click(screen.getByRole("button", { name: "Submit premium" }));

    expect(api.post).toHaveBeenCalledWith("/dynamic-quotation/quotations/quote-1/quote/", {
      final_premium: "12500.50",
      currency: "KES",
      notes: "Manual assessment complete",
    });
  });
});
