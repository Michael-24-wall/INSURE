import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Link2, RotateCw, ShieldOff } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { Alert, Badge, Button, EmptyState, Input, Modal, PageHeader, PageLoader, Select, StatusBadge } from "../../components/ui";
import { useToast } from "../../context/ToastContext";
import { formatDate } from "../../lib/format";

export default function BrokerReferrals() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ insurer: "", label: "" });
  const [error, setError] = useState("");

  const dashboard = useQuery({
    queryKey: ["broker", "dashboard"],
    queryFn: async () => (await api.get("/broker-network/dashboard/")).data,
  });
  const codes = useQuery({
    queryKey: ["broker", "referral-codes"],
    queryFn: async () => listData((await api.get("/customer-attribution/referral-codes/?page_size=100")).data),
  });
  const referrals = useQuery({
    queryKey: ["broker", "referrals"],
    queryFn: async () => listData((await api.get("/customer-attribution/referrals/?page_size=100")).data),
  });

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["broker", "referral-codes"] });
    queryClient.invalidateQueries({ queryKey: ["broker", "referrals"] });
    queryClient.invalidateQueries({ queryKey: ["broker", "dashboard"] });
  };

  const createCode = useMutation({
    mutationFn: async () => (await api.post("/customer-attribution/referral-codes/", {
      insurer: form.insurer,
      label: form.label,
    })).data,
    onSuccess: () => {
      refresh();
      setOpen(false);
      setForm({ insurer: "", label: "" });
      setError("");
      toast.push("Referral code created.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const updateCode = useMutation({
    mutationFn: async ({ id, action }) => (await api.post(`/customer-attribution/referral-codes/${id}/${action}/`, {})).data,
    onSuccess: (_, variables) => {
      refresh();
      toast.push(variables.action === "rotate" ? "Referral code rotated." : "Referral code disabled.", "success");
    },
    onError: (err) => toast.push(getErrorMessage(err), "error"),
  });

  if (dashboard.isLoading || codes.isLoading || referrals.isLoading) return <PageLoader label="Loading referrals…" />;
  if (dashboard.isError || codes.isError || referrals.isError) {
    return (
      <div className="surface p-5">
        <Alert title="We couldn't load referral data.">
          {getErrorMessage(dashboard.error || codes.error || referrals.error)}
        </Alert>
      </div>
    );
  }

  const activeInsurers = dashboard.data.active_insurers || [];
  const counts = dashboard.data.counts || {};

  function copyLink(url) {
    navigator.clipboard?.writeText(url).then(
      () => toast.push("Referral link copied.", "success"),
      () => toast.push("Copy failed. Select and copy the link manually.", "error")
    );
  }

  return (
    <div>
      <PageHeader
        eyebrow="Broker network"
        title="Customer referrals"
        description="Create insurer-specific referral links and review customers attributed to your brokerage."
        actions={
          <Button variant="brand" icon={Link2} disabled={!dashboard.data.can_create_referrals} onClick={() => { setError(""); setOpen(true); }}>
            Create referral link
          </Button>
        }
      />

      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Badge tone="blue">Active codes {counts.active_codes || 0}</Badge>
        <Badge tone="green">Total referrals {counts.total_referrals || 0}</Badge>
        <Badge tone="brand">Active referrals {counts.active_referrals || 0}</Badge>
        <Badge tone="amber">Active attributions {counts.active_attributions || 0}</Badge>
      </div>

      {!dashboard.data.can_create_referrals && (
        <div className="mb-6">
          <Alert tone="warning" title="Referral links are unavailable">
            You need an active insurer appointment and completed broker verification before creating referral links.
          </Alert>
        </div>
      )}

      <section className="surface mb-6 p-5">
        <div className="mb-4">
          <h2 className="font-display text-lg font-bold text-ink-950">Referral links</h2>
          <p className="mt-1 text-xs text-ink-500">Each link is bound to one insurer and is invalid if the appointment is suspended or expires.</p>
        </div>
        <div className="space-y-3">
          {(codes.data || []).map((item) => (
            <div key={item.id} className="rounded-2xl border border-ink-100 bg-ink-50/50 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-sm font-bold text-ink-900">{item.insurer_name}</p>
                  <p className="mt-1 break-all font-mono text-[11px] text-ink-500">{item.referral_url}</p>
                  <p className="mt-1 text-[11px] text-ink-400">{item.label || "No label"} · Created {formatDate(item.created_at)}</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge status={item.status} />
                  <Button size="sm" variant="secondary" icon={Copy} onClick={() => copyLink(item.referral_url)}>Copy</Button>
                  {item.status === "active" && (
                    <>
                      <Button size="sm" variant="secondary" icon={RotateCw} loading={updateCode.isPending} onClick={() => updateCode.mutate({ id: item.id, action: "rotate" })}>Rotate</Button>
                      <Button size="sm" variant="danger-soft" icon={ShieldOff} loading={updateCode.isPending} onClick={() => updateCode.mutate({ id: item.id, action: "disable" })}>Disable</Button>
                    </>
                  )}
                </div>
              </div>
            </div>
          ))}
          {!codes.data?.length && <EmptyState icon={Link2} title="No referral links yet" description="Create a link after an insurer appointment becomes active." />}
        </div>
      </section>

      <section className="surface p-5">
        <div className="mb-4">
          <h2 className="font-display text-lg font-bold text-ink-950">Referred customers</h2>
          <p className="mt-1 text-xs text-ink-500">Personal information is masked. Only workflow status is shown.</p>
        </div>
        <div className="space-y-3">
          {(referrals.data || []).map((item) => (
            <div key={item.id} className="rounded-2xl border border-ink-100 p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-bold text-ink-900">{item.customer_name}</p>
                  <p className="text-xs text-ink-500">{item.customer_email_masked} · {item.insurer_name}</p>
                  <p className="mt-1 text-[11px] text-ink-400">{item.reference} · {formatDate(item.created_at)}</p>
                </div>
                <StatusBadge status={item.status} />
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {(item.workflow_records || []).map((record) => (
                  <Badge key={record.id} tone="gray">
                    {record.source.replaceAll("_", " ")} · {record.quotation_request_number || record.application_number || "recorded"}
                  </Badge>
                ))}
              </div>
            </div>
          ))}
          {!referrals.data?.length && <EmptyState icon={Link2} title="No referrals yet" description="Customers who register using your referral links will appear here." />}
        </div>
      </section>

      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title="Create referral link"
        description="Referral links are insurer-specific and are checked against your active appointment."
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button variant="brand" loading={createCode.isPending} onClick={() => createCode.mutate()}>Create link</Button>
          </>
        }
      >
        <div className="space-y-4">
          {error && <Alert>{error}</Alert>}
          <Select
            label="Insurer"
            required
            value={form.insurer}
            onChange={(event) => setForm((current) => ({ ...current, insurer: event.target.value }))}
            options={[{ value: "", label: "Select an insurer" }, ...activeInsurers.map((item) => ({ value: item.id, label: item.name }))]}
          />
          <Input
            label="Internal label"
            value={form.label}
            onChange={(event) => setForm((current) => ({ ...current, label: event.target.value }))}
            placeholder="e.g. WhatsApp campaign"
          />
        </div>
      </Modal>
    </div>
  );
}
