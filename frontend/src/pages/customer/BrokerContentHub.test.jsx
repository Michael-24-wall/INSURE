import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({
  useQuery: vi.fn(),
  useMutation: vi.fn(),
  useQueryClient: vi.fn(),
}));

vi.mock("../../api/client", () => ({
  default: { get: vi.fn(), post: vi.fn(), delete: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  listData: (payload) => payload?.results ?? payload ?? [],
}));

vi.mock("../../context/ToastContext", () => ({
  useToast: vi.fn(() => ({ push: vi.fn() })),
}));

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "../../api/client";
import BrokerContentHub from "./BrokerContentHub";

describe("BrokerContentHub", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQueryClient).mockReturnValue({ invalidateQueries: vi.fn() });
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => {
      if (queryKey[0] === "broker-content-saved") return { isLoading: false, isError: false, data: { results: [{ id: "s1", content: "c1", content_title: "Motor guide", content_slug: "motor-guide", publisher_name: "Acme Brokers" }] } };
      if (queryKey[0] === "broker-content-follows") return { isLoading: false, isError: false, data: { results: [{ id: "f1", publisher: "b1", publisher_name: "Acme Brokers" }] } };
      if (queryKey[0] === "broker-content-enquiries") return { isLoading: false, isError: false, data: { results: [] } };
      return { isLoading: false, isError: false, data: { results: [] } };
    });
  });

  it("validates enquiry form before API call", async () => {
    const mutate = vi.fn();
    vi.mocked(useMutation).mockReturnValue({ mutate, isPending: false });
    render(<MemoryRouter><BrokerContentHub /></MemoryRouter>);

    fireEvent.click(screen.getByRole("button", { name: "New enquiry" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Send enquiry" }).slice(-1)[0]);
    expect(await screen.findByText("Select a publisher.")).toBeInTheDocument();
    expect(mutate).not.toHaveBeenCalled();
  });

  it("submits save/follow/enquiry actions through API endpoints", async () => {
    const mutations = [];
    vi.mocked(useMutation).mockImplementation((config) => {
      const fn = vi.fn((vars) => config.mutationFn(vars));
      mutations.push({ config, mutate: fn });
      return { mutate: fn, isPending: false };
    });
    api.delete.mockResolvedValue({});
    api.post.mockResolvedValue({ data: { id: "e1" } });

    render(<MemoryRouter><BrokerContentHub /></MemoryRouter>);

    fireEvent.click(screen.getByRole("button", { name: "Remove" }));
    fireEvent.click(screen.getByRole("button", { name: "Unfollow" }));
    fireEvent.click(screen.getByRole("button", { name: "New enquiry" }));
    fireEvent.change(screen.getByLabelText(/^Publisher/), { target: { value: "b1" } });
    fireEvent.change(screen.getByLabelText(/^Subject/), { target: { value: "Need help" } });
    fireEvent.change(screen.getByLabelText(/^Message/), { target: { value: "Please advise" } });
    fireEvent.click(screen.getAllByRole("button", { name: "Send enquiry" }).slice(-1)[0]);

    await waitFor(() => expect(api.delete).toHaveBeenCalledWith("/broker-content/saved/s1/"));
    expect(api.delete).toHaveBeenCalledWith("/broker-content/follows/f1/");
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/broker-content/enquiries/", {
      publisher: "b1",
      subject: "Need help",
      message: "Please advise",
    }));
    expect(mutations.length).toBeGreaterThanOrEqual(3);
  });
});
