import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Users } from "lucide-react";
import api, { listData } from "../../api/client";
import { Alert, Button, PageLoader } from "../../components/ui";

export default function TeamWorkload() {
  const workload = useQuery({
    queryKey: ["insurer-crm", "team-workload"],
    queryFn: async () => (await api.get("/insurer-crm/team/workload/")).data,
  });

  if (workload.isLoading) return <PageLoader />;
  if (workload.isError) return <Alert title="Team workload is unavailable">Please retry in a moment.</Alert>;
  const rows = listData(workload.data);

  return (
    <div>
      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow">Manager oversight</p>
          <h1 className="mt-2 font-display text-2xl font-bold text-ink-950">Team workload</h1>
          <p className="mt-1 text-sm text-ink-500">Live assignment counts for active insurer members.</p>
        </div>
        <Link to="/provider/crm"><Button variant="secondary">CRM overview</Button></Link>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {rows.length ? rows.map((row) => (
          <div key={row.user.id} className="surface p-5">
            <div className="flex items-center gap-3">
              <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><Users className="h-5 w-5" /></span>
              <div>
                <p className="text-sm font-bold text-ink-900">{row.user.full_name}</p>
                <p className="text-xs text-ink-500">{row.user.email}</p>
              </div>
            </div>
            <div className="mt-5 grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-ink-50 p-3">
                <p className="text-[10px] uppercase tracking-wide text-ink-400">Active</p>
                <p className="mt-1 text-xl font-bold text-ink-900">{row.active}</p>
              </div>
              <div className="rounded-xl bg-amber-50 p-3">
                <p className="text-[10px] uppercase tracking-wide text-amber-700">Under review</p>
                <p className="mt-1 text-xl font-bold text-amber-900">{row.under_review}</p>
              </div>
              <div className="rounded-xl bg-brand-50 p-3">
                <p className="text-[10px] uppercase tracking-wide text-brand-700">More info</p>
                <p className="mt-1 text-xl font-bold text-brand-900">{row.more_info}</p>
              </div>
              <div className="rounded-xl bg-emerald-50 p-3">
                <p className="text-[10px] uppercase tracking-wide text-emerald-700">Approved</p>
                <p className="mt-1 text-xl font-bold text-emerald-900">{row.approved}</p>
              </div>
            </div>
          </div>
        )) : (
          <div className="surface p-10 text-center sm:col-span-2 xl:col-span-3">
            <Users className="mx-auto h-7 w-7 text-ink-300" />
            <p className="mt-3 text-sm font-semibold text-ink-800">No active assignments yet.</p>
            <p className="mt-1 text-xs text-ink-500">Assign applications from the work queue to populate team workload.</p>
          </div>
        )}
      </div>
    </div>
  );
}
