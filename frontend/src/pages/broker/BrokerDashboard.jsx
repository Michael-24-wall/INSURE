import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ClipboardList, FileCheck2, Link2, ShieldCheck, TriangleAlert } from "lucide-react";
import api, { getErrorMessage } from "../../api/client";
import { Alert, Button, PageHeader, PageLoader, Stat, StatusBadge } from "../../components/ui";

export default function BrokerDashboard() {
  const dashboard = useQuery({
    queryKey: ["broker", "dashboard"],
    queryFn: async () => (await api.get("/broker-network/dashboard/")).data,
  });

  if (dashboard.isLoading) return <PageLoader label="Loading broker workspace…" />;
  if (dashboard.isError) {
    return (
      <div className="surface p-5">
        <Alert title="We couldn't load your broker workspace.">{getErrorMessage(dashboard.error)}</Alert>
      </div>
    );
  }

  const data = dashboard.data;
  const counts = data.counts || {};

  return (
    <div>
      <PageHeader
        eyebrow="Broker workspace"
        title={data.broker ? `Welcome, ${data.broker.display_name}` : "Broker overview"}
        description="Track verification, insurer applications and appointment status in one place."
        actions={
          <div className="flex flex-wrap gap-2">
            <Link to="/broker/referrals">
              <Button variant="secondary" icon={Link2}>Referrals</Button>
            </Link>
            <Link to="/broker/applications">
              <Button variant="brand">Apply to an insurer</Button>
            </Link>
          </div>
        }
      />

      {!data.can_operate && (
        <div className="mb-6">
          <Alert tone="warning" title="Verification is not complete">
            Broker registration does not grant selling authority. Upload your documents and wait for platform verification before applying to insurers.
          </Alert>
        </div>
      )}

      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <Stat icon={ClipboardList} label="Applications" value={counts.applications || 0} tone="brand" />
        <Stat icon={FileCheck2} label="Pending applications" value={counts.pending_applications || 0} tone="amber" />
        <Stat icon={ShieldCheck} label="Active appointments" value={counts.active_appointments || 0} tone="blue" />
        <Stat icon={Link2} label="Customer referrals" value={counts.total_referrals || 0} tone="amber" />
        <Stat icon={FileCheck2} label="Verified documents" value={`${counts.verified_documents || 0}/${counts.documents || 0}`} tone="brand" />
      </div>

      {!data.can_create_referrals && (
        <div className="mb-6">
          <Alert tone="warning" title="Referrals are unavailable">
            Suspended or expired appointments cannot be used to create referrals, and insurer appointment is separate from regulatory verification.
          </Alert>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-2">
        <section className="surface p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <p className="text-xs font-bold uppercase tracking-[0.1em] text-ink-500">Active insurers</p>
              <h2 className="font-display text-lg font-bold text-ink-950">Your appointments</h2>
            </div>
            <Link to="/broker/appointments" className="link text-xs">View all</Link>
          </div>
          <div className="divide-y divide-ink-100">
            {(data.active_insurers || []).map((item) => (
              <div key={item.id} className="flex items-center justify-between py-3">
                <div>
                  <p className="text-sm font-semibold text-ink-900">{item.name}</p>
                  <p className="text-[11px] text-ink-500">{item.appointment_number}</p>
                </div>
                <StatusBadge status="active" />
              </div>
            ))}
            {!data.active_insurers?.length && (
              <p className="py-4 text-sm text-ink-500">No active insurer appointments yet.</p>
            )}
          </div>
        </section>

        <section className="surface p-5">
          <div className="mb-4 flex items-center gap-2">
            <TriangleAlert className="h-4 w-4 text-brand-600" />
            <p className="text-xs font-bold uppercase tracking-[0.1em] text-ink-500">Independent approvals</p>
          </div>
          <ul className="space-y-3 text-sm leading-relaxed text-ink-600">
            <li>Every insurer reviews and approves brokers independently.</li>
            <li>Approval by one insurer never grants authority with another insurer.</li>
            <li>Suspending one appointment does not affect your other insurer appointments.</li>
            <li>Platform verification and insurer appointment are separate controls.</li>
          </ul>
          <div className="mt-5 flex flex-wrap gap-2">
            <Link to="/broker/documents"><Button variant="secondary" size="sm">Manage documents</Button></Link>
            <Link to="/broker/appointments"><Button variant="secondary" size="sm">Appointment history</Button></Link>
          </div>
        </section>
      </div>
    </div>
  );
}
