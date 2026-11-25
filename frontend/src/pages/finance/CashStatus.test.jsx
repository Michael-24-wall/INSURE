import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({ useQuery: vi.fn() }));
vi.mock("../../api/client", () => ({
  default: { get: vi.fn() },
  listData: (payload) => payload?.results ?? payload ?? [],
}));
vi.mock("../../context/AuthContext", () => ({ useAuth: vi.fn() }));

import { useQuery } from "@tanstack/react-query";
import { useAuth } from "../../context/AuthContext";
import CashStatus from "./CashStatus";

const summary = {
  accounting_notice: "Cash status only. Verified payments are collections, not recognized income.",
  scope: "insurer",
  policy_count: 2,
  cash_matched: 1,
  amount_mismatch: 1,
  cash_net_total: "1500.00",
};
const rows = [{
  id: "row-1",
  policy_number: "POL-1",
  policy_kind: "multiline",
  category_code: "property",
  insurer_name: "Alpha Insurer",
  customer_name: "Jane Doe",
  premium_due: "1000.00",
  currency: "KES",
  cash_net: "1000.00",
  receipt_number: "RCP-1",
  verified_at: "2026-11-22T08:00:00Z",
  status: "cash_matched",
}];
const configuration = {
  currency_config_count: 1,
  platform_fee_count: 2,
  exchange_rate_count: 3,
};

function renderPage() {
  vi.mocked(useQuery).mockImplementation(({ queryKey }) => ({
    isLoading: false,
    isError: false,
    data: queryKey[0] === "phase7-cash-summary" ? summary
      : queryKey[0] === "phase7-cash-status" ? rows
        : configuration,
    refetch: vi.fn(),
  }));
  return render(<CashStatus />);
}

describe("CashStatus", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useAuth).mockReturnValue({ user: { role: "admin" } });
  });

  it("renders cash-only finance status without accounting recognition claims", () => {
    renderPage();
    expect(screen.getByRole("heading", { name: "Cash status", level: 2 })).toBeTruthy();
    expect(screen.getByText("Premium cash status")).toBeTruthy();
    expect(screen.getByText("POL-1")).toBeTruthy();
    expect(screen.getAllByText("Cash matched").length).toBeGreaterThan(0);
    expect(screen.getByText("Configuration status")).toBeTruthy();
    expect(useQuery).toHaveBeenCalledWith(expect.objectContaining({ queryKey: ["phase7-cash-status"] }));
  });

  it("hides configuration status from non-admin users", () => {
    vi.mocked(useAuth).mockReturnValue({ user: { role: "customer" } });
    renderPage();
    expect(screen.queryByText("Configuration status")).toBeNull();
    expect(useQuery).toHaveBeenCalledWith(expect.objectContaining({ enabled: false }));
  });
});
