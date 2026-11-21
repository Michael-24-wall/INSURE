import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-query", () => ({
  useQuery: vi.fn(),
  useMutation: vi.fn(),
  useQueryClient: vi.fn(),
}));

vi.mock("../../api/client", () => ({
  default: { get: vi.fn() },
  getErrorMessage: (error) => error?.message || "Something went wrong.",
  downloadFile: vi.fn(async () => {}),
}));

vi.mock("../../context/AuthContext", () => ({
  useAuth: () => ({
    user: {
      role: "provider_admin",
      memberships: [{ permissions: ["analytics"] }],
    },
  }),
}));

vi.mock("recharts", () => {
  const chart = ({ children }) => <div data-testid="chart">{children}</div>;
  const empty = () => null;
  return {
    Bar: empty,
    BarChart: chart,
    CartesianGrid: empty,
    Cell: empty,
    Legend: empty,
    Line: empty,
    LineChart: chart,
    Pie: empty,
    PieChart: chart,
    ResponsiveContainer: chart,
    Tooltip: empty,
    XAxis: empty,
    YAxis: empty,
  };
});

import { useQuery } from "@tanstack/react-query";
import { downloadFile } from "../../api/client";
import EnterpriseDashboard from "./EnterpriseDashboard";
import ReportCenter from "./ReportCenter";

const dashboardPayload = {
  meta: { insurer: "Test Insurer" },
  kpis: [
    {
      key: "applications_total",
      label: "Total applications",
      value: 12,
      definition: "Applications created in the selected range.",
    },
  ],
  charts: [
    {
      key: "application_trend",
      label: "Application trend",
      type: "line",
      data: [{ label: "Jan", count: 12 }],
    },
  ],
  tables: [
    {
      key: "status_distribution",
      label: "Status distribution",
      columns: ["status", "count"],
      rows: [{ status: "submitted", count: 12 }],
    },
  ],
};

const reportPayload = {
  report_type: "applications",
  label: "Applications",
  description: "Application volume and current workflow status.",
  meta: { start: null, end: null },
  columns: ["status", "count"],
  rows: [{ status: "submitted", count: 12 }],
  kpis: [],
  charts: [],
  definitions: {
    applications_total: {
      label: "Total applications",
      source: "insurance.Application",
      calculation: "Count of applications.",
    },
  },
};

describe("Phase 5 analytics pages", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useQuery).mockImplementation(({ queryKey }) => {
      if (queryKey[0] === "phase5-dashboard") {
        return { isLoading: false, isError: false, data: dashboardPayload, refetch: vi.fn() };
      }
      if (queryKey[0] === "phase5-reports") {
        return {
          isLoading: false,
          isError: false,
          data: [
            {
              report_type: "marketplace_performance",
              label: "Marketplace performance",
              description: "Platform marketplace and moderation activity.",
              metrics: [],
            },
            {
              report_type: "applications",
              label: "Applications",
              description: "Application volume and current workflow status.",
              metrics: [],
            },
          ],
        };
      }
      if (queryKey[0] === "phase5-report") {
        return { isLoading: false, isError: false, data: reportPayload };
      }
      return { isLoading: false, isError: false, data: [] };
    });
  });

  it("renders live dashboard KPIs, charts and tables", () => {
    render(<EnterpriseDashboard dashboardType="executive" title="Executive analytics" description="Live insurer intelligence." />);
    expect(screen.getByRole("heading", { name: "Executive analytics" })).toBeInTheDocument();
    expect(screen.getByText("Total applications")).toBeInTheDocument();
    expect(screen.getByText("Status distribution")).toBeInTheDocument();
    expect(screen.getByText("submitted")).toBeInTheDocument();
  });

  it("filters report choices and exports the selected report", async () => {
    render(<ReportCenter />);
    expect(screen.getByRole("heading", { name: "Report center" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Applications" })).toBeInTheDocument();
    expect(screen.queryByText("Marketplace performance")).not.toBeInTheDocument();
    expect(screen.getByText("Metric definitions")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Export" }));
    await waitFor(() => {
      expect(downloadFile).toHaveBeenCalledWith(
        "/analytics/v2/reports/applications/export/?export_format=csv",
        "applications-report.csv"
      );
    });
  });
});
