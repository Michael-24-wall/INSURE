import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, FileSearch, GitCompareArrows, Plus, Send, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import api, { getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { formatCurrency, formatDate, titleize } from "../../lib/format";
import { Alert, Button, EmptyState, Input, Modal, PageHeader, StatusBadge, Tabs, Textarea } from "../../components/ui";
import { DataTable } from "../../components/DataTable";
import { readQuoteCompareIds, toggleQuoteCompareId, writeQuoteCompareIds } from "./DynamicQuotationCompare";

const STATUS_TABS = [
  { value: "", label: "All" },
  { value: "pending_review", label: "Awaiting review" },
  { value: "under_review", label: "In review" },
  { value: "quoted", label: "Quoted" },
  { value: "converted", label: "Converted" },
  { value: "declined", label: "Declined" },
  { value: "withdrawn", label: "Withdrawn" },
];

const EMPTY_PREMIUM = { final_premium: "", currency: "KES", notes: "" };

export default function DynamicQuotationReview() {
  const { user } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const isCustomer = user?.role === "customer";
  const isInsurer = ["provider_admin", "provider_staff"].includes(user?.role);
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [compareIds, setCompareIds] = useState(readQuoteCompareIds);
  const [modal, setModal] = useState(null);
  const [premium, setPremium] = useState(EMPTY_PREMIUM);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  const query = useQuery({
    queryKey: ["dynamic-quotations", status],
    queryFn: async () => (await api.get(`/dynamic-quotation/quotations/?page_size=100${status ? `&status=${status}` : ""}`)).data,
  });

  const action = useMutation({
    mutationFn: async ({ id, name, payload }) => (await api.post(`/dynamic-quotation/quotations/${id}/${name}/`, payload || {})).data,
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["dynamic-quotations"] });
      queryClient.invalidateQueries({ queryKey: ["dynamic-quotation"] });
      toast.push(variables.message || "Quotation updated.", "success");
      setModal(null);
      setPremium(EMPTY_PREMIUM);
      setReason("");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const rows = useMemo(() => {
    const term = search.toLowerCase();
    return listData(query.data).filter((row) => !term || [row.reference, row.product_name, row.insurer_name, row.status].join(" ").toLowerCase().includes(term));
  }, [query.data, search]);

  function toggleCompare(id) {
    toggleQuoteCompareId(id);
    setCompareIds(readQuoteCompareIds());
  }

  function openModal(type, quotation) {
    setError("");
    setModal({ type, quotation });
    setPremium({ ...EMPTY_PREMIUM, currency: quotation.currency || "KES" });
    setReason("");
  }

  function submit(event) {
    event.preventDefault();
    setError("");
    if (!modal) return;
    if (modal.type === "quote" && (!premium.final_premium || !premium.currency)) {
      setError("Enter a final premium and three-letter currency.");
      return;
    }
    if (modal.type === "decline" && !reason.trim()) {
      setError("Provide a reason for declining this quotation.");
      return;
    }
    const payload = modal.type === "quote" ? { ...premium } : { reason };
    action.mutate({ id: modal.quotation.id, name: modal.type === "quote" ? "quote" : "decline", payload, message: modal.type === "quote" ? "Premium submitted." : "Quotation declined." });
  }

  return (
    <div>
      <PageHeader
        eyebrow={isCustomer ? "Your cover search" : isInsurer ? "Insurer workspace" : "Dynamic quotations"}
        title={isCustomer ? "My dynamic quotations" : isInsurer ? "Dynamic quotation review" : "Dynamic quotations"}
        description={isCustomer
          ? "Track insurer responses to questionnaire-based quotation requests and compare outcomes."
          : isInsurer
            ? "Review questionnaire-based requests, issue manual premiums and manage supporting documents."
            : "Questionnaire-based quotation requests visible to your account."}
        actions={
          <>
            {isCustomer && <Link to="/marketplace/quotations"><Button icon={Plus}>New dynamic quote</Button></Link>}
            {compareIds.length > 0 && <Link to={`/app/quotations/compare?ids=${compareIds.join(",")}`}><Button variant="secondary" icon={GitCompareArrows}>Compare ({compareIds.length})</Button></Link>}
          </>
        }
      />

      {error && <div className="mb-5"><Alert>{error}</Alert></div>}

      <div className="mb-5 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <Tabs active={status} onChange={setStatus} tabs={STATUS_TABS} />
        <Input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search reference, product or insurer" className="w-full lg:w-72" aria-label="Search dynamic quotations" />
      </div>

      <DataTable
        loading={query.isLoading}
        error={query.isError}
        onRetry={query.refetch}
        rows={rows}
        columns={[
          {
            header: "Request",
            cell: (row) => (
              <div>
                <p className="text-xs font-bold text-ink-900">{row.reference}</p>
                <p className="mt-0.5 text-[10px] text-ink-400">{formatDate(row.created_at)}</p>
              </div>
            ),
          },
          {
            header: "Product / insurer",
            cell: (row) => (
              <div>
                <p className="text-xs font-semibold text-ink-800">{row.product_name}</p>
                <p className="mt-0.5 text-[10px] text-ink-400">{row.insurer_name} · {titleize(row.category_code)}</p>
              </div>
            ),
          },
          { header: "Status", cell: (row) => <StatusBadge status={row.status} /> },
          {
            header: "Outcome",
            cell: (row) => (
              <div>
                <p className="text-xs text-ink-600">{row.message || titleize(row.status)}</p>
                {row.premium?.final_premium && <p className="mt-0.5 text-[11px] font-semibold text-ink-900">{formatCurrency(row.premium.final_premium, row.premium.currency || row.currency || "KES")}</p>}
              </div>
            ),
          },
          { header: "Expires", cell: (row) => <span className="text-xs text-ink-500">{formatDate(row.expires_at)}</span> },
          {
            header: "Compare",
            cell: (row) => <input type="checkbox" checked={compareIds.includes(row.id)} onChange={() => toggleCompare(row.id)} aria-label={`Compare ${row.reference}`} />,
          },
          {
            header: "",
            className: "text-right",
            cell: (row) => (
              <div className="flex flex-wrap justify-end gap-2">
                <Link to={`/app/quotations/${row.id}`} className="inline-flex items-center gap-1 text-xs font-bold text-brand-600 hover:underline">Details <ArrowRight className="h-3 w-3" /></Link>
                <Link to={`/app/quotations/${row.id}`} className="text-xs font-bold text-brand-600 hover:underline">Documents</Link>
                {isInsurer && ["pending_review", "under_review", "quoted"].includes(row.status) && (
                  <>
                    {row.status !== "under_review" && <Button size="sm" variant="secondary" loading={action.isPending} onClick={() => action.mutate({ id: row.id, name: "review", message: "Quotation under review." })}>Review</Button>}
                    <Button size="sm" icon={Send} onClick={() => openModal("quote", row)}>Quote</Button>
                    <Button size="sm" variant="danger-soft" onClick={() => openModal("decline", row)}>Decline</Button>
                  </>
                )}
              </div>
            ),
          },
        ]}
        empty={
          <EmptyState
            icon={FileSearch}
            title={isCustomer ? "No dynamic quotations yet" : "Nothing in this queue"}
            description={isCustomer ? "Start a questionnaire-based quote to see insurer responses here." : "Submitted dynamic quotations will appear here when customers request them."}
            action={isCustomer ? <Link to="/marketplace/quotations"><Button size="sm">Browse products</Button></Link> : null}
          />
        }
        caption="Dynamic quotation requests"
      />

      <Modal
        open={modal?.type === "quote"}
        onClose={() => setModal(null)}
        title="Issue a quotation"
        description={modal?.quotation ? `${modal.quotation.reference} · ${modal.quotation.product_name}` : ""}
        footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button onClick={submit} loading={action.isPending}>Submit premium</Button></>}
      >
        <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
          <Input label="Final premium" required step="0.01" inputMode="decimal" value={premium.final_premium} onChange={(event) => setPremium({ ...premium, final_premium: event.target.value })} placeholder="Enter insurer premium" />
          <Input label="Currency" required maxLength={3} value={premium.currency} onChange={(event) => setPremium({ ...premium, currency: event.target.value.toUpperCase() })} placeholder="KES" />
          <Textarea label="Notes" className="sm:col-span-2" value={premium.notes} onChange={(event) => setPremium({ ...premium, notes: event.target.value })} placeholder="Optional assessment notes" />
          <div className="sm:col-span-2 flex items-center gap-2 text-[11px] text-ink-400"><ShieldCheck className="h-3.5 w-3.5" /> The premium is issued by the insurer and is not calculated in the browser.</div>
        </form>
      </Modal>

      <Modal
        open={modal?.type === "decline"}
        onClose={() => setModal(null)}
        title="Decline quotation"
        description={modal?.quotation ? modal.quotation.reference : ""}
        footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button variant="danger" onClick={submit} loading={action.isPending}>Decline quotation</Button></>}
      >
        <form onSubmit={submit} className="space-y-4">
          <Textarea label="Reason" required value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Explain why this request cannot be quoted." />
        </form>
      </Modal>

      {compareIds.length > 0 && (
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-ink-200 bg-white p-4">
          <p className="text-xs font-semibold text-ink-700">{compareIds.length} quotation{compareIds.length === 1 ? "" : "s"} selected for comparison</p>
          <div className="flex gap-2">
            <Button size="sm" variant="secondary" onClick={() => { writeQuoteCompareIds([]); setCompareIds([]); }}>Clear</Button>
            <Link to={`/app/quotations/compare?ids=${compareIds.join(",")}`}><Button size="sm" icon={GitCompareArrows}>Compare</Button></Link>
          </div>
        </div>
      )}
    </div>
  );
}
