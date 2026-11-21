import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({ useQuery: vi.fn() }));
vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  listData: (payload) => payload?.results ?? payload ?? [],
}));
vi.mock("../../context/AuthContext", () => ({ useAuth: vi.fn() }));

import { useQuery } from "@tanstack/react-query";
import { useAuth } from "../../context/AuthContext";
import UnderwritingQueue from "./UnderwritingQueue";

const assessment = {
  id: "case-1",
  reference: "UW-001",
  application_reference: "DA-001",
  product_name: "Home Protect",
  insurer_name: "Alpha Insurer",
  category_code: "property",
  status: "underwriting_review",
  decision: null,
  created_at: "2026-11-21T08:00:00Z",
  updated_at: "2026-11-21T10:00:00Z",
};

describe("UnderwritingQueue", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useAuth).mockReturnValue({ user: { role: "provider_admin" } });
    vi.mocked(useQuery).mockReturnValue({ isLoading: false, isError: false, data: [assessment], refetch: vi.fn() });
  });

  it("renders accessible cases with role-specific links", () => {
    render(<MemoryRouter><UnderwritingQueue /></MemoryRouter>);

    expect(screen.getByText("UW-001")).toBeTruthy();
    expect(screen.getByText("Home Protect")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Open case" }).getAttribute("href")).toBe("/provider/underwriting/case-1");
  });
});
