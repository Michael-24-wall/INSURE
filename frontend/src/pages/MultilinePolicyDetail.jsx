import { Link, useLocation, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Download, FileText, Layers3, ShieldCheck } from "lucide-react";
import api from "../api/client";
import { formatCurrency, formatDate, formatDateTime, titleize } from "../lib/format";
import { Alert, PageHeader, PageLoader, StatusBadge } from "../components/ui";
import { DetailItem } from "../components/DataTable";
import FileDownload from "../components/FileDownload";

function baseForPath(pathname) {
  const prefix = ["/provider", "/agent", "/admin"].find((value) => pathname.startsWith(value)) || "/app";
  return `${prefix}/multiline-policies`;
}

function scheduleEntries(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return [];
  return Object.entries(value).map(([key, entry]) => [
    titleize(key.replace(/_/g, " ")),
    typeof entry === "object" ? JSON.stringify(entry) : String(entry),
  ]);
}

export default function MultilinePolicyDetail() {
  const { id } = useParams();
  const location = useLocation();
  const base = baseForPath(location.pathname);

  const query = useQuery({
    queryKey: ["multiline-policy", id],
    queryFn: async () => (await api.get(`/multiline-policies/policies/${id}/`)).data,
  });

  if (query.isLoading) return <PageLoader />;
  if (query.isError) return <Alert>Could not load this policy.</Alert>;
  const policy = query.data;
  const documentUrl = `/api/v1/multiline-policies/policies/${policy.id}/document/`;
  const schedule = scheduleEntries(policy.schedule_snapshot);
  const conditions = policy.conditions_snapshot || [];

  return (
    <div>
      <Link to={base} className="mb-4 inline-flex items-center gap-1.5 text-xs font-semibold text-ink-500 hover:text-ink-900"><ArrowLeft className="h-3.5 w-3.5" /> Back to multiline policies</Link>
      <PageHeader
        eyebrow={policy.reference}
        title={`${policy.policy_number} · ${policy.insurer_name}`}
        description={`${policy.product_name} · ${policy.category_name} · ${formatDate(policy.start_date)} to ${formatDate(policy.end_date)}`}
        actions={
          policy.certificate_url ? (
            <FileDownload
              url={documentUrl}
              filename={`${policy.policy_number}.pdf`}
              className="inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-brand-700 px-4 text-sm font-semibold text-white transition hover:bg-brand-800"
            >
              <Download className="h-4 w-4" /> Certificate
            </FileDownload>
          ) : null
        }
      />

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-6">
          <section className="surface overflow-hidden">
            <div className="relative bg-gradient-to-br from-ink-950 via-ink-900 to-brand-900 p-6 text-white">
              <div className="landing-grid absolute inset-0 opacity-25" />
              <div className="relative flex items-start justify-between">
                <div>
                  <p className="text-[10px] font-bold uppercase tracking-[0.18em] text-white/40">Multiline policy certificate</p>
                  <p className="mt-2 font-display text-2xl font-bold tracking-tight">{policy.policy_number}</p>
                  <p className="mt-1 text-sm text-white/55">{policy.category_name} · {policy.product_name}</p>
                </div>
                <ShieldCheck className="h-10 w-10 text-lime-300" />
              </div>
            </div>
            <div className="grid gap-5 p-6 sm:grid-cols-3">
              <DetailItem label="Policyholder">{policy.customer_name}</DetailItem>
              <DetailItem label="Insurer">{policy.insurer_name}</DetailItem>
              <DetailItem label="Product">{policy.product_name}</DetailItem>
              <DetailItem label="Premium">{formatCurrency(policy.premium)}</DetailItem>
              <DetailItem label="Sum insured">{policy.sum_insured ? formatCurrency(policy.sum_insured) : "—"}</DetailItem>
              <DetailItem label="Currency">{policy.currency}</DetailItem>
              <DetailItem label="Start date">{formatDate(policy.start_date)}</DetailItem>
              <DetailItem label="End date">{formatDate(policy.end_date)}</DetailItem>
              <DetailItem label="Issued at">{formatDateTime(policy.issued_at)}</DetailItem>
              <DetailItem label="Provider reference">{policy.provider_reference || "—"}</DetailItem>
              <DetailItem label="Application">{policy.application_reference}</DetailItem>
              <DetailItem label="Workflow">{policy.workflow_reference}</DetailItem>
            </div>
          </section>

          <section className="surface p-6">
            <div className="flex items-center gap-2">
              <FileText className="h-4 w-4 text-brand-600" />
              <h2 className="font-display text-base font-bold text-ink-950">Policy schedule</h2>
            </div>
            {schedule.length ? (
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                {schedule.map(([label, value]) => <DetailItem key={label} label={label}>{value || "—"}</DetailItem>)}
              </div>
            ) : (
              <p className="mt-4 text-sm text-ink-500">No additional schedule details were recorded.</p>
            )}
          </section>
        </div>

        <aside className="space-y-6">
          <section className="surface p-5">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-base font-bold text-ink-950">Policy status</h2>
              <StatusBadge status={policy.status} />
            </div>
            <div className="mt-4 space-y-3">
              <DetailItem label="Policy number">{policy.policy_number}</DetailItem>
              <DetailItem label="Category code">{policy.category_code}</DetailItem>
              <DetailItem label="Issued">{formatDateTime(policy.issued_at)}</DetailItem>
            </div>
          </section>
          <section className="surface p-5">
            <div className="flex items-center gap-2">
              <Layers3 className="h-4 w-4 text-brand-600" />
              <h2 className="font-display text-base font-bold text-ink-950">Underwriting conditions</h2>
            </div>
            {conditions.length ? (
              <ul className="mt-4 space-y-3">
                {conditions.map((condition) => (
                  <li key={condition.id} className="rounded-xl bg-ink-50 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-bold text-ink-900">{condition.title}</p>
                      <StatusBadge status={condition.status} />
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-ink-500">{condition.description || "No description recorded."}</p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-4 text-sm text-ink-500">No conditions were attached to this policy.</p>
            )}
          </section>
        </aside>
      </div>
    </div>
  );
}
