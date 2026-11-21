import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ClipboardCheck, FileText, MessageSquare, Send, ShieldCheck, UserRound } from "lucide-react";
import api, { getErrorMessage } from "../../api/client";
import { useToast } from "../../context/ToastContext";
import { formatCurrency, formatDateTime, titleize } from "../../lib/format";
import { Alert, Button, Input, PageLoader, Select, StatusBadge, Textarea } from "../../components/ui";

export default function CRMApplicationDetail() {
  const { id } = useParams();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    assignee: "",
    assignReason: "",
    status: "",
    statusReason: "",
    note: "",
    noteVisibility: "internal",
    docName: "",
    docDescription: "",
  });

  const appQuery = useQuery({
    queryKey: ["insurer-crm", "application", id],
    queryFn: async () => (await api.get(`/insurer-crm/applications/${id}/`)).data,
  });
  const employees = useQuery({
    queryKey: ["insurer-crm", "assignable-employees"],
    queryFn: async () => (await api.get("/insurer-crm/employees/assignable/")).data,
  });

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["insurer-crm", "application", id] });
    queryClient.invalidateQueries({ queryKey: ["insurer-crm", "work-queue"] });
    queryClient.invalidateQueries({ queryKey: ["insurer-crm", "dashboard"] });
  };

  const mutation = useMutation({
    mutationFn: ({ path, body }) => api.post(`/insurer-crm/applications/${id}/${path}/`, body),
    onSuccess: () => {
      setError("");
      refresh();
      toast.push("Application updated.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const documentMutation = useMutation({
    mutationFn: (body) => api.post(`/insurer-crm/applications/${id}/document-requests/`, body),
    onSuccess: () => {
      setError("");
      setForm((current) => ({ ...current, docName: "", docDescription: "" }));
      refresh();
      toast.push("Document request sent to the customer.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  if (appQuery.isLoading || employees.isLoading) return <PageLoader />;
  if (appQuery.isError || employees.isError) return <Alert title="Application detail is unavailable">Please retry in a moment.</Alert>;

  const app = appQuery.data;
  const options = (employees.data || []).map((user) => ({ value: user.id, label: `${user.full_name} · ${titleize(user.role)}` }));
  const transitionOptions = (app.allowed_transitions || []).map((item) => ({ value: item.value, label: item.label }));

  return (
    <div>
      <Link to="/provider/crm/work-queue" className="mb-4 inline-flex items-center gap-1.5 text-xs font-semibold text-ink-500 hover:text-ink-900">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to work queue
      </Link>

      <div className="mb-7 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <p className="eyebrow">{app.application_number}</p>
            <StatusBadge status={app.status} />
          </div>
          <h1 className="mt-2 font-display text-2xl font-bold text-ink-950">{app.customer_name}</h1>
          <p className="mt-1 text-sm text-ink-500">{app.product_name} · {app.insurer_name} · {formatCurrency(app.premium)}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to={`/provider/applications/${id}`}><Button variant="secondary">Open application</Button></Link>
          <Link to={`/app/applications/${id}/journey`}><Button variant="secondary">Customer view</Button></Link>
        </div>
      </div>

      {error && <div className="mb-5"><Alert>{error}</Alert></div>}

      <div className="grid gap-6 xl:grid-cols-[1.15fr_0.85fr]">
        <div className="space-y-6">
          <div className="surface p-6">
            <div className="flex items-center gap-2">
              <ClipboardCheck className="h-5 w-5 text-brand-600" />
              <h2 className="font-display text-base font-bold text-ink-950">Underwriting control</h2>
            </div>
            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <Select
                label="Status"
                placeholder={transitionOptions.length ? "Select next status" : "No transitions available"}
                value={form.status}
                options={transitionOptions}
                onChange={(event) => setForm((current) => ({ ...current, status: event.target.value }))}
                disabled={!app.permissions?.can_transition || !transitionOptions.length}
              />
              <Input
                label="Reason or instructions"
                placeholder="Required for more info or rejection"
                value={form.statusReason}
                onChange={(event) => setForm((current) => ({ ...current, statusReason: event.target.value }))}
              />
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <Button
                disabled={!form.status || mutation.isPending}
                onClick={() => mutation.mutate({ path: "transition", body: { status: form.status, reason: form.statusReason } })}
              >
                Apply status
              </Button>
              {app.assignment?.assigned_to && app.permissions?.can_assign && (
                <Button variant="danger-soft" disabled={mutation.isPending} onClick={() => mutation.mutate({ path: "unassign", body: { reason: "Returned to unassigned queue" } })}>
                  Unassign
                </Button>
              )}
            </div>
          </div>

          <div className="surface p-6">
            <div className="flex items-center gap-2">
              <UserRound className="h-5 w-5 text-brand-600" />
              <h2 className="font-display text-base font-bold text-ink-950">Assignment</h2>
            </div>
            <div className="mt-4 rounded-xl border border-ink-100 bg-ink-50/60 p-4">
              <p className="text-xs text-ink-500">Current specialist</p>
              <p className="mt-1 text-sm font-bold text-ink-900">{app.assignment?.assigned_to?.full_name || "Unassigned"}</p>
              {app.assignment?.assigned_at && <p className="mt-1 text-[11px] text-ink-400">Assigned {formatDateTime(app.assignment.assigned_at)}</p>}
              {app.assignment?.reason && <p className="mt-2 text-xs text-ink-600">{app.assignment.reason}</p>}
            </div>
            {app.permissions?.can_assign && (
              <div className="mt-5 grid gap-4 sm:grid-cols-[1.4fr_1fr_auto] sm:items-end">
                <Select
                  label="Assign to"
                  placeholder="Select employee"
                  value={form.assignee}
                  options={options}
                  onChange={(event) => setForm((current) => ({ ...current, assignee: event.target.value }))}
                />
                <Input label="Reason" value={form.assignReason} onChange={(event) => setForm((current) => ({ ...current, assignReason: event.target.value }))} />
                <Button disabled={!form.assignee || mutation.isPending} onClick={() => mutation.mutate({ path: "assign", body: { user_id: form.assignee, reason: form.assignReason } })}>
                  Assign
                </Button>
              </div>
            )}
          </div>

          <div className="surface p-6">
            <div className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-brand-600" />
              <h2 className="font-display text-base font-bold text-ink-950">Status history</h2>
            </div>
            <div className="mt-5 space-y-4">
              {app.status_history?.length ? app.status_history.map((item) => (
                <div key={item.id} className="flex gap-3">
                  <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-brand-500" />
                  <div>
                    <p className="text-xs font-bold text-ink-900">
                      {item.from_status ? `${titleize(item.from_status)} → ` : ""}{item.to_status_label || titleize(item.to_status)}
                    </p>
                    <p className="mt-0.5 text-[11px] text-ink-400">{formatDateTime(item.occurred_at)} · {item.actor?.full_name || "System"} · {item.source}</p>
                    {item.reason && <p className="mt-1 rounded-lg bg-amber-50 p-2 text-xs text-amber-900">{item.reason}</p>}
                  </div>
                </div>
              )) : <p className="text-sm text-ink-500">No status history recorded yet.</p>}
            </div>
          </div>

          <div className="surface p-6">
            <div className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-brand-600" />
              <h2 className="font-display text-base font-bold text-ink-950">Document requests</h2>
            </div>
            <div className="mt-4 space-y-3">
              {app.document_requests?.length ? app.document_requests.map((doc) => (
                <div key={doc.id} className="rounded-xl border border-ink-100 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-bold text-ink-900">{doc.name}</p>
                    <StatusBadge status={doc.status} label={doc.status_label} />
                  </div>
                  {doc.description && <p className="mt-1 text-xs text-ink-500">{doc.description}</p>}
                  {doc.reference && <p className="mt-2 text-xs text-ink-700">Reference: {doc.reference}</p>}
                  {doc.reviewer_note && <p className="mt-1 text-xs text-amber-800">{doc.reviewer_note}</p>}
                </div>
              )) : <p className="text-sm text-ink-500">No documents requested.</p>}
            </div>
            <div className="mt-5 grid gap-3 sm:grid-cols-2">
              <Input label="Document name" value={form.docName} onChange={(event) => setForm((current) => ({ ...current, docName: event.target.value }))} />
              <Input label="Instructions" value={form.docDescription} onChange={(event) => setForm((current) => ({ ...current, docDescription: event.target.value }))} />
            </div>
            <div className="mt-4">
              <Button
                disabled={!form.docName || documentMutation.isPending}
                icon={Send}
                onClick={() => documentMutation.mutate({ name: form.docName, description: form.docDescription })}
              >
                Request document
              </Button>
            </div>
          </div>
        </div>

        <div className="space-y-6">
          <div className="surface p-6">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-5 w-5 text-brand-600" />
              <h2 className="font-display text-base font-bold text-ink-950">Customer communication history</h2>
            </div>
            <div className="mt-5 space-y-4">
              {app.communications?.length ? app.communications.map((event) => (
                <div key={event.id} className="rounded-xl border border-ink-100 p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs font-bold text-ink-900">{event.subject}</p>
                    <span className="text-[10px] text-ink-400">{formatDateTime(event.created_at)}</span>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-ink-600">{event.message}</p>
                  <p className="mt-2 text-[10px] uppercase tracking-wide text-ink-400">{event.channel_label}</p>
                </div>
              )) : <p className="text-sm text-ink-500">No customer communications recorded.</p>}
            </div>
          </div>

          <div className="surface p-6">
            <div className="flex items-center gap-2">
              <MessageSquare className="h-5 w-5 text-brand-600" />
              <h2 className="font-display text-base font-bold text-ink-950">Internal notes</h2>
            </div>
            <div className="mt-4 space-y-3">
              {app.notes?.length ? app.notes.map((note) => (
                <div key={note.id} className="rounded-xl border border-amber-100 bg-amber-50/60 p-3.5">
                  <p className="text-xs leading-relaxed text-amber-950">{note.note}</p>
                  <p className="mt-2 text-[10px] text-amber-800">{note.visibility_label} · {note.author?.full_name || "System"} · {formatDateTime(note.created_at)}</p>
                </div>
              )) : <p className="text-sm text-ink-500">No internal notes.</p>}
            </div>
            {app.permissions?.can_add_note && (
              <div className="mt-5">
                <Textarea label="Add note" rows={4} value={form.note} onChange={(event) => setForm((current) => ({ ...current, note: event.target.value }))} />
                <div className="mt-3 flex items-end gap-2">
                  <div className="flex-1">
                    <Select
                      label="Visibility"
                      value={form.noteVisibility}
                      options={[
                        { value: "internal", label: "Insurer team" },
                        { value: "manager", label: "Managers only" },
                      ]}
                      onChange={(event) => setForm((current) => ({ ...current, noteVisibility: event.target.value }))}
                    />
                  </div>
                  <Button
                    disabled={!form.note.trim() || mutation.isPending}
                    onClick={() => mutation.mutate({ path: "notes", body: { note: form.note, visibility: form.noteVisibility } })}
                  >
                    Add
                  </Button>
                </div>
              </div>
            )}
          </div>

          <div className="surface p-6">
            <div className="flex items-center gap-2">
              <UserRound className="h-5 w-5 text-brand-600" />
              <h2 className="font-display text-base font-bold text-ink-950">Assignment history</h2>
            </div>
            <div className="mt-4 space-y-3">
              {app.assignment_history?.length ? app.assignment_history.map((item) => (
                <div key={item.id} className="rounded-xl border border-ink-100 p-3">
                  <p className="text-xs font-bold text-ink-900">{item.action_label}</p>
                  <p className="mt-1 text-[11px] text-ink-500">
                    {item.from_assignee?.full_name || "Unassigned"} → {item.to_assignee?.full_name || "Unassigned"}
                  </p>
                  <p className="mt-1 text-[10px] text-ink-400">{formatDateTime(item.occurred_at)} · {item.actor?.full_name || "System"}</p>
                  {item.reason && <p className="mt-1 text-xs text-ink-600">{item.reason}</p>}
                </div>
              )) : <p className="text-sm text-ink-500">No assignment changes yet.</p>}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
