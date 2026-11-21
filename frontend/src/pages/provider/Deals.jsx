import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Pencil, Plus, Send, Tag, Trash2 } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useToast } from "../../context/ToastContext";
import { formatCurrency, formatDate } from "../../lib/format";
import { Alert, Badge, Button, Input, Modal, PageLoader, PageHeader, Select, StatusBadge, Textarea } from "../../components/ui";

const emptyDeal = { product: "", title: "", description: "", discount_type: "percentage", discount_value: "", starts_at: "", ends_at: "" };

function localInput(value) {
  if (!value) return "";
  const date = new Date(value);
  const offset = date.getTimezoneOffset();
  return new Date(date.getTime() - offset * 60000).toISOString().slice(0, 16);
}

export default function ProviderDeals() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [form, setForm] = useState(emptyDeal);
  const [editing, setEditing] = useState(null);
  const [selected, setSelected] = useState(null);
  const [modal, setModal] = useState(null);
  const [error, setError] = useState("");

  const deals = useQuery({
    queryKey: ["product-deals", "provider"],
    queryFn: async () => (await api.get("/product-deals/?page_size=100&ordering=-created_at")).data,
  });
  const products = useQuery({
    queryKey: ["products", "provider", "deals"],
    queryFn: async () => (await api.get("/products/?page_size=200&status=published")).data,
  });

  const rows = listData(deals.data);
  const productRows = listData(products.data);

  const save = useMutation({
    mutationFn: async () => {
      const payload = {
        ...form,
        discount_value: form.discount_value,
        starts_at: new Date(form.starts_at).toISOString(),
        ends_at: new Date(form.ends_at).toISOString(),
      };
      if (editing) return (await api.patch(`/product-deals/${editing.id}/`, payload)).data;
      return (await api.post("/product-deals/", payload)).data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["product-deals"] });
      toast.push(editing ? "Deal updated." : "Deal created as a draft.", "success");
      setModal(null);
      setEditing(null);
      setForm(emptyDeal);
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const action = useMutation({
    mutationFn: async ({ deal, name }) => (await api.post(`/product-deals/${deal.id}/${name}/`)).data,
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["product-deals"] });
      toast.push(`Deal ${variables.name === "submit" ? "submitted for review" : "withdrawn"}.`, "success");
      setModal(null);
      setSelected(null);
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const remove = useMutation({
    mutationFn: async (deal) => api.delete(`/product-deals/${deal.id}/`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["product-deals"] });
      toast.push("Deal withdrawn.", "success");
      setModal(null);
      setSelected(null);
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  function openCreate() {
    setError("");
    setEditing(null);
    setForm({ ...emptyDeal, product: productRows[0]?.id || "" });
    setModal("form");
  }

  function openEdit(deal) {
    setError("");
    setEditing(deal);
    setForm({
      product: deal.product,
      title: deal.title,
      description: deal.description || "",
      discount_type: deal.discount_type,
      discount_value: deal.discount_value,
      starts_at: localInput(deal.starts_at),
      ends_at: localInput(deal.ends_at),
    });
    setModal("form");
  }

  function submit(event) {
    event.preventDefault();
    setError("");
    save.mutate();
  }

  if (deals.isLoading || products.isLoading) return <PageLoader />;

  return (
    <div>
      <PageHeader
        eyebrow="Promotions"
        title="Product deals"
        description="Create time-bound promotions for published products. Every deal must be reviewed and approved before it appears publicly."
        actions={<Button icon={Plus} onClick={openCreate} disabled={!productRows.length}>New deal</Button>}
      />

      {error && modal === null && <div className="mb-5"><Alert>{error}</Alert></div>}
      {!productRows.length && <div className="mb-5"><Alert tone="warning">Publish at least one product before creating a deal.</Alert></div>}

      {rows.length ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {rows.map((deal) => (
            <div key={deal.id} className="surface flex flex-col p-5">
              <div className="flex items-start justify-between gap-3">
                <span className="grid h-10 w-10 place-items-center rounded-xl bg-accent-50 text-accent-700"><Tag className="h-5 w-5" /></span>
                <div className="flex items-center gap-1.5">
                  <StatusBadge status={deal.status} />
                  {["draft", "rejected", "information_required", "withdrawn"].includes(deal.status) && <button onClick={() => openEdit(deal)} className="rounded-lg p-1.5 text-ink-400 hover:bg-ink-50 hover:text-ink-900" aria-label="Edit deal"><Pencil className="h-3.5 w-3.5" /></button>}
                  {deal.status !== "withdrawn" && <button onClick={() => { setSelected(deal); setError(""); setModal("delete"); }} className="rounded-lg p-1.5 text-ink-400 hover:bg-red-50 hover:text-red-600" aria-label="Withdraw deal"><Trash2 className="h-3.5 w-3.5" /></button>}
                </div>
              </div>
              <p className="mt-4 font-display text-base font-bold text-ink-950">{deal.title}</p>
              <p className="mt-1 text-xs text-ink-400">{deal.product_name}</p>
              <p className="mt-3 text-sm font-bold text-accent-700">{deal.discount_type === "percentage" ? `${Number(deal.discount_value)}% off` : `${formatCurrency(deal.discount_value)} off`}</p>
              <p className="mt-3 flex items-center gap-1.5 text-[11px] text-ink-400"><CalendarClock className="h-3.5 w-3.5" /> {formatDate(deal.starts_at)} – {formatDate(deal.ends_at)}</p>
              {deal.rejection_reason && <p className="mt-3 rounded-lg bg-red-50 p-2 text-[10px] text-red-700">{deal.rejection_reason}</p>}
              <div className="mt-auto flex gap-2 pt-5">
                {["draft", "rejected", "information_required", "withdrawn"].includes(deal.status) && <Button size="sm" icon={Send} onClick={() => { setSelected(deal); action.mutate({ deal, name: "submit" }); }} loading={action.isPending}>Submit for review</Button>}
                {deal.status === "submitted" && <Button size="sm" variant="secondary" onClick={() => { setSelected(deal); action.mutate({ deal, name: "withdraw" }); }}>Withdraw</Button>}
                {deal.status === "published" && <Badge tone="green">Live until {formatDate(deal.ends_at)}</Badge>}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="surface p-12 text-center"><Tag className="mx-auto h-9 w-9 text-ink-300" /><p className="mt-3 text-sm font-bold text-ink-800">No deals yet</p><p className="mt-1 text-xs text-ink-400">Create a promotion for one of your published products.</p><Button className="mt-4" icon={Plus} onClick={openCreate} disabled={!productRows.length}>New deal</Button></div>
      )}

      <Modal
        open={modal === "form"}
        onClose={() => setModal(null)}
        title={editing ? "Edit deal" : "New product deal"}
        wide
        footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button onClick={submit} loading={save.isPending}>{editing ? "Save changes" : "Create draft"}</Button></>}
      >
        <form onSubmit={submit} className="space-y-4">
          {error && <Alert>{error}</Alert>}
          <Select label="Published product" required value={form.product} onChange={(event) => setForm((current) => ({ ...current, product: event.target.value }))} options={productRows.map((product) => ({ value: product.id, label: product.name }))} placeholder="Choose a product" />
          <Input label="Deal title" required value={form.title} onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))} placeholder="e.g. Comprehensive cover launch offer" />
          <Textarea label="Description" value={form.description} onChange={(event) => setForm((current) => ({ ...current, description: event.target.value }))} placeholder="Explain the offer and any conditions." />
          <div className="grid gap-4 sm:grid-cols-2">
            <Select label="Discount type" value={form.discount_type} onChange={(event) => setForm((current) => ({ ...current, discount_type: event.target.value }))} options={[{ value: "percentage", label: "Percentage" }, { value: "fixed", label: "Fixed amount (KES)" }]} />
            <Input label={form.discount_type === "percentage" ? "Discount (%)" : "Discount (KES)"} type="number" step="0.01" min="0.01" required value={form.discount_value} onChange={(event) => setForm((current) => ({ ...current, discount_value: event.target.value }))} />
            <Input label="Starts" type="datetime-local" required value={form.starts_at} onChange={(event) => setForm((current) => ({ ...current, starts_at: event.target.value }))} />
            <Input label="Ends" type="datetime-local" required value={form.ends_at} onChange={(event) => setForm((current) => ({ ...current, ends_at: event.target.value }))} />
          </div>
          <Alert tone="info">Deals are created as drafts. Submit for platform review; only approved and scheduled deals appear publicly.</Alert>
        </form>
      </Modal>

      <Modal
        open={modal === "delete"}
        onClose={() => setModal(null)}
        title="Withdraw deal"
        footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button variant="danger" onClick={() => remove.mutate(selected)} loading={remove.isPending}>Withdraw deal</Button></>}
      >
        <p className="text-sm text-ink-600">Withdraw <strong>{selected?.title}</strong>? It will immediately stop appearing in the public marketplace.</p>
      </Modal>
    </div>
  );
}
