import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, CheckCircle2, FileClock, FileText, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useToast } from "../../context/ToastContext";
import { formatDate, titleize } from "../../lib/format";
import { Alert, Badge, Button, Input, Modal, PageHeader, PageLoader, Tabs, Textarea, StatusBadge } from "../../components/ui";
import FileDownload from "../../components/FileDownload";

const STATUSES = ["", "submitted", "resubmitted", "under_review", "information_required", "approved", "rejected", "suspended", "expired"];
const APPLICATION_ACTIONS = {
  submitted: ["start_review", "request_information", "approve", "reject"],
  resubmitted: ["start_review", "request_information", "approve", "reject"],
  under_review: ["request_information", "approve", "reject"],
  approved: ["suspend", "expire"],
  suspended: ["reinstate", "expire"],
  expired: ["reinstate"],
};
const REASON_REQUIRED = ["request_information", "reject", "suspend", "expire"];

export default function AdminVerification() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState(null);
  const [modal, setModal] = useState(null);
  const [action, setAction] = useState("approve");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [historyDoc, setHistoryDoc] = useState(null);

  const applications = useQuery({
    queryKey: ["admin-insurer-applications", { status, search }],
    queryFn: async () => (await api.get(`/insurer-applications/?page_size=100${status ? `&status=${status}` : ""}${search ? `&search=${encodeURIComponent(search)}` : ""}`)).data,
  });
  const detail = useQuery({
    queryKey: ["admin-insurer-application", selected?.id],
    queryFn: async () => (await api.get(`/insurer-applications/${selected.id}/`)).data,
    enabled: Boolean(selected?.id),
  });
  const documentHistory = useQuery({
    queryKey: ["insurer-document-history", selected?.id, historyDoc?.id],
    queryFn: async () => (await api.get(`/insurer-applications/${selected.id}/documents/${historyDoc.id}/history/`)).data,
    enabled: Boolean(selected?.id && historyDoc?.id),
  });

  const transition = useMutation({
    mutationFn: async () => (await api.post(`/insurer-applications/${selected.id}/verification/`, { action, reason })).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-insurer-applications"] });
      queryClient.invalidateQueries({ queryKey: ["admin-insurer-application"] });
      toast.push(`Application ${action.replace(/_/g, " ")}.`, "success");
      setModal(null);
      setReason("");
      setSelected(null);
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const reviewDocument = useMutation({
    mutationFn: async ({ document, decision, notes }) => (await api.post(`/insurer-applications/${selected.id}/documents/${document.id}/review/`, { action: decision, notes })).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-insurer-application", selected?.id] });
      queryClient.invalidateQueries({ queryKey: ["insurer-document-history"] });
      toast.push("Document review saved.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const rows = listData(applications.data);
  const app = detail.data || selected;

  function open(application, nextAction) {
    setError("");
    setSelected(application);
    setAction(nextAction);
    setReason("");
    setModal(nextAction);
  }

  function submit(event) {
    event.preventDefault();
    setError("");
    if (REASON_REQUIRED.includes(action) && !reason.trim()) {
      setError("Provide a reason for this action.");
      return;
    }
    transition.mutate();
  }

  function reviewDoc(document, decision) {
    const notes = ["reject", "request_replacement"].includes(decision)
      ? window.prompt(decision === "reject" ? "Explain why this document is rejected:" : "Explain what replacement is required:")
      : "";
    if (["reject", "request_replacement"].includes(decision) && !notes) return;
    reviewDocument.mutate({ document, decision, notes });
  }

  const canApprove = (app?.missing_requirements || []).length === 0;

  return (
    <div>
      <PageHeader
        eyebrow="Platform moderation"
        title="Insurer verification"
        description="Review company documents, regulatory evidence and licence details. Approval verifies the organisation but is not a government endorsement."
        actions={<Badge tone="amber"><ShieldAlert className="mr-1 h-3 w-3" /> Evidence-led review</Badge>}
      />

      <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <Tabs active={status} onChange={setStatus} tabs={[{ value: "", label: "All" }, ...STATUSES.filter(Boolean).map((value) => ({ value, label: titleize(value) }))]} />
        <Input placeholder="Search applications" value={search} onChange={(event) => setSearch(event.target.value)} className="w-full lg:w-72" />
      </div>

      {applications.isLoading ? <PageLoader /> : applications.isError ? <Alert>Could not load verification applications.</Alert> : rows.length ? (
        <div className="grid gap-4 xl:grid-cols-2">
          {rows.map((application) => (
            <div key={application.id} className="surface p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><Building2 className="h-5 w-5" /></span>
                  <div>
                    <p className="font-display text-sm font-bold text-ink-950">{application.company_name}</p>
                    <p className="mt-0.5 text-[10px] text-ink-400">{application.application_number} · {titleize(application.regulator_jurisdiction)}</p>
                  </div>
                </div>
                <StatusBadge status={application.status} />
              </div>
              <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
                <div><p className="text-[10px] uppercase tracking-wide text-ink-400">Licence</p><p className="mt-1 font-semibold text-ink-800">{application.license_number || application.regulator_reference || "Not provided"}</p></div>
                <div><p className="text-[10px] uppercase tracking-wide text-ink-400">Expiry</p><p className="mt-1 font-semibold text-ink-800">{formatDate(application.license_expiry_date)}</p></div>
                <div><p className="text-[10px] uppercase tracking-wide text-ink-400">Classes</p><p className="mt-1 font-semibold text-ink-800">{application.interested_categories_detail?.length || 0} selected</p></div>
                <div><p className="text-[10px] uppercase tracking-wide text-ink-400">Documents</p><p className="mt-1 font-semibold text-ink-800">{application.documents?.length || 0} uploaded</p></div>
              </div>
              <div className="mt-4 flex flex-wrap justify-end gap-2 border-t border-ink-100 pt-4">
                <Button size="sm" variant="secondary" onClick={() => { setSelected(application); setModal("detail"); setError(""); }}>Review</Button>
                {(APPLICATION_ACTIONS[application.status] || []).map((name) => (
                  <Button key={name} size="sm" variant={name === "approve" ? "primary" : REASON_REQUIRED.includes(name) && name !== "request_information" ? "danger-soft" : "secondary"} icon={name === "approve" ? CheckCircle2 : undefined} onClick={() => open(application, name)}>{titleize(name)}</Button>
                ))}
              </div>
            </div>
          ))}
        </div>
      ) : <div className="surface p-12 text-center"><ShieldCheck className="mx-auto h-9 w-9 text-ink-300" /><p className="mt-3 text-sm font-bold text-ink-800">No applications match</p><p className="mt-1 text-xs text-ink-400">Try another status or search term.</p></div>}

      <Modal
        open={modal === "detail"}
        onClose={() => setModal(null)}
        title={app?.company_name || "Application"}
        description={app?.application_number}
        wide
        footer={<><Button variant="secondary" onClick={() => setModal(null)}>Close</Button>{(APPLICATION_ACTIONS[app?.status] || []).map((name) => <Button key={name} variant={name === "approve" ? "primary" : "secondary"} onClick={() => open(app, name)}>{titleize(name)}</Button>)}</>}
      >
        {detail.isLoading ? <PageLoader label="Loading application…" /> : detail.isError ? <Alert>Could not load application details.</Alert> : app ? (
          <div className="space-y-5">
            {error && <Alert>{error}</Alert>}
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="rounded-xl bg-ink-50 p-3"><p className="text-[10px] uppercase tracking-wide text-ink-400">Status</p><div className="mt-1"><StatusBadge status={app.status} /></div></div>
              <div className="rounded-xl bg-ink-50 p-3"><p className="text-[10px] uppercase tracking-wide text-ink-400">Licence expiry</p><p className="mt-1 text-xs font-bold text-ink-900">{formatDate(app.license_expiry_date)}</p></div>
              <div className="rounded-xl bg-ink-50 p-3"><p className="text-[10px] uppercase tracking-wide text-ink-400">Regulator</p><p className="mt-1 text-xs font-bold text-ink-900">{app.regulator_name} · {app.regulator_jurisdiction}</p></div>
              <div className="rounded-xl bg-ink-50 p-3"><p className="text-[10px] uppercase tracking-wide text-ink-400">Representative</p><p className="mt-1 text-xs font-bold text-ink-900">{app.representative_name || "Not provided"}</p><p className="text-[10px] text-ink-400">{app.representative_email}</p></div>
            </div>
            {app.status_reason && <Alert tone="warning" title="Review note">{app.status_reason}</Alert>}
            {(app.missing_requirements || []).length > 0 && <Alert title="Approval requirements">The following must be complete before approval: {(app.missing_requirements || []).join(", ")}.</Alert>}
            <div>
              <div className="flex items-center gap-2"><FileText className="h-4 w-4 text-brand-700" /><p className="text-sm font-bold text-ink-900">Evidence documents</p></div>
              <div className="mt-3 space-y-2">
                {(app.documents || []).map((document) => (
                  <div key={document.id} className="rounded-xl border border-ink-100 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div><p className="text-xs font-bold text-ink-900">{document.document_type_label || document.document_type}</p><p className="mt-0.5 text-[10px] text-ink-400">Uploaded {formatDate(document.created_at)}</p></div>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={document.status} />
                        {document.download_url && <FileDownload url={document.download_url} filename={document.filename} className="text-xs font-bold text-brand-700 hover:underline">View</FileDownload>}
                        {document.status !== "replaced" && document.status !== "verified" && <Button size="sm" variant="secondary" icon={CheckCircle2} onClick={() => reviewDoc(document, "verify")}>Verify</Button>}
                        {document.status !== "replaced" && document.status !== "rejected" && <Button size="sm" variant="danger-soft" icon={XCircle} onClick={() => reviewDoc(document, "reject")}>Reject</Button>}
                        {document.status !== "replaced" && <Button size="sm" variant="secondary" onClick={() => reviewDoc(document, "request_replacement")}>Request replacement</Button>}
                        <Button size="sm" variant="ghost" icon={FileClock} onClick={() => { setHistoryDoc(document); setModal("document-history"); }}>History</Button>
                      </div>
                    </div>
                    {document.notes && <p className="mt-2 text-[10px] text-ink-500">{document.notes}</p>}
                  </div>
                ))}
                {!(app.documents || []).length && <p className="rounded-xl bg-ink-50 p-3 text-xs text-ink-400">No documents uploaded.</p>}
              </div>
            </div>
            <div>
              <p className="text-sm font-bold text-ink-900">Authorised classes</p>
              <div className="mt-2 flex flex-wrap gap-2">{(app.interested_categories_detail || []).map((category) => <Badge key={category.id} tone="brand">{category.name}</Badge>)}</div>
            </div>
          </div>
        ) : null}
      </Modal>

      <Modal
        open={modal === "document-history"}
        onClose={() => setModal(null)}
        title="Document history"
        description={historyDoc?.document_type_label || historyDoc?.document_type}
        footer={<Button variant="secondary" onClick={() => setModal(null)}>Close</Button>}
      >
        {documentHistory.isLoading ? <PageLoader label="Loading history…" /> : documentHistory.isError ? <Alert>Could not load document history.</Alert> : (documentHistory.data || []).length ? (
          <div className="space-y-3">
            {(documentHistory.data || []).map((item) => (
              <div key={item.id} className="rounded-xl border border-ink-100 p-3 text-xs">
                <div className="flex items-center justify-between gap-3"><p className="font-bold text-ink-900">{titleize(item.action)}</p><p className="text-[10px] text-ink-400">{formatDate(item.created_at)}</p></div>
                <p className="mt-1 text-[10px] text-ink-500">{item.from_status || "new"} → {item.to_status || "unknown"}</p>
                {item.reason && <p className="mt-2 text-ink-600">{item.reason}</p>}
              </div>
            ))}
          </div>
        ) : <p className="text-xs text-ink-400">No history recorded.</p>}
      </Modal>

      <Modal
        open={["approve", "request_information", "reject", "suspend", "reinstate", "expire", "start_review"].includes(modal)}
        onClose={() => setModal(null)}
        title={titleize(action)}
        description={selected?.company_name}
        footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button onClick={submit} loading={transition.isPending} variant={["reject", "suspend", "expire"].includes(action) ? "danger" : "primary"}>{titleize(action)}</Button></>}
      >
        <form onSubmit={submit} className="space-y-4">
          {error && <Alert>{error}</Alert>}
          {action === "approve" && !canApprove && <Alert title="Not ready for approval">Resolve all missing requirements and verify documents first.</Alert>}
          {action === "approve" && <Alert tone="info" title="Approval effects">The organisation becomes verified, its insurer profile is created or activated, and approved class authorisations are issued. This does not constitute government approval.</Alert>}
          {action === "expire" && <Alert tone="warning">Use only when the regulatory licence has expired or the insurer can no longer operate. Published products will no longer be publicly visible.</Alert>}
          {REASON_REQUIRED.includes(action) && <Textarea label="Reason" required value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Explain the decision and any corrective action required." />}
          {!REASON_REQUIRED.includes(action) && <Textarea label="Review note (optional)" value={reason} onChange={(event) => setReason(event.target.value)} />}
        </form>
      </Modal>
    </div>
  );
}
