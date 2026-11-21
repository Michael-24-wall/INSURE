import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Gauge } from "lucide-react";
import api, { getErrorMessage } from "../../api/client";
import { Alert, Button, Field, Input, PageLoader, SectionTitle, Stat } from "../../components/ui";

const COLORS = ["#0d946b", "#10b981", "#34d399", "#64748b", "#94a3b8", "#f59e0b"];

export function friendly(value) {
  return String(value || "")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function displayValue(value) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export function PhaseChart({ chart }) {
  const rows = chart.data || [];
  if (!rows.length) {
    return <p className="flex h-[220px] items-center justify-center text-sm text-ink-400">No records for this chart.</p>;
  }
  const data = rows.map((row) => ({ ...row, name: row.label ?? row.name ?? "" }));
  const numericKeys = Object.keys(data[0]).filter((key) => key !== "label" && key !== "name" && typeof data[0][key] === "number");

  if (chart.type === "pie") {
    const valueKey = numericKeys[0] || "count";
    return (
      <ResponsiveContainer width="100%" height={240}>
        <PieChart>
          <Pie data={data} dataKey={valueKey} nameKey="name" innerRadius={55} outerRadius={90} paddingAngle={3}>
            {data.map((row, index) => <Cell key={`${row.name}-${index}`} fill={COLORS[index % COLORS.length]} />)}
          </Pie>
          <Tooltip contentStyle={{ borderRadius: 12, border: "1px solid #e7ecef", fontSize: 12 }} />
          <Legend wrapperStyle={{ fontSize: 11 }} />
        </PieChart>
      </ResponsiveContainer>
    );
  }

  if (chart.type === "line") {
    return (
      <ResponsiveContainer width="100%" height={240}>
        <LineChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e7ecef" vertical={false} />
          <XAxis dataKey="name" tick={{ fontSize: 10, fill: "#7894a4" }} axisLine={false} tickLine={false} />
          <YAxis tick={{ fontSize: 10, fill: "#7894a4" }} axisLine={false} tickLine={false} />
          <Tooltip contentStyle={{ borderRadius: 12, border: "1px solid #e7ecef", fontSize: 12 }} />
          <Legend wrapperStyle={{ fontSize: 11 }} />
          {(numericKeys.length ? numericKeys : ["count"]).map((key, index) => (
            <Line key={key} type="monotone" dataKey={key} stroke={COLORS[index % COLORS.length]} strokeWidth={2} dot={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e7ecef" vertical={false} />
        <XAxis dataKey="name" tick={{ fontSize: 9, fill: "#7894a4" }} axisLine={false} tickLine={false} interval={0} angle={-18} textAnchor="end" height={54} />
        <YAxis tick={{ fontSize: 10, fill: "#7894a4" }} axisLine={false} tickLine={false} />
        <Tooltip contentStyle={{ borderRadius: 12, border: "1px solid #e7ecef", fontSize: 12 }} />
        <Legend wrapperStyle={{ fontSize: 11 }} />
        {(numericKeys.length ? numericKeys : ["count"]).map((key, index) => (
          <Bar key={key} dataKey={key} fill={COLORS[index % COLORS.length]} radius={[6, 6, 0, 0]} maxBarSize={32} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

export function PhaseTable({ table }) {
  const columns = table.columns || [];
  return (
    <div className="surface overflow-hidden">
      <div className="border-b border-ink-100 px-4 py-3">
        <p className="text-sm font-bold text-ink-900">{table.label}</p>
      </div>
      {table.rows?.length ? (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-ink-50 text-[10px] uppercase tracking-wide text-ink-400">
              <tr>
                {columns.map((column) => <th key={column} className="whitespace-nowrap px-4 py-3 font-bold">{friendly(column)}</th>)}
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100">
              {table.rows.map((row, index) => (
                <tr key={index} className="hover:bg-ink-50/60">
                  {columns.map((column) => <td key={column} className="whitespace-nowrap px-4 py-3 text-ink-700">{displayValue(row[column])}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="px-4 py-8 text-center text-sm text-ink-400">No records for this selection.</p>
      )}
    </div>
  );
}

export function AnalyticsFilters({ start, end, onStart, onEnd, children }) {
  return (
    <div className="surface mb-6 flex flex-col gap-4 p-4 sm:flex-row sm:items-end">
      <div className="grid flex-1 gap-4 sm:grid-cols-2">
        <Field label="Start date">
          <Input type="date" value={start} onChange={(event) => onStart(event.target.value)} />
        </Field>
        <Field label="End date">
          <Input type="date" value={end} onChange={(event) => onEnd(event.target.value)} />
        </Field>
      </div>
      {children}
    </div>
  );
}

export function buildAnalyticsParams(start, end, extra = {}) {
  return Object.fromEntries(
    Object.entries({ start, end, ...extra }).filter(([, value]) => value !== "" && value !== null && value !== undefined)
  );
}

export default function EnterpriseDashboard({ dashboardType, title, description }) {
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const params = useMemo(() => buildAnalyticsParams(start, end), [start, end]);
  const dashboard = useQuery({
    queryKey: ["phase5-dashboard", dashboardType, params],
    queryFn: async () => (await api.get(`/analytics/v2/dashboards/${dashboardType}/`, { params })).data,
  });

  if (dashboard.isLoading) return <PageLoader />;
  if (dashboard.isError) {
    return (
      <div className="surface p-5">
        <Alert title="Analytics are unavailable">{getErrorMessage(dashboard.error)}</Alert>
      </div>
    );
  }

  const data = dashboard.data || {};
  return (
    <div>
      <div className="mb-6">
        <p className="eyebrow">Management intelligence</p>
        <h1 className="mt-2 font-display text-2xl font-bold text-ink-950">{title}</h1>
        <p className="mt-1 text-sm text-ink-500">{description}</p>
      </div>
      <AnalyticsFilters start={start} end={end} onStart={setStart} onEnd={setEnd}>
        <Button variant="secondary" onClick={() => dashboard.refetch()}>Refresh</Button>
      </AnalyticsFilters>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {(data.kpis || []).slice(0, 12).map((kpi) => (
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
        {(data.tables || []).map((table) => <PhaseTable key={table.key} table={table} />)}
      </div>
    </div>
  );
}
