import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({
  useQuery: vi.fn(),
  useMutation: vi.fn(),
  useQueryClient: vi.fn(),
}));

vi.mock("../api/client", () => ({
  default: { get: vi.fn(), patch: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  listData: (payload) => payload?.results ?? payload ?? [],
}));

vi.mock("../context/ToastContext", () => ({
  useToast: vi.fn(() => ({ push: vi.fn() })),
}));

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../api/client";
import NotificationSettings from "./NotificationSettings";

describe("NotificationSettings", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    api.patch.mockResolvedValue({ data: {} });
  });

  it("applies defaults and saves preference updates", async () => {
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => {
      if (queryKey[0] === "notification-preferences") return { isLoading: false, isError: false, data: { email_enabled: false } };
      if (queryKey[0] === "notification-deliveries") return { isLoading: false, isError: false, data: { results: [{ id: "d1", title: "Policy issued", channel: "email", status: "sent", created_at: "2026-11-01T00:00:00Z" }] } };
      return { isLoading: false, isError: false, data: {} };
    });
    vi.mocked(useMutation).mockImplementation((config) => ({ mutate: () => config.mutationFn(), isPending: false }));

    render(<NotificationSettings />);

    expect(screen.getByLabelText("Email notifications")).not.toBeChecked();
    expect(screen.getByLabelText("SMS notifications")).not.toBeChecked();
    expect(screen.getByLabelText("In-app notifications")).toBeChecked();
    expect(screen.getByText("Policy issued")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("SMS notifications"));
    fireEvent.click(screen.getByRole("button", { name: "Save preferences" }));

    await waitFor(() => expect(api.patch).toHaveBeenCalledWith("/notifications/preferences/", {
      email_enabled: false,
      sms_enabled: true,
      in_app_enabled: true,
      marketing_enabled: false,
    }));
  });
});
