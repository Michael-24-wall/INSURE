import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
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
vi.mock("../../context/AuthContext", () => ({ useAuth: vi.fn() }));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ push: vi.fn() }) }));

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import MultilineAssessmentDetail from "./MultilineAssessmentDetail";

const assessment = {
  id: "assessment-1",
  assessment_number: "MLA-001",
  claim: "claim-1",
  multiline_policy: "mlp-1",
  category_code: "property",
  insurer_name: "Alpha Insurer",
  subject_summary: { label: "Home Protect", category_code: "property" },
  inspector: "inspector-1",
  inspector_name: "Field Inspector",
  requested_by: "officer-1",
  requested_by_name: "Claims Officer",
  status: "scheduled",
  scheduled_at: "2026-11-23T09:00:00Z",
  location: "Nairobi",
  notes: "",
  findings: {},
  report_summary: "",
  recommendation: null,
  report_download_url: null,
  report_filename: null,
  created_at: "2026-11-22T08:00:00Z",
  updated_at: "2026-11-22T08:00:00Z",
};

function renderDetail() {
  return render(
    <MemoryRouter initialEntries={["/inspector/multiline-assessments/assessment-1"]}>
      <Routes>
        <Route path="/inspector/multiline-assessments/:id" element={<MultilineAssessmentDetail />} />
      </Routes>
    </MemoryRouter>
  );
}

describe("MultilineAssessmentDetail", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => ({
      isLoading: false,
      isError: false,
      data: queryKey[0] === "multiline-assessment" ? assessment : { results: [] },
      refetch: vi.fn(),
    }));
    vi.mocked(useMutation).mockImplementation((config) => ({
      mutate: (variables) => config.mutationFn(variables),
      isPending: false,
    }));
    api.post.mockResolvedValue({ data: assessment });
    vi.mocked(useAuth).mockReturnValue({ user: { id: "inspector-1", role: "inspector", memberships: [] } });
  });

  it("submits category-neutral findings and recommendation on completion", () => {
    renderDetail();

    fireEvent.click(screen.getByRole("button", { name: "Complete" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText(/^Report summary/), { target: { value: "Loss verified." } });
    fireEvent.change(within(dialog).getByLabelText(/^Findings/), { target: { value: '{"amount_supported":true}' } });
    fireEvent.change(within(dialog).getByLabelText(/^Recommendation/), { target: { value: "approve" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Complete assessment" }));

    const [url, body] = api.post.mock.calls[0];
    expect(url).toBe("/inspections/multiline-assessments/assessment-1/complete/");
    expect(body).toBeInstanceOf(FormData);
    expect(body.get("report_summary")).toBe("Loss verified.");
    expect(JSON.parse(body.get("findings"))).toEqual({ amount_supported: true });
    expect(body.get("recommendation")).toBe("approve");
  });
});
