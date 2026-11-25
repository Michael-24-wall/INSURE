import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({
  useQuery: vi.fn(),
  useMutation: vi.fn(() => ({ mutate: vi.fn(), isPending: false })),
  useQueryClient: vi.fn(() => ({ invalidateQueries: vi.fn() })),
}));

vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  listData: (payload) => payload?.results ?? payload ?? [],
}));

vi.mock("../../context/AuthContext", () => ({
  useAuth: vi.fn(() => ({ user: { memberships: [{ organization_id: "org-1" }] } })),
}));

vi.mock("../../context/ToastContext", () => ({
  useToast: vi.fn(() => ({ push: vi.fn() })),
}));

import { useQuery } from "@tanstack/react-query";
import PaymentSettings from "./PaymentSettings";

describe("PaymentSettings", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders secret-free payment settings state", () => {
    vi.mocked(useQuery).mockReturnValue({
      isLoading: false,
      isError: false,
      data: {
        results: [
          {
            id: "ps1",
            insurer_name: "Acme Insurance",
            method_type: "bank_transfer",
            account_name: "Acme Premium Account",
            account_reference_masked: "••••1234",
            verification_status: "verified",
            is_active: true,
            instructions: "Use your policy number as reference.",
          },
        ],
      },
    });

    render(<PaymentSettings />);

    expect(screen.getByText("Direct payment settings")).toBeInTheDocument();
    expect(screen.getByText("Acme Premium Account")).toBeInTheDocument();
    expect(screen.getByText("Hidden")).toBeInTheDocument();
    expect(screen.queryByText("123456789")).not.toBeInTheDocument();
    expect(screen.queryByText("secret")).not.toBeInTheDocument();
    expect(screen.queryByText(/api_key/i)).not.toBeInTheDocument();
  });
});
