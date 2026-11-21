import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({
  useQuery: vi.fn(),
  useMutation: vi.fn(),
  useQueryClient: vi.fn(),
}));

vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  listData: (payload) => payload?.results ?? payload ?? [],
}));

vi.mock("../../context/AuthContext", () => ({
  useAuth: () => ({
    user: {
      role: "provider_admin",
      memberships: [
        {
          organization_id: "org-1",
          organization_name: "Test Insurer",
          role: "owner",
          permissions: ["workforce", "finance"],
        },
      ],
    },
    refresh: vi.fn(async () => ({})),
  }),
}));

vi.mock("../../context/ToastContext", () => ({
  useToast: () => ({ push: vi.fn() }),
}));

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Workforce from "./Workforce";

describe("Provider workforce", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    vi.mocked(useMutation).mockReturnValue({ mutate: vi.fn(), isPending: false });
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => {
      const key = queryKey[1];
      if (key === "summary") {
        return {
          isLoading: false,
          isError: false,
          data: {
            can_manage: true,
            role: "owner",
            permissions: ["workforce"],
            counts: { employees: 1, pending_invitations: 1, departments: 1, suspended: 0 },
          },
        };
      }
      if (key === "employees") {
        return {
          isLoading: false,
          data: [
            {
              id: "member-1",
              user_email: "employee@example.com",
              user_name: "Example Employee",
              role: "finance_officer",
              status: "active",
              department_name: "Finance",
              created_at: "2026-11-01T00:00:00Z",
            },
          ],
        };
      }
      return { isLoading: false, data: [] };
    });
  });

  it("renders workforce metrics and role-aware employee controls", () => {
    render(<Workforce />);
    expect(screen.getByRole("heading", { name: "Workforce & permissions" })).toBeInTheDocument();
    expect(screen.getByText("Active employees")).toBeInTheDocument();
    expect(screen.getByText("employee@example.com")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Invite employee" })).toBeInTheDocument();
  });

  it("opens the invitation form for authorised managers", () => {
    render(<Workforce />);
    fireEvent.click(screen.getByRole("button", { name: "Invite employee" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toBeInTheDocument();
    expect(dialog.querySelector("h2")?.textContent).toBe("Invite an employee");
    expect(screen.getByText("The invitation link is single-use and expires automatically. Access starts only after acceptance.")).toBeInTheDocument();
  });
});
