import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Package, Send, ShieldCheck, ShieldX, XCircle } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useToast } from "../../context/ToastContext";
import { formatDate, formatCurrency, titleize } from "../../lib/format";
import { Alert, Badge, Button, Input, Modal, PageHeader, PageLoader, StatusBadge, Tabs, Textarea } from "../../components/ui";

const FILTERS = ["submitted", "under_review", "approved", "published", "information_required", "rejected", "suspended", "expired", ""];

export default function AdminProductModeration() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [status, setStatus] = useState("submitted");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState(null);
  const [modal, setModal] = useState(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  const products = useQuery({
    queryKey: ["admin-products", { status, search }],
    queryFn: async () => (await api.get(`/products/?page_size=100&ordering=-created_at${status ? `&status=${status}` : ""}${search ? `&search=${encodeURIComponent(search)}` : ""}`)).data,
  });

  const action = useMutation({
    mutationFn: async ({ product, name }) => (await api.post(`/products/${product.id}/${name}/`, { reason })).data,
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["admin-products"] });
      toast.push(`Product ${variables.name.replace(/_/g, " ")}.`, "success");
      setModal(null);
      setSelected(null);
      setReason("");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const rows = listData(products.data);

  function open(product, name) {
    setError("");
    setSelected(product);
    setReason("");
    setModal(name);
  }

  function submit(event) {
    event.preventDefault();
    setError("");
    if (["reject", "suspend", "request_information", "expire"].includes(modal) && !reason.trim()) {
      setError("Provide a reason for this action.");
      return;
    }
    action.mutate({ product: selected, name: modal });
  }

  return (
    <div>
      <PageHeader
        eyebrow="Platform moderation"
        title="Product approvals"
        description="Review provider products before they reach the public marketplace. Only approved and published products from authorised insurers are visible to customers."
        actions={<Badge tone="amber"><ShieldCheck className="mr-1 h-3 w-3" /> Review queue</Badge>}
      />

      <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <Tabs active={status} onChange={setStatus} tabs={FILTERS.map((value) => ({ value, label: value ? titleize(value) : "All" }))} />
        <Input placeholder="Search products" value={search} onChange={(event) => setSearch(event.target.value)} className="w-full lg:w-72" />
      </div>

      {products.isLoading ? <PageLoader /> : products.isError ? <Alert>Could not load products.</Alert> : rows.length ? (
        <div className="grid gap-4 xl:grid-cols-2">
          {rows.map((product) => (
            <div key={product.id} className="surface p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><Package className="h-5 w-5" /></span>
                  <div><p className="font-display text-sm font-bold text-ink-950">{product.name}</p><p className="mt-0.5 text-[10px] text-ink-400">{product.insurer_name} · {product.line_name || product.category}</p></div>
                </div>
                <StatusBadge status={product.status} />
              </div>
              <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
                <div><p className="text-[10px] uppercase tracking-wide text-ink-400">Code</p><p className="mt-1 font-semibold text-ink-800">{product.code}</p></div>
                <div><p className="text-[10px] uppercase tracking-wide text-ink-400">Minimum premium</p><p className="mt-1 font-semibold text-ink-800">{formatCurrency(product.minimum_premium)}</p></div>
                <div><p className="text-[10px] uppercase tracking-wide text-ink-400">Version</p><p className="mt-1 font-semibold text-ink-800">v{product.version}</p></div>
                <div><p className="text-[10px] uppercase tracking-wide text-ink-400">Updated</p><p className="mt-1 font-semibold text-ink-800">{formatDate(product.updated_at)}</p></div>
              </div>
              <p className="mt-3 line-clamp-2 text-xs text-ink-500">{product.description || "No description."}</p>
              {product.rejection_reason && <p className="mt-3 rounded-lg bg-red-50 p-2 text-[10px] text-red-700">{product.rejection_reason}</p>}
              <div className="mt-4 flex flex-wrap justify-end gap-2 border-t border-ink-100 pt-4">
                {product.status === "submitted" && <Button size="sm" variant="secondary" onClick={() => open(product, "start_review")}>Start review</Button>}
                {["submitted", "under_review"].includes(product.status) && <Button size="sm" icon={CheckCircle2} onClick={() => open(product, "approve")}>Approve</Button>}
                {product.status === "approved" && <Button size="sm" icon={Send} onClick={() => open(product, "publish")}>Publish</Button>}
                {["submitted", "under_review"].includes(product.status) && <Button size="sm" variant="secondary" onClick={() => open(product, "request_information")}>Request information</Button>}
                {["submitted", "under_review"].includes(product.status) && <Button size="sm" variant="danger-soft" icon={XCircle} onClick={() => open(product, "reject")}>Reject</Button>}
                {["published", "approved"].includes(product.status) && <Button size="sm" variant="danger-soft" icon={ShieldX} onClick={() => open(product, "suspend")}>Suspend</Button>}
                {["approved", "published", "suspended"].includes(product.status) && <Button size="sm" variant="secondary" onClick={() => open(product, "expire")}>Expire</Button>}
                {["approved", "published", "suspended"].includes(product.status) && <Button size="sm" variant="danger-soft" onClick={() => open(product, "withdraw")}>Withdraw</Button>}
              </div>
            </div>
          ))}
        </div>
      ) : <div className="surface p-12 text-center"><Package className="mx-auto h-9 w-9 text-ink-300" /><p className="mt-3 text-sm font-bold text-ink-800">Nothing in this queue</p><p className="mt-1 text-xs text-ink-400">Products submitted by verified insurers will appear here.</p></div>}

      <Modal
        open={Boolean(modal)}
        onClose={() => setModal(null)}
        title={titleize(modal || "")}
        description={selected?.name}
        footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button onClick={submit} loading={action.isPending} variant={["reject", "suspend", "expire"].includes(modal) ? "danger" : "primary"}>{titleize(modal || "")}</Button></>}
      >
        <form onSubmit={submit} className="space-y-4">
          {error && <Alert>{error}</Alert>}
          {modal === "approve" && <Alert tone="info">Approval confirms the product passed platform review. Publish it to make it visible in the public marketplace, provided the insurer and class remain authorised.</Alert>}
          {modal === "publish" && <Alert tone="info">Publishing makes this product publicly discoverable and available for motor quotations where pricing is calculated.</Alert>}
          {modal === "start_review" && <Alert tone="info">Move this product into active review. You can then verify details and approve or reject it.</Alert>}
          {modal === "request_information" && <Alert tone="warning">The product returns to the provider for correction. It will not be publicly visible until resubmitted and approved.</Alert>}
          {modal === "expire" && <Alert tone="warning">Expiry removes public visibility and requires a renewed, authorised product before it can be published again.</Alert>}
          {["reject", "suspend", "request_information", "expire"].includes(modal) && <Textarea label="Reason" required value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Explain the decision and what the provider must correct." />}
          {["publish", "approve", "start_review", "withdraw"].includes(modal) && <Textarea label="Note (optional)" value={reason} onChange={(event) => setReason(event.target.value)} />}
        </form>
      </Modal>
    </div>
  );
}
