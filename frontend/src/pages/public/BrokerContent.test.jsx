import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({
  useQuery: vi.fn(),
  useMutation: vi.fn(() => ({ mutate: vi.fn(), isPending: false })),
  useQueryClient: vi.fn(() => ({ invalidateQueries: vi.fn() })),
}));

vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn(), delete: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  listData: (payload) => payload?.results ?? payload ?? [],
}));

vi.mock("../../context/AuthContext", () => ({
  useAuth: vi.fn(() => ({ isAuthenticated: false, user: null })),
}));

vi.mock("../../context/ToastContext", () => ({
  useToast: vi.fn(() => ({ push: vi.fn() })),
}));

import { useQuery } from "@tanstack/react-query";
import BrokerDirectory from "./BrokerDirectory";
import BrokerContentList from "./BrokerContentList";
import BrokerContentDetail from "./BrokerContentDetail";

const content = [
  {
    id: "c1",
    slug: "understanding-motor-cover",
    title: "Understanding motor cover",
    summary: "A plain-language guide to motor insurance.",
    content_type: "educational",
    publisher_id: "b1",
    publisher_name: "Acme Brokers",
    published_at: "2026-11-01T00:00:00Z",
  },
  {
    id: "c2",
    slug: "office-hours-update",
    title: "Office hours update",
    summary: "Holiday service hours announcement.",
    content_type: "announcement",
    publisher_id: "b1",
    publisher_name: "Acme Brokers",
    published_at: "2026-11-10T00:00:00Z",
  },
];

describe("public broker content", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders broker directory content from API responses", () => {
    vi.mocked(useQuery).mockReturnValue({ isLoading: false, isError: false, data: { results: content } });
    render(<MemoryRouter><BrokerDirectory /></MemoryRouter>);
    expect(screen.getByText("Broker directory and insights.")).toBeInTheDocument();
    expect(screen.getByText("Understanding motor cover")).toBeInTheDocument();
    expect(screen.getByText("Office hours update")).toBeInTheDocument();
    expect(screen.getAllByText("Acme Brokers").length).toBeGreaterThan(0);
  });

  it("renders educational content list from API responses", () => {
    vi.mocked(useQuery).mockReturnValue({ isLoading: false, isError: false, data: { results: [content[0]] } });
    render(<MemoryRouter><BrokerContentList contentType="educational" /></MemoryRouter>);
    expect(screen.getByText("Educational insurance content")).toBeInTheDocument();
    expect(screen.getByText("Understanding motor cover")).toBeInTheDocument();
  });

  it("renders broker content detail from API response", () => {
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => {
      if (queryKey[0] === "public-broker-content-detail") {
        return { isLoading: false, isError: false, data: { ...content[0], body: "Full article body." } };
      }
      return { isLoading: false, isError: false, data: { results: [] } };
    });
    render(
      <MemoryRouter initialEntries={["/marketplace/broker-content/understanding-motor-cover"]}>
        <Routes>
          <Route path="/marketplace/broker-content/:slug" element={<BrokerContentDetail />} />
        </Routes>
      </MemoryRouter>
    );
    expect(screen.getByText("Understanding motor cover")).toBeInTheDocument();
    expect(screen.getByText("Full article body.")).toBeInTheDocument();
    expect(screen.getByText("Sign in to save content, follow publishers, or send an enquiry.")).toBeInTheDocument();
  });
});
