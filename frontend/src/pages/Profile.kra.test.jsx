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

describe("Profile KRA PIN verification", () => {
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

  it("posts the PIN to the Django endpoint and shows authorized details", async () => {
    api.post.mockResolvedValue({
      data: {
        status: "verified",
        response_code: "23000",
        message: "Valid PIN.",
        pin_status: "ACTIVE",
        taxpayer_name: "T. AN 052318TEST NA NA",
        taxpayer_type: "Non Individual",
        transaction_id: "",
        verification_id: "verification-1",
      },
    });

    render(<Profile />);

    fireEvent.change(screen.getByLabelText("KRA PIN"), { target: { value: "P318295670X" } });
    fireEvent.click(screen.getByLabelText("Consent to KRA PIN check"));
    fireEvent.click(screen.getByRole("button", { name: "Verify PIN" }));

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith("/integrations/kra/verify-pin/", {
        kra_pin: "P318295670X",
        purpose: "kyc",
        consent: true,
      }),
    );
    expect(await screen.findByText("T. AN 052318TEST NA NA")).toBeInTheDocument();
    expect(screen.getByText("Non Individual")).toBeInTheDocument();
  });
});
