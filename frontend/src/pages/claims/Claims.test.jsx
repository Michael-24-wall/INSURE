import { fireEvent, render, screen, within } from "@testing-library/react";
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
  pageCount: (payload) => payload?.count || 0,
}));
vi.mock("../../context/AuthContext", () => ({ useAuth: vi.fn() }));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ push: vi.fn() }) }));

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import Claims from "./Claims";

const customer = { id: "customer-1", role: "customer" };

function renderClaims() {
  return render(
    <MemoryRouter>
      <Claims />
    </MemoryRouter>
  );
}

describe("Claims", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => {
      if (queryKey[0] === "policies") return { isLoading: false, isError: false, data: { results: [] }, refetch: vi.fn() };
      if (queryKey[0] === "multiline-policies") return { isLoading: false, isError: false, data: { results: [{ id: "mlp-1", policy_number: "ML-001", category_code: "property", insurer_name: "Alpha" }] }, refetch: vi.fn() };
      return { isLoading: false, isError: false, data: { count: 0, results: [] }, refetch: vi.fn() };
    });
    vi.mocked(useMutation).mockImplementation((config) => ({
      mutate: (variables) => config.mutationFn(variables),
      isPending: false,
    }));
    api.post.mockResolvedValue({ data: { id: "claim-1" } });
    vi.mocked(useAuth).mockReturnValue({ user: customer });
  });

  it("submits a multiline claim with exactly one policy subject", () => {
    renderClaims();

    fireEvent.click(screen.getAllByRole("button", { name: "Submit a claim" })[0]);
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText(/^Coverage/), { target: { value: "multiline" } });
    fireEvent.change(within(dialog).getByLabelText(/^Multiline policy/), { target: { value: "mlp-1" } });
    fireEvent.change(within(dialog).getByLabelText(/^Amount claimed/), { target: { value: "250000" } });
    fireEvent.change(within(dialog).getByLabelText(/^Location/), { target: { value: "Westlands" } });
    fireEvent.change(within(dialog).getByLabelText(/^What happened/), { target: { value: "Covered loss." } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Submit claim" }));

    expect(api.post).toHaveBeenCalledWith("/claims/", expect.objectContaining({
      multiline_policy: "mlp-1",
      claim_type: "incident",
      amount_claimed: 250000,
    }));
    const payload = api.post.mock.calls[0][1];
    expect(payload).not.toHaveProperty("policy");
    expect(payload).not.toHaveProperty("subject_kind");
  });
});
