import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { ClipboardList } from "lucide-react";
import api, { listData } from "../../api/client";
import { formatDateTime } from "../../lib/format";
import { Alert, Button, Input, PageLoader, Select, StatusBadge } from "../../components/ui";

const STATUS_OPTIONS = [
  ["submitted", "Submitted"],
  ["under_review", "Under review"],
  ["more_info", "More information"],
  ["approved", "Approved"],
  ["rejected", "Rejected"],
  ["policy_issued", "Policy issued"],
  ["withdrawn", "Withdrawn"],
];

export default function WorkQueue() {
  const [params] = useSearchParams();
  const [filters, setFilters] = useState({
    status: "",
    mine: "all",
    insurer_id: "",
    search: "",
    customer: params.get("customer") || "",
  });
  const queryParams = new URLSearchParams({ page_size: "100", ordering: "-submitted_at" });
  Object.entries(filters).forEach(([key, value]) => {
    if (!value || value === "all") return;
    if (key === "mine") queryParams.set(key, value);
    else queryParams.set(key, value);
  });

  const dashboard = useQuery({
    queryKey: ["insurer-crm", "dashboard"],
    queryFn: async () => (await api.get("/insurer-crm/dashboard/")).data,
  });
  const queue = useQuery({
    queryKey: ["insurer-crm", "work-queue", filters],
    queryFn: async () => (await api.get(`/insurer-crm/applications/?${queryParams.toString()}`)).data,
  });

  if (queue.isLoading || dashboard.isLoading) return <PageLoader />;
  if (queue.isError || dashboard.isError) {
    return <Alert title="The work queue is unavailable">Please retry in a moment.</Alert>;
  }

  const rows = listData(queue.data);

  return (
    <div>
      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow">Underwriting workspace</p>
          <h1 className="mt-2 font-display text-2xl font-bold text-ink-950">Application work queue</h1>
          <p className="mt-1 text-sm text-ink-500">Assign, review and track applications with their real status history.</p>
        </div>
        <Link to="/provider/crm"><Button variant="secondary">CRM overview</Button></Link>
      </div>

      <div className="surface mb-5 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-4">
        <Select
          label="Status"
          value={filters.status}
          onChange={(event) => setFilters((current) => ({ ...current, status: event.target.value }))}
          options={[{ value: "", label: "All statuses" }, ...STATUS_OPTIONS.map(([value, label]) => ({ value, label }))]}
        />
        <Select
          label="Assignment"
          value={filters.mine}
          onChange={(event) => setFilters((current) => ({ ...current, mine: event.target.value }))}
          options={[
            { value: "all", label: "All applications" },
            { value: "true", label: "Assigned to me" },
          ]}
        />
        <Select
          label="Insurer"
          value={filters.insurer_id}
          onChange={(event) => setFilters((current) => ({ ...current, insurer_id: event.target.value }))}
          options={[
            { value: "", label: "All insurers" },
            ...(dashboard.data?.insurers || []).map((insurer) => ({ value: insurer.id, label: insurer.name })),
          ]}
        />
        <Input
          label="Search"
          placeholder="Number, customer or email"
          value={filters.search}
          onChange={(event) => setFilters((current) => ({ ...current, search: event.target.value }))}
        />
      </div>

      <div className="surface overflow-hidden">
        {rows.length ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-left text-sm">
              <thead className="bg-ink-50/70 text-[11px] uppercase tracking-[0.08em] text-ink-500">
                <tr>
                  <th className="px-4 py-3 font-bold">Application</th>
                  <th className="px-4 py-3 font-bold">Customer</th>
                  <th className="px-4 py-3 font-bold">Product</th>
                  <th className="px-4 py-3 font-bold">Assignee</th>
                  <th className="px-4 py-3 font-bold">Submitted</th>
                  <th className="px-4 py-3 font-bold">Status</th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {rows.map((app) => (
                  <tr key={app.id} className="transition hover:bg-ink-50/50">
                    <td className="px-4 py-3 font-bold text-ink-900">{app.application_number}</td>
                    <td className="px-4 py-3 text-ink-700">{app.customer_name}<span className="block text-[11px] text-ink-400">{app.customer_email}</span></td>
                    <td className="px-4 py-3 text-ink-700">{app.product_name}</td>
                    <td className="px-4 py-3 text-ink-700">{app.assignee?.full_name || <span className="text-ink-400">Unassigned</span>}</td>
                    <td className="px-4 py-3 text-xs text-ink-500">{formatDateTime(app.submitted_at)}</td>
                    <td className="px-4 py-3"><StatusBadge status={app.status} /></td>
                    <td className="px-4 py-3 text-right">
                      <Link to={`/provider/crm/applications/${app.id}`} className="inline-flex items-center gap-1 text-xs font-bold text-brand-700 hover:underline">
                        Open <ClipboardList className="h-3.5 w-3.5" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-10 text-center">
            <ClipboardList className="mx-auto h-7 w-7 text-ink-300" />
            <p className="mt-3 text-sm font-semibold text-ink-800">No applications match these filters.</p>
            <p className="mt-1 text-xs text-ink-500">Try clearing a filter or selecting all assignments.</p>
          </div>
        )}
      </div>
    </div>
  );
}
