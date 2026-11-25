import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn() },
  getErrorMessage: (error) => error?.message || "Request failed",
}));

import api from "../../api/client";
import VerifyEmail from "./VerifyEmail";

function renderVerifyEmail(initialEntry = "/verify-email") {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <VerifyEmail />
    </MemoryRouter>
  );
}

describe("VerifyEmail OTP", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("verifies a token link automatically", async () => {
    vi.mocked(api.post).mockResolvedValueOnce({ data: { detail: "Email verified successfully." } });

    renderVerifyEmail("/verify-email?token=token-123");

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/auth/verify-email/", { token: "token-123" }));
    expect(await screen.findByText("Email verified")).toBeInTheDocument();
  });

  it("shows a safe recovery hint when an OTP is invalid", async () => {
    vi.mocked(api.post).mockRejectedValueOnce(new Error("Invalid or expired verification code."));

    renderVerifyEmail();

    fireEvent.change(screen.getByLabelText("Email address"), { target: { value: "buyer@example.com" } });
    fireEvent.change(screen.getByLabelText("6-digit verification code"), { target: { value: "000000" } });
    fireEvent.click(screen.getByRole("button", { name: "Verify email" }));

    expect(await screen.findByText("Invalid or expired verification code.")).toBeInTheDocument();
    expect(
      screen.getByText(/The code may be invalid, expired, already used, or replaced by a newer code/i)
    ).toBeInTheDocument();
  });

  it("resends a fresh OTP and clears the previous code", async () => {
    vi.mocked(api.post).mockResolvedValueOnce({
      data: { detail: "If this email address needs verification, a new code has been sent." },
    });

    renderVerifyEmail();

    fireEvent.change(screen.getByLabelText("Email address"), { target: { value: "buyer@example.com" } });
    fireEvent.change(screen.getByLabelText("6-digit verification code"), { target: { value: "482913" } });
    fireEvent.click(screen.getByRole("button", { name: "Resend code" }));

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith("/auth/verify-email/resend/", { email: "buyer@example.com" })
    );
    await waitFor(() => expect(screen.getByLabelText("6-digit verification code").value).toBe(""));
    expect(await screen.findByText("A new code has been sent. The previous code no longer works.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Resend available in 60s/ })).toBeDisabled();
  });
});
