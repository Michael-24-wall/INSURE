import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../../context/ToastContext", () => ({
  useToast: vi.fn(() => ({ push: vi.fn() })),
}));

vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn() },
  getErrorMessage: (error) => error?.message || "Request failed",
}));

import api from "../../api/client";
import Register from "./Register";

function renderRegister() {
  return render(
    <MemoryRouter initialEntries={["/register?ref=REF-TEST123&insurer=insurer-1"]}>
      <Register />
    </MemoryRouter>
  );
}

describe("Register referral attribution", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows the referred broker and submits explicit attribution consent", async () => {
    vi.mocked(api.get).mockResolvedValue({
      data: {
        broker_name: "Brian Broker",
        insurer_name: "Attribution Insurer",
        label: "Campaign",
        expires_at: null,
      },
    });
    vi.mocked(api.post).mockResolvedValue({
      data: {
        user: { email: "buyer@example.com", full_name: "Buyer Example" },
        message: "Account created.",
        referral: { broker_name: "Brian Broker", insurer_name: "Attribution Insurer" },
      },
    });

    renderRegister();

    expect(await screen.findByText("Brian Broker referred you for Attribution Insurer.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^First name/), { target: { value: "Casey" } });
    fireEvent.change(screen.getByLabelText(/^Last name/), { target: { value: "Customer" } });
    fireEvent.change(screen.getByLabelText(/^Email address/), { target: { value: "buyer@example.com" } });
    fireEvent.change(screen.getByLabelText(/^Phone number/), { target: { value: "+254700000001" } });
    fireEvent.change(screen.getByLabelText(/^Password/), { target: { value: "StrongPass123!" } });
    fireEvent.click(screen.getByLabelText("Consent to broker attribution"));
    fireEvent.click(screen.getByLabelText("Platform terms"));
    fireEvent.click(screen.getByRole("button", { name: /Create customer account/i }));

    await waitFor(() => expect(api.post).toHaveBeenCalledTimes(1));
    expect(api.get).toHaveBeenCalledWith("/customer-attribution/public/referrals/REF-TEST123/", {
      params: { insurer: "insurer-1" },
    });
    expect(api.post).toHaveBeenCalledWith(
      "/auth/register/customer/",
      expect.objectContaining({
        referral_code: "REF-TEST123",
        insurer: "insurer-1",
        consent_to_referral_attribution: true,
      })
    );
  });

  it("does not block registration when the referral link is invalid", async () => {
    vi.mocked(api.get).mockRejectedValue(new Error("not found"));

    renderRegister();

    expect(await screen.findByText(/This referral link is invalid or no longer active/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Create customer account/i })).toBeInTheDocument();
    expect(screen.queryByLabelText("Consent to broker attribution")).not.toBeInTheDocument();
  });
});
