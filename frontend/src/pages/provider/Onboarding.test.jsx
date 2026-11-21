import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({
  useQuery: vi.fn(),
  useMutation: vi.fn(),
  useQueryClient: vi.fn(),
}));

vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  listData: (payload) => payload?.results ?? payload ?? [],
}));

vi.mock("../../context/AuthContext", () => ({
  useAuth: () => ({
    user: {
      id: "user-1",
      role: "provider_admin",
      memberships: [{ organization_id: "org-1", role: "owner", permissions: ["onboarding"] }],
    },
  }),
}));

vi.mock("../../context/ToastContext", () => ({
  useToast: () => ({ push: vi.fn() }),
}));

vi.mock("../../components/FileDownload", () => ({
  default: ({ children, ...props }) => <a {...props}>{children}</a>,
}));

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import ProviderOnboarding from "./Onboarding";

const application = {
  id: "app-1",
  application_number: "APP-001",
  company_name: "Test Insurer",
  status: "approved",
  can_submit: false,
  progress: 100,
  submitted_at: "2026-11-01T00:00:00Z",
  reviewed_at: "2026-11-02T00:00:00Z",
  approved_at: "2026-11-03T00:00:00Z",
  interested_categories: [],
  documents: [
    {
      id: "doc-1",
      document_type: "ira_license",
      document_type_label: "Regulatory / IRA Licence",
      status: "replacement_required",
      status_label: "Replacement Required",
      created_at: "2026-11-01T00:00:00Z",
      download_url: "/download/doc-1",
      filename: " licence.pdf",
    },
  ],
};

describe("ProviderOnboarding document replacement", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    vi.mocked(useMutation).mockReturnValue({ mutate: vi.fn(), isPending: false });
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => {
      if (queryKey[0] === "insurer-application") return { isLoading: false, isError: false, data: application };
      if (queryKey[0] === "insurance-categories") return { isLoading: false, isError: false, data: [] };
      return { isLoading: false, isError: false, data: [] };
    });
  });

  it("offers replacement for a replacement-required document after approval", () => {
    render(
      <MemoryRouter>
        <ProviderOnboarding />
      </MemoryRouter>
    );

    expect(screen.getByText("Document replacement required")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Upload replacement" }));
    expect(screen.getByText("Upload replacement evidence")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancel replacement" })).toBeInTheDocument();
  });
});
