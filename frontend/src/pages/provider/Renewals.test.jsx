import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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
  useToast: vi.fn(() => ({ push: vi.fn() })),
}));

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../api/client";
import Renewals from "./Renewals";

const row = {
  id: "r1",
  case_number: "REN-001",
  customer_name: "Jane Customer",
  insurer_name: "Acme Insurance",
  policy_number: "POL-100",
  status: "open",
  renewal_date: "2026-12-01T00:00:00Z",
};

describe("Renewals", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    vi.mocked(useQuery).mockReturnValue({ isLoading: false, isError: false, data: { results: [row] } });
    api.post.mockResolvedValue({ data: { ok: true } });
  });

  it("renders renewal queue and submits status actions", async () => {
    vi.mocked(useMutation).mockImplementation((config) => ({
      mutate: (vars) => config.mutationFn(vars),
      isPending: false,
    }));

    render(<Renewals />);
    expect(screen.getByText("Renewal queue")).toBeInTheDocument();
    expect(screen.getByText("REN-001")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Contact" }));
    fireEvent.change(screen.getByLabelText(/^Note/), { target: { value: "Called customer" } });
    fireEvent.click(screen.getByRole("button", { name: "Submit" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/renewal-cases/r1/contact/", { note: "Called customer" }));
  });
});
