import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({
  useQuery: vi.fn(),
  useMutation: vi.fn(),
  useQueryClient: vi.fn(),
}));

vi.mock("react-router-dom", () => ({
  useNavigate: vi.fn(() => vi.fn()),
}));

vi.mock("../api/client", () => ({
  default: { get: vi.fn(), patch: vi.fn(), post: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
}));

vi.mock("../context/AuthContext", () => ({
  useAuth: vi.fn(),
}));

vi.mock("../context/ToastContext", () => ({
  useToast: vi.fn(() => ({ push: vi.fn() })),
}));

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../api/client";
import { useAuth } from "../context/AuthContext";
import Profile from "./Profile";

const customer = {
  id: "customer-1",
  email: "customer@example.com",
  first_name: "Test",
  last_name: "Customer",
  full_name: "Test Customer",
  phone: "+254700000000",
  role: "customer",
  email_verified: true,
  is_active: true,
  totp_enabled: false,
  created_at: "2026-11-01T00:00:00Z",
  memberships: [],
  customer_profile: {
    national_id: "",
    date_of_birth: null,
    address: "",
    city: "",
    county: "",
    kyc_status: "unverified",
    kyc_notes: "",
  },
};

describe("Profile KRA PIN lookup by ID", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    vi.mocked(useAuth).mockReturnValue({ user: customer, setUser: vi.fn(), logout: vi.fn() });
    vi.mocked(useQuery).mockReturnValue({ isLoading: false, isError: false, data: customer });
    vi.mocked(useMutation).mockImplementation((config) => ({
      mutate: async (...args) => {
        try {
          const data = await config.mutationFn(...args);
          await config.onSuccess?.(data, ...args);
        } catch (error) {
          await config.onError?.(error, ...args);
        }
      },
      isPending: false,
    }));
    api.get.mockResolvedValue({ data: customer });
  });

  it("posts documented ID fields and shows authorized details only after success", async () => {
    api.post.mockResolvedValue({
      data: {
        status: "verified",
        response_code: "",
        message: "Taxpayer identity verified.",
        taxpayer_pin: "A000000000I",
        taxpayer_name: "YAMAS12 TEST OMINI01",
        taxpayer_type: "COMP",
        request_id: "",
        verification_id: "lookup-1",
      },
    });

    render(<Profile />);

    fireEvent.change(screen.getByLabelText("Taxpayer type"), { target: { value: "COMP" } });
    fireEvent.change(screen.getByLabelText("Taxpayer ID"), { target: { value: "0000200S4304" } });
    fireEvent.click(screen.getByLabelText("Consent to KRA PIN lookup by ID"));
    fireEvent.click(screen.getByRole("button", { name: "Look up PIN" }));

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith("/integrations/kra/lookup-pin-by-id/", {
        taxpayer_type: "COMP",
        taxpayer_id: "0000200S4304",
        purpose: "kyc",
        consent: true,
      }),
    );
    expect(await screen.findByText("A000000000I")).toBeInTheDocument();
    expect(screen.getByText("YAMAS12 TEST OMINI01")).toBeInTheDocument();
  });
});
