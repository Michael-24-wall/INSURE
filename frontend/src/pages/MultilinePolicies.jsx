import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useLocation } from "react-router-dom";
import { ArrowRight, Layers3, ShieldCheck } from "lucide-react";
import api, { listData, pageCount } from "../api/client";
import { formatCurrency, formatDate } from "../lib/format";
import { DataTable } from "../components/DataTable";
import { Button, PageHeader, Pagination, SearchInput, Stat, StatusBadge, Tabs } from "../components/ui";

function baseForPath(pathname) {
  const prefix = ["/provider", "/agent", "/admin"].find((value) => pathname.startsWith(value)) || "/app";
  return `${prefix}/multiline-policies`;
}

export default function MultilinePolicies() {
  const location = useLocation();
  const base = baseForPath(location.pathname);
  const isCustomer = !["/provider", "/agent", "/admin"].some((value) => location.pathname.startsWith(value));
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  const query = useQuery({
    queryKey: ["multiline-policies", base, { status, search, page }],
    queryFn: async () => (await api.get(`/multiline-policies/policies/?page_size=20&page=${page}${status ? `&status=${status}` : ""}${search ? `&search=${encodeURIComponent(search)}` : ""}`)).data,
  });
  const counts = useQuery({
    queryKey: ["multiline-policies", "counts", base],
    queryFn: async () => {
      const statuses = ["active", "expired", "cancelled"];
      const results = await Promise.all(statuses.map(async (value) => {
        const { data } = await api.get(`/multiline-policies/policies/?status=${value}&page_size=1`);
        return [value, data.count || 0];
      }));
      return Object.fromEntries(results);
    },
  });

  const rows = listData(query.data);
  const total = pageCount(query.data);
  const premiumTotal = rows.reduce((sum, policy) => sum + Number(policy.premium || 0), 0);

  return (
    <div>
      <PageHeader
        eyebrow="Multi-line issuance"
        title="Multiline policies"
        description="Issued policy certificates across every supported insurance category."
      />
      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <Stat icon={ShieldCheck} label="Active policies" value={counts.data?.active ?? "—"} tone="lime" />
        <Stat icon={Layers3} label="Total records" value={total} tone="brand" />
        <Stat icon={ShieldCheck} label="Page premium" value={formatCurrency(premiumTotal)} tone="ink" />
      </div>
      <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <Tabs active={status} onChange={(value) => { setStatus(value); setPage(1); }} tabs={[
          { value: "", label: "All" },
          { value: "active", label: "Active", count: counts.data?.active },
          { value: "expired", label: "Expired", count: counts.data?.expired },
          { value: "cancelled", label: "Cancelled", count: counts.data?.cancelled },
        ]} />
        <SearchInput value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} placeholder="Search policy, product or insurer" className="w-full lg:w-80" />
      </div>

      <DataTable
        loading={query.isLoading}
        error={query.isError}
        onRetry={query.refetch}
        rows={rows}
        columns={[
          { header: "Policy", cell: (row) => <div><p className="text-xs font-bold text-ink-900">{row.policy_number}</p><p className="mt-0.5 text-[10px] text-ink-400">{row.reference}</p></div> },
          { header: "Cover", cell: (row) => <div><p className="text-xs font-semibold text-ink-800">{row.product_name}</p><p className="mt-0.5 text-[10px] text-ink-400">{row.category_name}</p></div> },
          { header: "Insurer", cell: (row) => <span className="text-xs text-ink-600">{row.insurer_name}</span> },
          { header: "Period", cell: (row) => <span className="text-xs text-ink-600">{formatDate(row.start_date)} – {formatDate(row.end_date)}</span> },
          { header: "Premium", cell: (row) => <span className="text-xs font-bold text-ink-900">{formatCurrency(row.premium)}</span> },
          { header: "Status", cell: (row) => <StatusBadge status={row.status} /> },
          { header: "", className: "text-right", cell: (row) => <Link to={`${base}/${row.id}`} className="inline-flex items-center gap-1 text-xs font-bold text-brand-700 hover:underline">Open <ArrowRight className="h-3 w-3" /></Link> },
        ]}
        empty={<div className="surface p-10 text-center"><ShieldCheck className="mx-auto h-8 w-8 text-ink-300" /><p className="mt-3 text-sm font-bold text-ink-800">No multiline policies yet</p><p className="mt-1 text-xs text-ink-400">{isCustomer ? "Issued policies from shared applications will appear here." : "Policies issued through the multiline workflow will appear here."}</p>{isCustomer && <Link to="/app/application-workflows"><Button size="sm" className="mt-4">View applications</Button></Link>}</div>}
      />
      <Pagination page={page} count={total} pageSize={20} onPage={setPage} />
    </div>
  );
}
