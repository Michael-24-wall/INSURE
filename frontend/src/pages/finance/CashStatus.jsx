import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, BadgeDollarSign, CircleCheck, ReceiptText, Wallet } from "lucide-react";
import api, { listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { SectionBanner } from "../../components/Hero";
import { DataTable } from "../../components/DataTable";
import { Stat, StatusBadge } from "../../components/ui";
import { formatCurrency, formatDateTime, titleize } from "../../lib/format";

export default function CashStatus() {
  const { user } = useAuth();
  const isAdmin = ["admin", "super_admin"].includes(user?.role);

  const summary = useQuery({
    queryKey: ["phase7-cash-summary"],
    queryFn: async () => (await api.get("/finance/phase7/summary/")).data,
  });
  const rows = useQuery({
    queryKey: ["phase7-cash-status"],
    queryFn: async () => listData((await api.get("/finance/phase7/cash-policy-status/")).data),
  });
  const configuration = useQuery({
    queryKey: ["phase7-configuration-status"],
    enabled: isAdmin,
    queryFn: async () => (await api.get("/finance/phase7/configuration-status/")).data,
  });

  return (
    <div>
      <SectionBanner
        image="/images/hero-insurer.svg"
        alt="Cash status"
        eyebrow="Finance integrity"
        title="Cash status"
        text="Read-only reconciliation between policy premiums and verified collections. No accounting entries are created here."
        className="mb-6"
      />

      <div className="surface mb-6 border-l-4 border-accent-500 p-4 text-sm text-ink-700">
        <p className="font-semibold text-ink-900">Cash status only</p>
        <p className="mt-1 text-xs leading-relaxed text-ink-500">{summary.data?.accounting_notice}</p>
      </div>

      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat icon={ReceiptText} label="Policies" value={summary.data?.policy_count ?? "—"} hint="In your scope" />
        <Stat icon={CircleCheck} label="Cash matched" value={summary.data?.cash_matched ?? "—"} tone="lime" />
        <Stat icon={AlertTriangle} label="Amount mismatch" value={summary.data?.amount_mismatch ?? "—"} tone="amber" />
        <Stat icon={Wallet} label="Cash net total" value={formatCurrency(summary.data?.cash_net_total)} tone="blue" />
      </div>

      <div className="surface overflow-hidden">
        <div className="border-b border-ink-100 p-5">
          <h2 className="font-display text-lg font-bold text-ink-950">Premium cash status</h2>
          <p className="mt-1 text-xs text-ink-400">Verified receipts and refunds shown for status review only.</p>
        </div>
        <DataTable
          loading={rows.isLoading}
          error={rows.isError}
          onRetry={rows.refetch}
          rows={rows.data || []}
          columns={[
            { header: "Policy", cell: (row) => <div><p className="text-xs font-bold text-ink-900">{row.policy_number}</p><p className="mt-0.5 text-[10px] uppercase text-ink-400">{row.policy_kind} · {row.category_code}</p></div> },
            { header: "Parties", cell: (row) => <div><p className="text-xs text-ink-700">{row.insurer_name}</p><p className="mt-0.5 text-[10px] text-ink-400">{row.customer_name}</p></div> },
            { header: "Premium due", cell: (row) => <span className="text-xs text-ink-700">{formatCurrency(row.premium_due, row.currency)}</span> },
            { header: "Cash net", cell: (row) => <span className="text-xs font-semibold text-ink-800">{formatCurrency(row.cash_net, row.currency)}</span> },
            { header: "Receipt", cell: (row) => <div><p className="text-xs text-ink-700">{row.receipt_number || "—"}</p><p className="mt-0.5 text-[10px] text-ink-400">{row.verified_at ? formatDateTime(row.verified_at) : "Not verified"}</p></div> },
            { header: "Status", cell: (row) => <StatusBadge status={row.status} label={titleize(row.status)} /> },
          ]}
          empty={<div className="p-10 text-center"><BadgeDollarSign className="mx-auto h-8 w-8 text-ink-300" /><p className="mt-3 text-sm font-bold text-ink-800">No cash status rows</p><p className="mt-1 text-xs text-ink-400">Issued policies will appear here once records are available.</p></div>}
        />
      </div>

      {isAdmin && (
        <div className="surface mt-6 p-5">
          <h2 className="font-display text-lg font-bold text-ink-950">Configuration status</h2>
          <p className="mt-1 text-xs text-ink-400">Existing configuration records only. No account mappings are created by this view.</p>
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <Stat icon={ReceiptText} label="Currencies" value={configuration.data?.currency_config_count ?? "—"} />
            <Stat icon={BadgeDollarSign} label="Platform fees" value={configuration.data?.platform_fee_count ?? "—"} />
            <Stat icon={Wallet} label="Exchange rates" value={configuration.data?.exchange_rate_count ?? "—"} />
          </div>
        </div>
      )}
    </div>
  );
}
