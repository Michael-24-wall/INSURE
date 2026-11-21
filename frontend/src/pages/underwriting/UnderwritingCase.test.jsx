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
import UnderwritingCase from "./UnderwritingCase";

const assessment = {
  id: "case-1",
  reference: "UW-001",
  application_reference: "DA-001",
  product_name: "Home Protect",
  insurer_name: "Alpha Insurer",
  category_code: "property",
  quotation: "quote-1",
  status: "underwriting_review",
  decision: null,
  created_at: "2026-11-21T08:00:00Z",
  updated_at: "2026-11-21T10:00:00Z",
  expires_at: null,
  customer_summary: "Your underwriting review is in progress.",
  assessment_summary: "Advisory review summary.",
  recommendation: "refer",
  sensitive_answer_count: 1,
  events: [],
  conditions: [],
  document_requirements: [{
    id: "req-1",
    label: "Identity document",
    document_type: "identity_document",
    instructions: "Upload a government-issued identity document.",
    status: "requested",
    required: true,
    sensitivity: "standard",
    due_at: null,
    submitted_file_name: null,
    reviewer_note: null,
  }],
};

const documents = [{
  id: "doc-1",
  document_type: "identity_document",
  original_name: "identity.pdf",
  created_at: "2026-11-21T08:30:00Z",
}];

function renderCase() {
  return render(
    <MemoryRouter initialEntries={["/provider/underwriting/case-1"]}>
      <Routes>
        <Route path="/provider/underwriting/:id" element={<UnderwritingCase />} />
      </Routes>
    </MemoryRouter>
  );
}

describe("UnderwritingCase", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal("requestAnimationFrame", (callback) => callback());
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => ({
      isLoading: false,
      isError: false,
      data: queryKey[0] === "dynamic-quotation-documents" ? documents : assessment,
      refetch: vi.fn(),
    }));
    vi.mocked(useMutation).mockImplementation((config) => ({
      mutate: (variables) => config.mutationFn(variables),
      isPending: false,
    }));
    api.post.mockResolvedValue({ data: assessment });
    vi.mocked(useAuth).mockReturnValue({ user: { role: "provider_admin" } });
  });

  it("records an insurer decision without client-side rule evaluation", () => {
    renderCase();

    fireEvent.click(screen.getByRole("button", { name: "Record decision" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText(/Outcome/i), { target: { value: "declined" } });
    fireEvent.change(within(dialog).getByLabelText(/^Reason$/i), { target: { value: "Insufficient supporting evidence" } });
    fireEvent.submit(document.getElementById("underwriting-decision-form"));

    expect(api.post).toHaveBeenCalledWith("/underwriting/assessments/case-1/decide/", {
      outcome: "declined",
      reason: "Insufficient supporting evidence",
      notes: "",
      conditions: [],
    });
  });

  it("lets a customer submit a requested document by document id", () => {
    vi.mocked(useAuth).mockReturnValue({ user: { role: "customer" } });
    renderCase();

    fireEvent.click(screen.getByRole("button", { name: "Submit document" }));

    expect(api.post).toHaveBeenCalledWith("/underwriting/document-requirements/req-1/submit/", { document: "doc-1" });
  });
});
