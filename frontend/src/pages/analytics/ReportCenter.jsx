import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Gauge } from "lucide-react";
import api, { downloadFile, getErrorMessage } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { Alert, Button, PageLoader, SectionTitle, Select, Stat } from "../../components/ui";
import {
  AnalyticsFilters,
  PhaseChart,
  PhaseTable,
  buildAnalyticsParams,
  displayValue,
  friendly,
} from "./EnterpriseDashboard";

const REPORT_PERMISSIONS = {
  customer_acquisition: ["analytics"],
  applications: ["analytics"],
  policy_issuance: ["analytics"],
  broker_performance: ["brokers"],
  employee_productivity: ["analytics", "applications"],
  product_performance: ["products", "analytics"],
  claims_operations: ["claims"],
  payment_activity: ["finance"],
  marketplace_performance: [],
};

function allowedReportTypes(user) {
  if (["admin", "super_admin"].includes(user?.role)) return null;
  if (user?.role === "broker") return ["broker_performance"];
  const permissions = (user?.memberships || []).flatMap((membership) => membership.permissions || []);
  return Object.entries(REPORT_PERMISSIONS)
    .filter(([, required]) => required.length > 0 && required.some((permission) => permissions.includes(permission)))
    .map(([reportType]) => reportType);
}

export default function ReportCenter() {
  const { user } = useAuth();
  const allowed = useMemo(() => allowedReportTypes(user), [user]);
  const [reportType, setReportType] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [format, setFormat] = useState("csv");
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");
  const params = useMemo(() => buildAnalyticsParams(start, end), [start, end]);

  const definitions = useQuery({
    queryKey: ["phase5-reports"],
    queryFn: async () => (await api.get("/analytics/v2/reports/")).data,
  });

  const available = useMemo(() => {
    const rows = Array.isArray(definitions.data) ? definitions.data : [];
    return allowed ? rows.filter((row) => allowed.includes(row.report_type)) : rows;
  }, [allowed, definitions.data]);

  const activeType = available.some((row) => row.report_type === reportType) ? reportType : available[0]?.report_type || "";
  const report = useQuery({
    queryKey: ["phase5-report", activeType, params],
    queryFn: async () => (await api.get(`/analytics/v2/reports/${activeType}/`, { params })).data,
    enabled: Boolean(activeType),
  });

  if (definitions.isLoading) return <PageLoader />;
  if (definitions.isError) {
    return (
      <div className="surface p-5">
        <Alert title="Report definitions are unavailable">{getErrorMessage(definitions.error)}</Alert>
      </div>
    );
  }

  async function handleExport() {
    if (!activeType) return;
    setExportError("");
    setExporting(true);
    try {
      const query = new URLSearchParams(
        buildAnalyticsParams(start, end, { export_format: format })
      ).toString();
      await downloadFile(
        `/analytics/v2/reports/${activeType}/export/?${query}`,
        `${activeType}-report.${format}`
      );
    } catch (error) {
      setExportError(getErrorMessage(error));
    } finally {
      setExporting(false);
    }
  }

  const data = report.data || {};
  const definitionRows = Object.values(data.definitions || {}).map((definition) => ({
    metric: definition.label,
    source: definition.source,
    calculation: definition.calculation,
  }));

  return (
    <div>
      <div className="mb-6">
        <p className="eyebrow">Management intelligence</p>
        <h1 className="mt-2 font-display text-2xl font-bold text-ink-950">Report center</h1>
        <p className="mt-1 text-sm text-ink-500">Run and export reports from live operational records.</p>
      </div>

      {!available.length ? (
        <div className="surface p-5">
          <Alert title="No reports are available for this account">
            Ask an administrator to grant the permissions required for management reporting.
          </Alert>
        </div>
      ) : (
        <>
          <div className="surface mb-6 grid gap-4 p-4 sm:grid-cols-2">
            <Select
              label="Report"
              value={activeType}
              onChange={(event) => setReportType(event.target.value)}
              options={available.map((row) => ({ value: row.report_type, label: row.label }))}
            />
            <Select
              label="Export format"
              value={format}
              onChange={(event) => setFormat(event.target.value)}
              options={[
                { value: "csv", label: "CSV" },
                { value: "xlsx", label: "XLSX" },
                { value: "pdf", label: "PDF" },
              ]}
            />
          </div>

          <AnalyticsFilters start={start} end={end} onStart={setStart} onEnd={setEnd}>
            <Button variant="secondary" loading={exporting} onClick={handleExport}>Export</Button>
          </AnalyticsFilters>

          {exportError && <div className="mb-6"><Alert title="Export failed">{exportError}</Alert></div>}

          {report.isLoading ? (
            <PageLoader />
          ) : report.isError ? (
            <div className="surface p-5">
              <Alert title="This report could not be loaded">{getErrorMessage(report.error)}</Alert>
            </div>
          ) : (
            <>
              <div className="mb-6 flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
                <div>
                  <h2 className="font-display text-xl font-bold text-ink-950">{data.label || "Report"}</h2>
                  <p className="mt-1 text-sm text-ink-500">{data.description}</p>
                </div>
                <p className="text-xs text-ink-400">
                  {displayValue(data.meta?.start || "All dates")} to {displayValue(data.meta?.end || "today")}
                </p>
              </div>

              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                {(data.kpis || []).map((kpi) => (
                  <Stat key={kpi.key} icon={Gauge} label={kpi.label} value={displayValue(kpi.value)} hint={kpi.definition} />
                ))}
              </div>

              <div className="mt-8 grid gap-6 xl:grid-cols-2">
                {(data.charts || []).map((chart) => (
                  <div key={chart.key} className="surface p-5">
                    <SectionTitle title={chart.label} description={`${friendly(chart.type)} view`} />
                    <PhaseChart chart={chart} />
                  </div>
                ))}
              </div>

              <div className="mt-8 space-y-6">
                <PhaseTable table={{ label: "Report rows", columns: data.columns || [], rows: data.rows || [] }} />
                <PhaseTable
                  table={{
                    label: "Metric definitions",
                    columns: ["metric", "source", "calculation"],
                    rows: definitionRows,
                  }}
                />
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
