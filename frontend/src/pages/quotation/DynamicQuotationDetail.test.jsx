import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({ useQuery: vi.fn(), useMutation: vi.fn(), useQueryClient: vi.fn() }));
vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn() },
  downloadFile: vi.fn(),
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  listData: (payload) => payload?.results ?? payload ?? [],
}));
vi.mock("../../context/AuthContext", () => ({ useAuth: () => ({ user: { role: "customer" } }) }));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ push: vi.fn() }) }));
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return { ...actual, useParams: () => ({ id: "quote-1" }) };
});

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import DynamicQuotationDetail from "./DynamicQuotationDetail";

const quotation = {
  id: "quote-1",
  reference: "DQ-001",
  status: "pending_review",
  customer_type: "individual",
  category_code: "property",
  product_name: "Home Protect",
  insurer_name: "Alpha Insurer",
  questionnaire_version: 2,
  sensitive_answer_count: 2,
  pricing_status: "insurer_review",
  message: "Quotation requires insurer assessment.",
  premium: null,
  submitted_at: "2026-11-21T08:00:00Z",
  expires_at: "2026-12-21T08:00:00Z",
  created_at: "2026-11-21T08:00:00Z",
  updated_at: "2026-11-21T08:00:00Z",
};

describe("DynamicQuotationDetail", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    vi.mocked(useMutation).mockReturnValue({ mutate: vi.fn(), isPending: false });
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => ({
      isLoading: false,
      isError: false,
      data: queryKey[0] === "dynamic-quotation" ? quotation : [],
    }));
  });

  it("shows the insurer assessment message without calculating or displaying a price", () => {
    render(<MemoryRouter><DynamicQuotationDetail /></MemoryRouter>);

    expect(screen.getByText("Quotation requires insurer assessment.")).toBeInTheDocument();
    expect(screen.getByText("Awaiting insurer outcome")).toBeInTheDocument();
    expect(screen.queryByText(/premium/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/\bKES\b|\bUSD\b|\$/)).not.toBeInTheDocument();
    expect(screen.queryByText(/ID-12345/)).not.toBeInTheDocument();
  });
});
