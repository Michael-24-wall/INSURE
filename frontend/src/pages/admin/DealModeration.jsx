import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Package, Send, ShieldCheck, ShieldX, XCircle } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useToast } from "../../context/ToastContext";
import { formatCurrency, formatDate, titleize } from "../../lib/format";
import { Alert, Badge, Button, Input, Modal, PageHeader, PageLoader, StatusBadge, Tabs, Textarea } from "../../components/ui";

const FILTERS = ["submitted", "under_review", "approved", "published", "information_required", "rejected", "suspended", "expired", ""];
const REASON_REQUIRED = ["reject", "suspend", "request_information", "expire"];

export default function AdminDealModeration() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [status, setStatus] = useState("submitted");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState(null);
  const [modal, setModal] = useState(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  const deals = useQuery({
    queryKey: ["admin-product-deals", { status, search }],
    queryFn: async () => (await api.get(`/product-deals/?page_size=100&ordering=-created_at${status ? `&status=${status}` : ""}${search ? `&search=${encodeURIComponent(search)}` : ""}`)).data,
  });

  const action = useMutation({
    mutationFn: async ({ deal, name }) => (await api.post(`/product-deals/${deal.id}/${name}/`, { reason })).data,
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["admin-product-deals"] });
      queryClient.invalidateQueries({ queryKey: ["product-deals"] });
      toast.push(`Deal ${variables.name.replace(/_/g, " ")}.`, "success");
      setModal(null);
      setSelected(null);
      setReason("");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const rows = listData(deals.data);

  function open(deal, name) {
    setError("");
    setSelected(deal);
    setReason("");
    setModal(name);
  }

  function submit(event) {
    event.preventDefault();
    setError("");
    if (REASON_REQUIRED.includes(modal) && !reason.trim()) {
      setError("Provide a reason for this action.");
      return;
    }
    action.mutate({ deal: selected, name: modal });
  }

  return (
    <div>
      <PageHeader
        eyebrow="Platform moderation"
        title="Deal approvals"
        description="Review insurer promotions before they reach the public marketplace. A deal only appears when its product is published, authorised and the promotional period is active."
        actions={<Badge tone="amber"><ShieldCheck className="mr-1 h-3 w-3" /> Review queue</Badge>}
      />

      <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <Tabs active={status} onChange={setStatus} tabs={FILTERS.map((value) => ({ value, label: value ? titleize(value) : "All" }))} />
        <Input placeholder="Search deals" value={search} onChange={(event) => setSearch(event.target.value)} className="w-full lg:w-72" />
      </div>

      {deals.isLoading ? <PageLoader /> : deals.isError ? <Alert>Could not load product deals.</Alert> : rows.length ? (
        <div className="grid gap-4 xl:grid-cols-2">
          {rows.map((deal) => (
            <div key={deal.id} className="surface p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><Package className="h-5 w-5" /></span>
                  <div>
                    <p className="font-display text-sm font-bold text-ink-950">{deal.title}</p>
                    <p className="mt-0.5 text-[10px] text-ink-400">{deal.insurer_name} · {deal.product_name}</p>
                  </div>
                </div>
                <StatusBadge status={deal.status} />
              </div>
              <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
                <div><p className="text-[10px] uppercase tracking-wide text-ink-400">Discount</p><p className="mt-1 font-semibold text-ink-800">{deal.discount_type === "percentage" ? `${Number(deal.discount_value)}%` : formatCurrency(deal.discount_value)}</p></div>
                <div><p className="text-[10px] uppercase tracking-wide text-ink-400">Period</p><p className="mt-1 font-semibold text-ink-800">{formatDate(deal.starts_at)} – {formatDate(deal.ends_at)}</p></div>
              </div>
              {deal.rejection_reason && <p className="mt-3 rounded-lg bg-red-50 p-2 text-[10px] text-red-700">{deal.rejection_reason}</p>}
              <div className="mt-4 flex flex-wrap justify-end gap-2 border-t border-ink-100 pt-4">
                {deal.status === "submitted" && <Button size="sm" variant="secondary" onClick={() => open(deal, "start_review")}>Start review</Button>}
                {["submitted", "under_review"].includes(deal.status) && <Button size="sm" variant="secondary" onClick={() => open(deal, "request_information")}>Request information</Button>}
                {["submitted", "under_review"].includes(deal.status) && <Button size="sm" icon={CheckCircle2} onClick={() => open(deal, "approve")}>Approve</Button>}
                {deal.status === "approved" && <Button size="sm" icon={Send} onClick={() => open(deal, "publish")}>Publish</Button>}
                {["submitted", "under_review"].includes(deal.status) && <Button size="sm" variant="danger-soft" icon={XCircle} onClick={() => open(deal, "reject")}>Reject</Button>}
                {["approved", "published"].includes(deal.status) && <Button size="sm" variant="danger-soft" icon={ShieldX} onClick={() => open(deal, "suspend")}>Suspend</Button>}
                {["approved", "published", "suspended"].includes(deal.status) && <Button size="sm" variant="secondary" onClick={() => open(deal, "expire")}>Expire</Button>}
              </div>
            </div>
          ))}
        </div>
      ) : <div className="surface p-12 text-center"><Package className="mx-auto h-9 w-9 text-ink-300" /><p className="mt-3 text-sm font-bold text-ink-800">Nothing in this queue</p><p className="mt-1 text-xs text-ink-400">Deals submitted by verified insurers will appear here.</p></div>}

      <Modal
        open={Boolean(modal)}
        onClose={() => setModal(null)}
        title={titleize(modal || "")}
        description={selected?.title}
        footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button onClick={submit} loading={action.isPending} variant={["reject", "suspend", "expire"].includes(modal) ? "danger" : "primary"}>{titleize(modal || "")}</Button></>}
      >
        <form onSubmit={submit} className="space-y-4">
          {error && <Alert>{error}</Alert>}
          {modal === "approve" && <Alert tone="info">Approval confirms the promotion passed platform review. Publishing makes it publicly visible only while the underlying product remains published and authorised.</Alert>}
          {modal === "start_review" && <Alert tone="info">Move this deal into active review.</Alert>}
          {REASON_REQUIRED.includes(modal) && <Textarea label="Reason" required value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Explain the decision and any corrective action required." />}
          {!REASON_REQUIRED.includes(modal) && <Textarea label="Note (optional)" value={reason} onChange={(event) => setReason(event.target.value)} />}
        </form>
      </Modal>
    </div>
  );
}
