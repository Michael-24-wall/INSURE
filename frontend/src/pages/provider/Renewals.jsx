import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Clock3, Mail, PhoneCall, RefreshCcw, Send } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useToast } from "../../context/ToastContext";
import { formatDate } from "../../lib/format";
import { Alert, Badge, Button, EmptyState, Modal, PageHeader, PageLoader, SectionTitle, Select, StatusBadge, Textarea } from "../../components/ui";

const STATUS_OPTIONS = [
  { value: "", label: "All statuses" },
  { value: "open", label: "Open" },
  { value: "contacted", label: "Contacted" },
  { value: "quoted", label: "Quote sent" },
  { value: "claimed", label: "Claimed" },
  { value: "completed", label: "Completed" },
  { value: "closed", label: "Closed" },
];

export default function Renewals() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("");
  const [action, setAction] = useState(null);
  const [note, setNote] = useState("");
  const [actionError, setActionError] = useState("");

  const query = useQuery({
    queryKey: ["renewal-cases", status],
    queryFn: async () => (await api.get(`/renewal-cases/?page_size=100${status ? `&status=${encodeURIComponent(status)}` : ""}`)).data,
  });

  const rows = useMemo(() => listData(query.data), [query.data]);

  const actionMutation = useMutation({
    mutationFn: async ({ id, name, payload }) => (await api.post(`/renewal-cases/${id}/${name}/`, payload)).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["renewal-cases"] });
      setAction(null);
      setNote("");
      setActionError("");
      toast.push("Renewal case updated.", "success");
    },
    onError: (err) => setActionError(getErrorMessage(err)),
  });

  function openAction(row, name, title) {
    setAction({ row, name, title });
    setNote("");
    setActionError("");
  }

  function submitAction(event) {
    event.preventDefault();
    setActionError("");
    if (!action) return;
    const payload = {};
    if (note.trim()) payload.note = note.trim();
    if (["claim", "contact", "quote-sent"].includes(action.name) && !note.trim()) {
      setActionError("Add a short note so the action is auditable.");
      return;
    }
    actionMutation.mutate({ id: action.row.id, name: action.name, payload });
  }

  if (query.isLoading) return <PageLoader label="Loading renewal cases…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Provider operations"
        title="Renewal queue"
        description="Track renewal cases and record claim, contact, quote, completion, or closure actions. No fake data is shown."
        actions={<Select value={status} onChange={(e) => setStatus(e.target.value)} options={STATUS_OPTIONS} className="min-w-44" aria-label="Filter renewal status" />}
      />

      {query.isError && <div className="mb-5"><Alert title="Could not load renewal cases">{getErrorMessage(query.error)}</Alert></div>}

      <div className="surface overflow-hidden">
        <div className="border-b border-ink-100 p-4">
          <SectionTitle title={`${rows.length} renewal case${rows.length === 1 ? "" : "s"}`} description="Live renewal case records from the API." />
        </div>
        {rows.length ? (
          <div className="divide-y divide-ink-100">
            {rows.map((row) => (
              <div key={row.id} className="flex flex-col gap-4 p-4 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-bold text-ink-900">{row.case_number || row.reference || `Renewal ${String(row.id).slice(0, 8)}`}</p>
                    <StatusBadge status={row.status || "open"} />
                    {row.policy_number && <Badge tone="gray">{row.policy_number}</Badge>}
                  </div>
                  <p className="mt-1 text-xs text-ink-500">{row.customer_name || row.customer_email || "Customer"}{row.insurer_name ? ` · ${row.insurer_name}` : ""}</p>
                  <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-ink-400">
                    {row.renewal_date && <span>Renewal {formatDate(row.renewal_date)}</span>}
                    {row.due_date && <span>Due {formatDate(row.due_date)}</span>}
                    {row.last_action_at && <span>Last action {formatDate(row.last_action_at)}</span>}
                  </div>
                  {row.notes && <p className="mt-2 text-xs leading-relaxed text-ink-500">{row.notes}</p>}
                </div>
                <div className="flex flex-wrap gap-2 sm:justify-end">
                  <Button size="sm" variant="secondary" icon={PhoneCall} onClick={() => openAction(row, "contact", "Record contact")}>Contact</Button>
                  <Button size="sm" variant="secondary" icon={Send} onClick={() => openAction(row, "quote-sent", "Mark quote sent")}>Quote sent</Button>
                  <Button size="sm" variant="secondary" icon={RefreshCcw} onClick={() => openAction(row, "claim", "Record claim")}>Claim</Button>
                  <Button size="sm" variant="secondary" icon={CheckCircle2} onClick={() => openAction(row, "complete", "Complete case")}>Complete</Button>
                  <Button size="sm" variant="danger-soft" icon={Clock3} onClick={() => openAction(row, "close", "Close case")}>Close</Button>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="p-6"><EmptyState icon={Mail} title="No renewal cases" description="Renewal cases will appear here when the backend creates them. No placeholder cases are shown." /></div>
        )}
      </div>

      <Modal open={Boolean(action)} onClose={() => setAction(null)} title={action?.title || "Update renewal case"} description={action?.row ? `Case ${action.row.case_number || action.row.reference || action.row.id}` : ""} footer={<><Button variant="secondary" onClick={() => setAction(null)}>Cancel</Button><Button onClick={submitAction} loading={actionMutation.isPending}>Submit</Button></>}>
        <form onSubmit={submitAction} className="space-y-4">
          {actionError && <Alert>{actionError}</Alert>}
          <Textarea label="Note" required={["claim", "contact", "quote-sent"].includes(action?.name)} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Short audit note" />
        </form>
      </Modal>
    </div>
  );
}
