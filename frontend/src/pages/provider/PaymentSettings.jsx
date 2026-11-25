import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, CreditCard, Eye, EyeOff, Plus, Save, ShieldCheck, Trash2 } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { Alert, Badge, Button, EmptyState, Input, Modal, PageHeader, PageLoader, Select, StatusBadge } from "../../components/ui";

const METHOD_OPTIONS = [
  { value: "bank_transfer", label: "Bank transfer" },
  { value: "mpesa_paybill", label: "M-Pesa Paybill" },
  { value: "mpesa_till", label: "M-Pesa Till" },
  { value: "card", label: "Card" },
  { value: "other", label: "Other" },
];

const emptyForm = { insurer: "", method_type: "bank_transfer", account_name: "", account_reference: "", instructions: "", is_active: true };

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
  const [revealed, setRevealed] = useState({});
  const [error, setError] = useState("");

  const settingsQuery = useQuery({
    queryKey: ["insurer-payment-settings"],
    queryFn: async () => (await api.get("/payments/insurer-settings/?page_size=100")).data,
  });

  const rows = useMemo(() => listData(settingsQuery.data), [settingsQuery.data]);

  useEffect(() => {
    if (!editingId && membershipInsurer && !form.insurer) setForm((c) => ({ ...c, insurer: membershipInsurer }));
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
      method_type: item.method_type || item.payment_method || "bank_transfer",
      account_name: item.account_name || item.label || "",
      account_reference: "",
      instructions: item.instructions || item.description || "",
      is_active: item.is_active !== false,
    });
    setError("");
    setModalOpen(true);
  }

  const saveMutation = useMutation({
    mutationFn: async () => {
      const payload = {
        insurer: form.insurer,
        method_type: form.method_type,
        account_name: form.account_name.trim(),
        instructions: form.instructions.trim(),
        is_active: Boolean(form.is_active),
      };
      if (form.account_reference.trim()) payload.account_reference = form.account_reference.trim();
      if (editingId) return (await api.patch(`/payments/insurer-settings/${editingId}/`, payload)).data;
      return (await api.post("/payments/insurer-settings/", payload)).data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["insurer-payment-settings"] });
      toast.push(editingId ? "Payment setting updated." : "Payment setting created.", "success");
      setModalOpen(false);
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const deleteMutation = useMutation({
    mutationFn: async (id) => api.delete(`/payments/insurer-settings/${id}/`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["insurer-payment-settings"] });
      toast.push("Payment setting removed.", "success");
    },
    onError: (err) => toast.push(getErrorMessage(err), "error"),
  });

  function submit(event) {
    event.preventDefault();
    setError("");
    if (!form.insurer) return setError("Insurer is required.");
    if (!form.account_name.trim()) return setError("Account name is required.");
    if (!editingId && !form.account_reference.trim()) return setError("Account reference is required.");
    saveMutation.mutate();
  }

  if (settingsQuery.isLoading) return <PageLoader label="Loading payment settings…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Provider operations"
        title="Direct payment settings"
        description="Configure insurer payment methods shown for direct payments. Sensitive account references are never displayed in full."
        actions={<Button icon={Plus} onClick={openCreate}>Add payment method</Button>}
      />

      {settingsQuery.isError && <div className="mb-5"><Alert title="Could not load payment settings">{getErrorMessage(settingsQuery.error)}</Alert></div>}

      <div className="mb-5 rounded-2xl border border-emerald-200 bg-emerald-50/60 p-4 text-xs text-emerald-900">
        <div className="flex items-center gap-2 font-semibold"><ShieldCheck className="h-4 w-4" /> Secret-safe display</div>
        <p className="mt-1 leading-relaxed">Only public verification state and masked references are shown. Raw credentials or full account secrets are never rendered.</p>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {rows.length ? rows.map((item) => {
          const publicState = item.verification_status || item.status || (item.is_verified ? "verified" : "pending_verification");
          const hasReference = Boolean(item.account_reference_masked || item.account_reference_last4 || item.has_account_reference);
          const showMasked = revealed[item.id];
          const maskedValue = item.account_reference_masked || mask(item.account_reference_last4);
          return (
            <div key={item.id} className="surface p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><CreditCard className="h-5 w-5" /></span>
                  <div>
                    <p className="text-sm font-bold text-ink-900">{item.account_name || item.label || "Payment method"}</p>
                    <p className="mt-0.5 text-xs text-ink-400">{item.insurer_name || "Insurer"} · {METHOD_OPTIONS.find((m) => m.value === (item.method_type || item.payment_method))?.label || item.method_type || "Method"}</p>
                  </div>
                </div>
                <StatusBadge status={publicState} />
              </div>
              <div className="mt-4 space-y-2 text-xs text-ink-600">
                <div className="flex items-center justify-between rounded-xl bg-ink-50 px-3 py-2">
                  <span>Account reference</span>
                  <span className="font-semibold text-ink-800">{hasReference ? (showMasked ? maskedValue : "Hidden") : "Not provided"}</span>
                </div>
                {item.instructions && <p className="leading-relaxed text-ink-500">{item.instructions}</p>}
                <div className="flex items-center gap-2">
                  <Badge tone={item.is_active === false ? "gray" : "green"}>{item.is_active === false ? "Inactive" : "Active"}</Badge>
                </div>
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                {hasReference && (
                  <Button size="sm" variant="secondary" icon={showMasked ? EyeOff : Eye} onClick={() => setRevealed((c) => ({ ...c, [item.id]: !c[item.id] }))}>
                    {showMasked ? "Hide" : "Show masked"}
                  </Button>
                )}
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

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editingId ? "Edit payment setting" : "Add payment setting"} description="Account references are stored securely; only masked/public verification state is shown in the UI." footer={<><Button variant="secondary" onClick={() => setModalOpen(false)}>Cancel</Button><Button onClick={submit} loading={saveMutation.isPending} icon={Save}>Save</Button></>}>
        <form onSubmit={submit} className="space-y-4">
          {error && <Alert>{error}</Alert>}
          <Input label="Insurer ID" required value={form.insurer} onChange={(e) => setForm((c) => ({ ...c, insurer: e.target.value }))} hint="Use the insurer organization identifier for this setting." />
          <Select label="Method type" value={form.method_type} onChange={(e) => setForm((c) => ({ ...c, method_type: e.target.value }))} options={METHOD_OPTIONS} />
          <Input label="Account name" required value={form.account_name} onChange={(e) => setForm((c) => ({ ...c, account_name: e.target.value }))} />
          <Input label={editingId ? "New account reference (optional)" : "Account reference"} type="password" required={!editingId} value={form.account_reference} onChange={(e) => setForm((c) => ({ ...c, account_reference: e.target.value }))} hint={editingId ? "Leave blank to keep the existing reference. Never displayed in full." : "Stored securely and never displayed in full."} />
          <Input label="Instructions" value={form.instructions} onChange={(e) => setForm((c) => ({ ...c, instructions: e.target.value }))} />
          <label className="flex items-center gap-2 text-sm text-ink-700"><input type="checkbox" checked={form.is_active} onChange={(e) => setForm((c) => ({ ...c, is_active: e.target.checked }))} /> Active</label>
        </form>
      </Modal>
    </div>
  );
}
