import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, CreditCard, Plus, Save, ShieldCheck, Trash2 } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { Alert, Badge, Button, EmptyState, Input, Modal, PageHeader, PageLoader, Select, StatusBadge } from "../../components/ui";

const METHOD_OPTIONS = [
  { value: "bank", label: "Bank transfer" },
  { value: "mpesa", label: "M-Pesa Paybill" },
  { value: "card", label: "Card" },
];

const METHOD_LABELS = {
  bank: "Bank transfer",
  bank_transfer: "Bank transfer",
  mpesa: "M-Pesa Paybill",
  card: "Card",
};

const emptyForm = {
  insurer: "",
  method: "bank",
  enabled: true,
  currency: "KES",
  paybill: "",
  bank: "",
  account: "",
  checkout_url: "",
  instructions: "",
  callback_url_hint: "",
  allowlist_documented: false,
};

function mask(value) {
  if (!value) return "Not provided";
  const raw = String(value);
  if (raw.length <= 4) return "••••";
  return `${"•".repeat(Math.max(0, raw.length - 4))}${raw.slice(-4)}`;
}

export default function PaymentSettings() {
  const { user } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const membershipInsurer = user?.memberships?.[0]?.organization_id || "";
  const [form, setForm] = useState({ ...emptyForm, insurer: membershipInsurer });
  const [editingId, setEditingId] = useState(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [error, setError] = useState("");

  const settingsQuery = useQuery({
    queryKey: ["insurer-payment-settings"],
    queryFn: async () => listData((await api.get("/payments/insurer-settings/?page_size=100")).data),
  });

  const rows = useMemo(() => listData(settingsQuery.data), [settingsQuery.data]);

  useEffect(() => {
    if (!editingId && membershipInsurer && !form.insurer) setForm((current) => ({ ...current, insurer: membershipInsurer }));
  }, [editingId, membershipInsurer, form.insurer]);

  function openCreate() {
    setEditingId(null);
    setForm({ ...emptyForm, insurer: membershipInsurer || rows[0]?.insurer || "" });
    setError("");
    setModalOpen(true);
  }

  function openEdit(item) {
    setEditingId(item.id);
    setForm({
      insurer: item.insurer || membershipInsurer || "",
      method: item.method || "bank",
      enabled: item.enabled !== false,
      currency: item.currency || "KES",
      paybill: item.paybill || "",
      bank: item.bank || "",
      account: item.account || "",
      checkout_url: item.checkout_url || "",
      instructions: item.instructions || "",
      callback_url_hint: item.callback_url_hint || "",
      allowlist_documented: Boolean(item.allowlist_documented),
    });
    setError("");
    setModalOpen(true);
  }

  const saveMutation = useMutation({
    mutationFn: async () => {
      const payload = {
        insurer: form.insurer,
        method: form.method,
        enabled: Boolean(form.enabled),
        currency: "KES",
        instructions: form.instructions.trim(),
      };
      if (form.method === "mpesa") {
        payload.paybill = form.paybill.trim();
        payload.account = form.account.trim();
        payload.callback_url_hint = form.callback_url_hint.trim();
        payload.allowlist_documented = Boolean(form.allowlist_documented);
      }
      if (form.method === "bank") {
        payload.bank = form.bank.trim();
        payload.account = form.account.trim();
      }
      if (form.method === "card") {
        payload.checkout_url = form.checkout_url.trim();
        payload.account = form.account.trim();
        payload.callback_url_hint = form.callback_url_hint.trim();
        payload.allowlist_documented = Boolean(form.allowlist_documented);
      }
      if (editingId) return (await api.patch(`/payments/insurer-settings/${editingId}/`, payload)).data;
      return (await api.post("/payments/insurer-settings/", payload)).data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["insurer-payment-settings"] });
      queryClient.invalidateQueries({ queryKey: ["direct-payment-methods"] });
      toast.push(editingId ? "Payment setting updated. Platform review is required." : "Payment setting created. Platform review is required.", "success");
      setModalOpen(false);
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const deleteMutation = useMutation({
    mutationFn: async (id) => api.delete(`/payments/insurer-settings/${id}/`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["insurer-payment-settings"] });
      queryClient.invalidateQueries({ queryKey: ["direct-payment-methods"] });
      toast.push("Payment setting removed.", "success");
    },
    onError: (err) => toast.push(getErrorMessage(err), "error"),
  });

  function submit(event) {
    event.preventDefault();
    setError("");
    if (!form.insurer) return setError("Insurer is required.");
    if (!form.instructions.trim()) return setError("Public instructions are required.");
    if (form.method === "mpesa" && (!form.paybill.trim() || !form.account.trim())) return setError("Paybill and account reference are required.");
    if (form.method === "bank" && (!form.bank.trim() || !form.account.trim())) return setError("Bank and account are required.");
    if (form.method === "card" && (!form.checkout_url.trim() || !form.account.trim())) return setError("Checkout URL and merchant account are required.");
    saveMutation.mutate();
  }

  if (settingsQuery.isLoading) return <PageLoader label="Loading payment settings…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Provider operations"
        title="Direct payment settings"
        description="Configure the insurer-owned bank, M-Pesa and card destinations used for direct premium collection."
        actions={<Button icon={Plus} onClick={openCreate}>Add payment method</Button>}
      />

      {settingsQuery.isError && <div className="mb-5"><Alert title="Could not load payment settings">{getErrorMessage(settingsQuery.error)}</Alert></div>}

      <div className="mb-5 rounded-2xl border border-emerald-200 bg-emerald-50/60 p-4 text-xs text-emerald-900">
        <div className="flex items-center gap-2 font-semibold"><ShieldCheck className="h-4 w-4" /> Secret-safe display</div>
        <p className="mt-1 leading-relaxed">Only public destinations and verification state are shown. Raw credentials and vault references are never accepted here.</p>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {rows.length ? rows.map((item) => {
          const method = item.method || item.method_type;
          const active = item.enabled ?? item.is_active;
          const hiddenReference = Boolean(item.account_reference_masked || item.account_reference_last4 || item.has_account_reference);
          return (
            <div key={item.id} className="surface p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><CreditCard className="h-5 w-5" /></span>
                  <div>
                    <p className="text-sm font-bold text-ink-900">{item.account_name || METHOD_LABELS[method] || method || "Payment method"}</p>
                    <p className="mt-0.5 text-xs text-ink-400">{item.insurer_name || "Insurer"}{item.currency ? ` · ${item.currency}` : ""}</p>
                  </div>
                </div>
                <div className="text-right">
                  <StatusBadge status={item.status || item.verification_status} />
                  <div className="mt-1"><Badge tone={active !== false ? "green" : "gray"}>{active !== false ? "Active" : "Inactive"}</Badge></div>
                </div>
              </div>
              <div className="mt-4 space-y-2 text-xs text-ink-600">
                {item.bank && <div className="flex justify-between rounded-xl bg-ink-50 px-3 py-2"><span>Bank</span><span className="font-semibold text-ink-800">{item.bank}</span></div>}
                {item.paybill && <div className="flex justify-between rounded-xl bg-ink-50 px-3 py-2"><span>Paybill</span><span className="font-semibold text-ink-800">{item.paybill}</span></div>}
                {item.checkout_url && <div className="rounded-xl bg-ink-50 px-3 py-2"><span className="block text-ink-400">Checkout URL</span><span className="break-all font-semibold text-ink-800">{item.checkout_url}</span></div>}
                {hiddenReference && <div className="flex justify-between rounded-xl bg-ink-50 px-3 py-2"><span>Account reference</span><span className="font-semibold text-ink-800">Hidden</span></div>}
                {!hiddenReference && item.account && <div className="flex justify-between rounded-xl bg-ink-50 px-3 py-2"><span>Account reference</span><span className="font-semibold text-ink-800">{mask(item.account)}</span></div>}
                {item.callback_ip_allowlist?.length > 0 && <div className="rounded-xl bg-ink-50 px-3 py-2"><span className="block text-ink-400">Callback IPs</span><span className="font-semibold text-ink-800">{item.callback_ip_allowlist.join(", ")}</span></div>}
                {item.instructions && <p className="leading-relaxed text-ink-500">{item.instructions}</p>}
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" onClick={() => openEdit(item)}>Edit</Button>
                <Button size="sm" variant="danger-soft" icon={Trash2} loading={deleteMutation.isPending} onClick={() => deleteMutation.mutate(item.id)}>Remove</Button>
              </div>
            </div>
          );
        }) : (
          <div className="lg:col-span-2">
            <EmptyState icon={Building2} title="No payment settings configured" description="Add a direct payment method so customers can see insurer-approved payment instructions." action={<Button icon={Plus} onClick={openCreate}>Add payment method</Button>} />
          </div>
        )}
      </div>

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editingId ? "Edit payment setting" : "Add payment setting"} description="Changes require platform verification before customers can use this destination." footer={<><Button variant="secondary" onClick={() => setModalOpen(false)}>Cancel</Button><Button onClick={submit} loading={saveMutation.isPending} icon={Save}>Save</Button></>}>
        <form onSubmit={submit} className="space-y-4">
          {error && <Alert>{error}</Alert>}
          <Input label="Insurer ID" required value={form.insurer} onChange={(event) => setForm((current) => ({ ...current, insurer: event.target.value }))} />
          <Select label="Method" value={form.method} onChange={(event) => setForm((current) => ({ ...current, method: event.target.value }))} options={METHOD_OPTIONS} />
          {form.method === "mpesa" && <>
            <Input label="Paybill" required value={form.paybill} onChange={(event) => setForm((current) => ({ ...current, paybill: event.target.value }))} />
            <Input label="Account reference" required value={form.account} onChange={(event) => setForm((current) => ({ ...current, account: event.target.value }))} />
          </>}
          {form.method === "bank" && <>
            <Input label="Bank" required value={form.bank} onChange={(event) => setForm((current) => ({ ...current, bank: event.target.value }))} />
            <Input label="Account" required value={form.account} onChange={(event) => setForm((current) => ({ ...current, account: event.target.value }))} />
          </>}
          {form.method === "card" && <>
            <Input label="HTTPS checkout URL" required value={form.checkout_url} onChange={(event) => setForm((current) => ({ ...current, checkout_url: event.target.value }))} />
            <Input label="Public merchant account" required value={form.account} onChange={(event) => setForm((current) => ({ ...current, account: event.target.value }))} />
          </>}
          <Input label="Public instructions" required value={form.instructions} onChange={(event) => setForm((current) => ({ ...current, instructions: event.target.value }))} />
          {(form.method === "mpesa" || form.method === "card") && <>
            <Input label="Callback URL hint" value={form.callback_url_hint} onChange={(event) => setForm((current) => ({ ...current, callback_url_hint: event.target.value }))} />
            <label className="flex items-center gap-2 text-sm text-ink-700"><input type="checkbox" checked={form.allowlist_documented} onChange={(event) => setForm((current) => ({ ...current, allowlist_documented: event.target.checked }))} /> Callback allowlist documented</label>
          </>}
          <label className="flex items-center gap-2 text-sm text-ink-700"><input type="checkbox" checked={form.enabled} onChange={(event) => setForm((current) => ({ ...current, enabled: event.target.checked }))} /> Enabled after verification</label>
        </form>
      </Modal>
    </div>
  );
}
