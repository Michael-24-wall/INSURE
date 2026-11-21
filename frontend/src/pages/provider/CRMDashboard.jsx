import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ClipboardList, FileText, UserRound, Users } from "lucide-react";
import api from "../../api/client";
import { Alert, Button, PageLoader, SectionTitle, Stat, StatusBadge } from "../../components/ui";

export default function CRMDashboard() {
  const dashboard = useQuery({
    queryKey: ["insurer-crm", "dashboard"],
    queryFn: async () => (await api.get("/insurer-crm/dashboard/")).data,
  });
  const work = useQuery({
    queryKey: ["insurer-crm", "work-queue-preview"],
    queryFn: async () => (await api.get("/insurer-crm/applications/?page_size=8")).data,
  });

  if (dashboard.isLoading || work.isLoading) return <PageLoader />;
  if (dashboard.isError || work.isError) {
    return <Alert title="CRM data is unavailable">Please retry in a moment.</Alert>;
  }

  const data = dashboard.data;
  const totals = data.totals || {};
  const rows = work.data?.results || [];

  return (
    <div>
      <div className="rounded-3xl border border-brand-100 bg-gradient-to-br from-brand-50 via-white to-white p-6 sm:p-8">
        <p className="eyebrow">Insurer CRM</p>
        <h1 className="mt-2 font-display text-2xl font-bold tracking-tight text-ink-950 sm:text-3xl">
          Customer operations, underwriting and service in one workspace.
        </h1>
        <p className="mt-3 max-w-3xl text-sm leading-relaxed text-ink-500">
          Live application queues, assignment, status history, document requests and internal notes from your insurer organization.
        </p>
        <div className="mt-5 flex flex-wrap gap-2">
          <Link to="/provider/crm/work-queue"><Button icon={ClipboardList}>Open work queue</Button></Link>
          <Link to="/provider/crm/customers"><Button variant="secondary" icon={UserRound}>Customers</Button></Link>
          {data.permissions?.can_assign && <Link to="/provider/crm/team"><Button variant="secondary" icon={Users}>Team workload</Button></Link>}
        </div>
      </div>

      <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat icon={ClipboardList} label="Applications" value={totals.applications ?? 0} hint={`${totals.submitted ?? 0} newly submitted`} />
        <Stat icon={FileText} label="Under review" value={totals.under_review ?? 0} hint={`${totals.more_info ?? 0} awaiting information`} tone="amber" />
        <Stat icon={Users} label="Unassigned" value={totals.unassigned ?? 0} hint={`${totals.assigned_to_me ?? 0} assigned to you`} tone="ink" />
        <Stat icon={FileText} label="Documents requested" value={totals.documents_requested ?? 0} hint="Awaiting customer submission" tone="blue" />
      </div>

      <div className="mt-8 grid gap-6 xl:grid-cols-[1.4fr_0.8fr]">
        <div>
          <SectionTitle
            title="Current applications"
            description="Live records from your insurer workspace."
            action={<Link to="/provider/crm/work-queue" className="text-xs font-bold text-brand-700 hover:underline">View all <ArrowRight className="inline h-3 w-3" /></Link>}
          />
          <div className="surface overflow-hidden">
            {rows.length ? (
              <div className="divide-y divide-ink-100">
                {rows.map((app) => (
                  <Link key={app.id} to={`/provider/crm/applications/${app.id}`} className="flex flex-col gap-2 p-4 transition hover:bg-ink-50/60 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <p className="text-sm font-bold text-ink-900">{app.application_number}</p>
                      <p className="mt-0.5 text-xs text-ink-500">{app.customer_name} · {app.product_name}</p>
                    </div>
                    <div className="flex items-center gap-3">
                      <p className="text-xs text-ink-500">{app.assignee?.full_name || "Unassigned"}</p>
                      <StatusBadge status={app.status} />
                    </div>
                  </Link>
                ))}
              </div>
            ) : (
              <p className="p-6 text-sm text-ink-500">No applications in this workspace yet.</p>
            )}
          </div>
        </div>

        <div>
          <SectionTitle title="Status distribution" description="Counts across all available insurers." />
          <div className="surface divide-y divide-ink-100">
            {(data.status_breakdown || []).map((item) => (
              <div key={item.status} className="flex items-center justify-between gap-3 p-3.5">
                <span className="text-xs font-semibold text-ink-700">{item.label}</span>
                <span className="rounded-lg bg-ink-50 px-2 py-1 text-xs font-bold text-ink-900">{item.count}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
