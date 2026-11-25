import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({
  useQuery: vi.fn(),
  useMutation: vi.fn(),
  useQueryClient: vi.fn(),
}));
vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  downloadFile: vi.fn(),
}));
vi.mock("../../context/AuthContext", () => ({ useAuth: vi.fn() }));
vi.mock("../../context/ToastContext", () => ({ useToast: () => ({ push: vi.fn() }) }));

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import ApplicationWorkflowDetail from "./ApplicationWorkflowDetail";

const schema = {
  code: "motor",
  label: "Motor Insurance",
  version: 1,
  sections: [
    {
      key: "applicant",
      label: "Applicant",
      fields: [{ key: "full_name", label: "Full legal name", type: "text", required: true }],
    },
  ],
  repeatable_groups: [],
  conditional_rules: [],
};

const schemasResponse = [schema];
const formResponse = {
  data: { full_name: "Jane Doe" },
  completeness: { complete: true, completed_fields: 1, required_fields: 1 },
};
const emptyFormResponse = { data: {}, completeness: {} };

const detail = {
  id: "wf-1",
  reference: "APP-001",
  status: "underwriting_review",
  category_code: "motor",
  category_profile_name: "Motor",
  application: { product_name: "Motor Cover", insurer_name: "Alpha Insurer" },
  underwriting_reference: "UW-001",
  assigned_to: null,
  broker: null,
  application_schema_version: 1,
  product_version_number: 1,
  readiness: { ready: false, blockers: [{ field: "form", reason: "Incomplete" }] },
  latest_decision: null,
  document_requirements: [],
  documents: [],
  events: [],
  notes: [],
  issuance_handoff: null,
};

function renderDetail() {
  return render(
    <MemoryRouter initialEntries={["/provider/application-workflows/wf-1"]}>
      <Routes>
        <Route path="/provider/application-workflows/:id" element={<ApplicationWorkflowDetail />} />
      </Routes>
    </MemoryRouter>,
  );
}

function renderCustomerDetail(status) {
  vi.mocked(useAuth).mockReturnValue({ user: { role: "customer" } });
  vi.mocked(useQuery).mockImplementation(({ queryKey }) => {
    if (queryKey[0] === "application-workflow") return { isLoading: false, isError: false, data: { ...detail, status } };
    if (queryKey[0] === "application-workflow-categories") return { isLoading: false, isError: false, data: schemasResponse };
    return { isLoading: false, isError: false, data: formResponse };
  });
  return render(
    <MemoryRouter initialEntries={["/app/application-workflows/wf-1"]}>
      <Routes>
        <Route path="/app/application-workflows/:id" element={<ApplicationWorkflowDetail />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("ApplicationWorkflowDetail", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal("requestAnimationFrame", (callback) => callback());
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => {
      if (queryKey[0] === "application-workflow") return { isLoading: false, isError: false, data: detail };
      if (queryKey[0] === "application-workflow-categories") return { isLoading: false, isError: false, data: schemasResponse };
      return { isLoading: false, isError: false, data: formResponse };
    });
    vi.mocked(useMutation).mockImplementation((config) => ({
      mutate: (variables) => config.mutationFn(variables),
      isPending: false,
    }));
    api.post.mockResolvedValue({ data: detail });
    api.patch.mockResolvedValue({ data: { data: {}, completeness: {} } });
    vi.mocked(useAuth).mockReturnValue({ user: { role: "provider_admin" } });
  });

  it("records an insurer decision without issuing a policy", () => {
    renderDetail();

    fireEvent.click(screen.getByRole("button", { name: "Record decision" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Outcome"), { target: { value: "declined" } });
    fireEvent.change(within(dialog).getByLabelText("Reason"), { target: { value: "Insufficient evidence" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Record decision" }));

    expect(api.post).toHaveBeenCalledWith("/applications/workflows/wf-1/decision/", {
      outcome: "declined",
      reason: "Insufficient evidence",
      notes: "",
      conditions: [],
    });
  });

  it("keeps issuance handoff unavailable while readiness has blockers", () => {
    const approvedDetail = { ...detail, status: "approved" };
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => {
      if (queryKey[0] === "application-workflow") return { isLoading: false, isError: false, data: approvedDetail };
      if (queryKey[0] === "application-workflow-categories") return { isLoading: false, isError: false, data: schemasResponse };
      return { isLoading: false, isError: false, data: emptyFormResponse };
    });
    renderDetail();

    expect(screen.getByRole("button", { name: /Prepare issuance handoff/i })).toBeDisabled();
    expect(api.post).not.toHaveBeenCalled();
  });

  it("issues a policy from a ready handoff with explicit cover dates", () => {
    const readyDetail = {
      ...detail,
      status: "ready_for_policy_issuance",
      readiness: { ready: true, blockers: [] },
      issuance_handoff: { status: "ready", external_reference: "" },
    };
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => {
      if (queryKey[0] === "application-workflow") return { isLoading: false, isError: false, data: readyDetail };
      if (queryKey[0] === "application-workflow-categories") return { isLoading: false, isError: false, data: schemasResponse };
      return { isLoading: false, isError: false, data: formResponse };
    });
    renderDetail();

    fireEvent.click(screen.getByRole("button", { name: "Issue policy" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText(/Start date/), { target: { value: "2026-01-01" } });
    fireEvent.change(within(dialog).getByLabelText(/End date/), { target: { value: "2026-12-31" } });
    fireEvent.change(within(dialog).getByLabelText(/Provider reference/), { target: { value: "INS-9" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Issue policy" }));

    expect(api.post).toHaveBeenCalledWith("/applications/workflows/wf-1/issue-policy/", {
      start_date: "2026-01-01",
      end_date: "2026-12-31",
      provider_reference: "INS-9",
    });
  });

  it("shows customer withdrawal only at backend-authorised stages", () => {
    renderCustomerDetail("submitted");
    expect(screen.getByRole("button", { name: "Withdraw" })).toBeTruthy();
  });

  it("hides customer withdrawal when backend would reject the direct API request", () => {
    renderCustomerDetail("underwriting_review");
    expect(screen.queryByRole("button", { name: "Withdraw" })).toBeNull();
    expect(api.post).not.toHaveBeenCalled();
  });
});
