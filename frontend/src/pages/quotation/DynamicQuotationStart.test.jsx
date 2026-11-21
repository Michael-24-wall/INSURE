import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { navigate } = vi.hoisted(() => ({ navigate: vi.fn() }));

vi.mock("@tanstack/react-query", () => ({ useQuery: vi.fn(), useMutation: vi.fn() }));
vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
}));
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return { ...actual, useParams: () => ({ productId: "product-1" }), useNavigate: () => navigate };
});

import { useMutation, useQuery } from "@tanstack/react-query";
import api from "../../api/client";
import DynamicQuotationStart from "./DynamicQuotationStart";

const definition = {
  product: {
    id: "product-1",
    name: "Home Protect",
    code: "HOME-001",
    category: "property",
    insurer: "Alpha Insurer",
    target_customer_type: "individual",
  },
  questionnaire: {
    id: "schema-1",
    version: 2,
    definition: {
      groups: [
        {
          key: "main",
          label: "Main details",
          questions: [
            { key: "applicant_name", label: "Applicant name", type: "short_text", required: true },
            { key: "cover_type", label: "Cover type", type: "select", required: true, options: [{ value: "standard", label: "Standard" }, { value: "comprehensive", label: "Comprehensive" }] },
            { key: "sum_insured", label: "Sum insured", type: "number", required: true },
            { key: "id_number", label: "ID number", type: "short_text", required: true, sensitive: true },
          ],
        },
      ],
      consent: {
        purpose: "Sensitive data processing",
        text: "I consent to the processing of my sensitive information.",
        version: "v1",
        data_categories: ["identity", "health"],
      },
    },
  },
  quotation_availability: {
    requires_insurer_assessment: true,
    eligibility_rules_configured: false,
    message: "Quotation requires insurer assessment.",
  },
};

describe("DynamicQuotationStart", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.post.mockResolvedValue({ data: { id: "quote-1" } });
    vi.mocked(useQuery).mockReturnValue({ isLoading: false, isError: false, data: definition });
    vi.mocked(useMutation).mockImplementation((config) => ({ mutate: (payload) => config.mutationFn(payload), isPending: false }));
  });

  it("renders backend fields and submits answers, sensitive answers and consent separately", () => {
    render(<MemoryRouter><DynamicQuotationStart /></MemoryRouter>);

    expect(screen.getByText("Quotation requires insurer assessment.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Applicant name/i), { target: { value: "Asha Kamau" } });
    fireEvent.change(screen.getByLabelText(/Cover type/i), { target: { value: "comprehensive" } });
    fireEvent.change(screen.getByLabelText(/Sum insured/i), { target: { value: "450000.50" } });
    fireEvent.change(screen.getByLabelText(/ID number/i), { target: { value: "ID-12345" } });
    fireEvent.click(screen.getByRole("checkbox", { name: /I explicitly consent/i }));
    fireEvent.click(screen.getByRole("button", { name: /Submit quotation request/i }));

    expect(api.post).toHaveBeenCalledWith("/dynamic-quotation/quotations/", {
      product: "product-1",
      questionnaire_schema: "schema-1",
      answers: { applicant_name: "Asha Kamau", cover_type: "comprehensive", sum_insured: "450000.50" },
      sensitive_answers: { id_number: "ID-12345" },
      consent: {
        granted: true,
        purpose: "Sensitive data processing",
        text: "I consent to the processing of my sensitive information.",
        version: "v1",
        method: "explicit_checkbox",
        data_categories: ["identity", "health"],
      },
      customer_type: "individual",
    });
  });
});
