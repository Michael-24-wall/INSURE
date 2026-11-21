import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { Alert, Badge, Button, EmptyState, Input, Modal, PageHeader, PageLoader, Select, StatusBadge, Textarea } from "../../components/ui";
import { useToast } from "../../context/ToastContext";
import { formatDate } from "../../lib/format";

export default function CustomerAttribution() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ attribution: "", action: "revoke", reason: "", referral_code: "", confirm_customer: false });

  const attributions = useQuery({
    queryKey: ["customer", "attributions"],
    queryFn: async () => (await api.get("/customer-attribution/me/")).data,
  });
  const requests = useQuery({
    queryKey: ["customer", "attribution-requests"],
    queryFn: async () => listData((await api.get("/customer-attribution/change-requests/?page_size=100")).data),
  });

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["customer", "attributions"] });
    queryClient.invalidateQueries({ queryKey: ["customer", "attribution-requests"] });
  };

  const submit = useMutation({
    mutationFn: async () => (await api.post("/customer-attribution/change-requests/", {
      attribution: form.attribution,
      action: form.action,
      reason: form.reason,
      referral_code: form.referral_code,
      confirm_customer: form.confirm_customer,
    })).data,
    onSuccess: () => {
      refresh();
      setOpen(false);
      setError("");
      setForm({ attribution: "", action: "revoke", reason: "", referral_code: "", confirm_customer: false });
      toast.push("Change request submitted for authorized review.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const withdraw = useMutation({
    mutationFn: async (id) => (await api.post(`/customer-attribution/change-requests/${id}/withdraw/`, {})).data,
    onSuccess: () => {
      refresh();
      toast.push("Change request withdrawn.", "success");
    },
    onError: (err) => toast.push(getErrorMessage(err), "error"),
  });

  if (attributions.isLoading || requests.isLoading) return <PageLoader label="Loading attribution details…" />;
  if (attributions.isError || requests.isError) {
    return (
      <div className="surface p-5">
        <Alert title="We couldn't load attribution details.">{getErrorMessage(attributions.error || requests.error)}</Alert>
      </div>
    );
  }

  const active = (attributions.data || []).filter((item) => item.status === "active");

  function openRequest() {
    setError("");
    setForm({ attribution: active[0]?.id || "", action: "revoke", reason: "", referral_code: "", confirm_customer: false });
    setOpen(true);
  }

  return (
    <div>
      <PageHeader
        eyebrow="Customer account"
        title="Broker attribution"
        description="Review how your registration was attributed and request an authorized change."
        actions={
          <Button variant="brand" disabled={!active.length} onClick={openRequest}>Request change</Button>
        }
      />

      <section className="surface mb-6 p-5">
        <div className="mb-4 flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-brand-600" />
          <h2 className="font-display text-lg font-bold text-ink-950">Current attribution</h2>
        </div>
        <div className="space-y-3">
          {(attributions.data || []).map((item) => (
            <div key={item.id} className="rounded-2xl border border-ink-100 p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-bold text-ink-900">{item.broker_name}</p>
                  <p className="text-xs text-ink-500">{item.insurer_name} · {item.reference}</p>
                  <p className="mt-1 text-[11px] text-ink-400">Source {item.source.replaceAll("_", " ")} · Consent {item.consent_granted ? "recorded" : "not recorded"}</p>
                </div>
                <StatusBadge status={item.status} />
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {(item.history || []).map((entry) => (
                  <Badge key={entry.id} tone="gray">{entry.from_status || "new"} → {entry.to_status} · {formatDate(entry.created_at)}</Badge>
                ))}
              </div>
            </div>
          ))}
          {!attributions.data?.length && <EmptyState icon={ShieldCheck} title="No broker attribution" description="You registered directly or no broker attribution is recorded." />}
        </div>
      </section>

      <section className="surface p-5">
        <h2 className="mb-4 font-display text-lg font-bold text-ink-950">Change requests</h2>
        <div className="space-y-3">
          {(requests.data || []).map((item) => (
            <div key={item.id} className="rounded-2xl border border-ink-100 p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-bold text-ink-900">{item.reference} · {item.action.replaceAll("_", " ")}</p>
                  <p className="text-xs text-ink-500">Current broker: {item.current_broker_name}</p>
                  {item.new_broker_name && <p className="text-xs text-ink-500">Requested broker: {item.new_broker_name}</p>}
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={item.status} />
                  {item.status === "pending" && <Button size="sm" variant="secondary" onClick={() => withdraw.mutate(item.id)}>Withdraw</Button>}
                </div>
              </div>
            </div>
          ))}
          {!requests.data?.length && <EmptyState icon={ShieldCheck} title="No change requests" description="Attribution changes require your confirmation and authorized review." />}
        </div>
      </section>

      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title="Request attribution change"
        description="A platform administrator reviews every change before it takes effect."
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button variant="brand" loading={submit.isPending} onClick={() => submit.mutate()}>Submit request</Button>
          </>
        }
      >
        <div className="space-y-4">
          {error && <Alert>{error}</Alert>}
          <Select
            label="Attribution"
            required
            value={form.attribution}
            onChange={(event) => setForm((current) => ({ ...current, attribution: event.target.value }))}
            options={active.map((item) => ({ value: item.id, label: `${item.broker_name} · ${item.insurer_name}` }))}
          />
          <Select
            label="Action"
            value={form.action}
            onChange={(event) => setForm((current) => ({ ...current, action: event.target.value }))}
            options={[{ value: "revoke", label: "Remove broker attribution" }, { value: "replace", label: "Replace with another broker" }]}
          />
          {form.action === "replace" && (
            <Input
              label="New referral code"
              required
              value={form.referral_code}
              onChange={(event) => setForm((current) => ({ ...current, referral_code: event.target.value }))}
            />
          )}
          <Textarea
            label="Reason"
            value={form.reason}
            onChange={(event) => setForm((current) => ({ ...current, reason: event.target.value }))}
            placeholder="Explain why the attribution should change."
          />
          <label className="flex items-start gap-2.5 text-xs leading-relaxed text-ink-600">
            <input
              type="checkbox"
              checked={form.confirm_customer}
              onChange={(event) => setForm((current) => ({ ...current, confirm_customer: event.target.checked }))}
              className="mt-0.5 h-4 w-4 rounded border-ink-300 text-brand-600 focus:ring-brand-500"
              aria-label="Confirm attribution change"
            />
            <span>I confirm that I am requesting this change to my broker attribution.</span>
          </label>
        </div>
      </Modal>
    </div>
  );
}
