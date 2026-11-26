import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, CreditCard, Download, FileText, LockKeyhole, Plus, ShieldCheck } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import api, { downloadFile, getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { formatDate, formatDateTime, titleize } from "../../lib/format";
import {
  APPLICATION_DECISION_STATUSES,
  APPLICATION_ISSUANCE_STATUSES,
  applicationBasePath,
  canEditApplicationDetails,
  canWithdrawApplication,
  initialFormData,
  normaliseFormData,
} from "../../lib/applicationWorkflows";
import {
  Alert,
  Badge,
  Button,
  Input,
  Modal,
  PageHeader,
  PageLoader,
  SectionTitle,
  Select,
  StatusBadge,
  Textarea,
} from "../../components/ui";
import { DataTable, DetailItem } from "../../components/DataTable";
import ApplicationSchemaForm from "./ApplicationSchemaForm";

const EMPTY_REQUIREMENT = {
  key: "",
  document_type: "",
  label: "",
  instructions: "",
  required: true,
  sensitive: false,
  due_at: "",
};

const EMPTY_DECISION = { outcome: "approved", reason: "", notes: "", conditions: "[]" };

const TODAY = new Date().toISOString().slice(0, 10);
const DEFAULT_POLICY_END = new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString().slice(0, 10);
const EMPTY_ISSUE = { start_date: TODAY, end_date: DEFAULT_POLICY_END, provider_reference: "" };

function baseDocumentPath(id) {
  return `/applications/workflows/${id}`;
}

export default function ApplicationWorkflowDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const [formData, setFormData] = useState({});
  const [files, setFiles] = useState({});
  const [reviewNotes, setReviewNotes] = useState({});
  const [modal, setModal] = useState(null);
  const [error, setError] = useState("");
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [noteVisibility, setNoteVisibility] = useState("customer");
  const [decision, setDecision] = useState(EMPTY_DECISION);
  const [issueForm, setIssueForm] = useState(EMPTY_ISSUE);
  const [requirementDraft, setRequirementDraft] = useState(EMPTY_REQUIREMENT);
  const [payMethod, setPayMethod] = useState("");
  const [phone, setPhone] = useState("");
  const [createdPayment, setCreatedPayment] = useState(null);

  const detail = useQuery({
    queryKey: ["application-workflow", id],
    queryFn: async () => (await api.get(`${baseDocumentPath(id)}/`)).data,
  });
  const schemas = useQuery({
    queryKey: ["application-workflow-categories"],
    queryFn: async () => (await api.get("/applications/categories/")).data,
  });
  const form = useQuery({
    queryKey: ["application-workflow-details", id],
    queryFn: async () => (await api.get(`${baseDocumentPath(id)}/details/`)).data,
  });
  const directMethods = useQuery({
    queryKey: ["direct-payment-methods", detail.data?.application?.insurer_id],
    queryFn: async () => listData((await api.get(`/payments/direct/methods/?insurer=${detail.data.application.insurer_id}`)).data),
    enabled: Boolean(detail.data?.application?.insurer_id),
  });

  const role = user?.role;
  const isCustomer = role === "customer";
  const isBroker = role === "broker";
  const isInsurer = ["provider_admin", "provider_staff"].includes(role);
  const isAdmin = ["admin", "super_admin"].includes(role);
  const basePath = applicationBasePath(role);
  const item = detail.data;
  const schema = (schemas.data || []).find((entry) => entry.code === item?.category_code);
  const canEdit = canEditApplicationDetails(role, item?.status);
  const canManageDocuments = isCustomer || isBroker || isInsurer;
  const directMethodPayload = directMethods.data;
  const directMethodRows = Array.isArray(directMethodPayload)
    ? directMethodPayload
    : Array.isArray(directMethodPayload?.results)
      ? directMethodPayload.results
      : [];
  const methodOptions = directMethodRows.map((method) => ({
    value: method.method,
    label: method.method === "mpesa" ? "M-Pesa" : method.method === "card" ? "Card" : "Bank transfer",
  }));
  const selectedMethod = directMethodRows.find((method) => method.method === payMethod);

  useEffect(() => {
    if (methodOptions.length && !methodOptions.some((option) => option.value === payMethod)) setPayMethod(methodOptions[0].value);
  }, [methodOptions, payMethod]);

  useEffect(() => {
    if (form.data?.data && schema) {
      setFormData(initialFormData(schema, form.data.data));
    }
  }, [form.data?.data, schema]);

  function refresh() {
    queryClient.invalidateQueries({ queryKey: ["application-workflow", id] });
    queryClient.invalidateQueries({ queryKey: ["application-workflow-details", id] });
    queryClient.invalidateQueries({ queryKey: ["application-workflows"] });
  }

  const action = useMutation({
    mutationFn: async ({ url, payload = {}, method = "post" }) => (await api[method](url, payload)).data,
    onSuccess: (_data, variables) => {
      refresh();
      setError("");
      setModal(null);
      setReason("");
      setNote("");
      setDecision(EMPTY_DECISION);
      setIssueForm(EMPTY_ISSUE);
      setRequirementDraft(EMPTY_REQUIREMENT);
      toast.push(variables.message || "Application updated.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const upload = useMutation({
    mutationFn: async ({ requirementId, file }) => {
      const body = new FormData();
      body.append("requirement", requirementId);
      body.append("file", file);
      return (
        await api.post(`${baseDocumentPath(id)}/documents/`, body, {
          headers: { "Content-Type": "multipart/form-data" },
        })
      ).data;
    },
    onSuccess: (_data, variables) => {
      refresh();
      setError("");
      setFiles((current) => ({ ...current, [variables.requirementId]: null }));
      toast.push("Document submitted for review.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const pay = useMutation({
    mutationFn: async () => (await api.post("/payments/direct/initiate/", {
      dynamic_application: item?.application?.id || id,
      method: payMethod,
      phone,
    }, {
      headers: { "Idempotency-Key": crypto.randomUUID?.() || `${id}-${Date.now()}` },
    })).data,
    onSuccess: (data) => {
      const checkoutLink = data.payment?.metadata?.checkout_link;
      if (checkoutLink) {
        window.location.href = checkoutLink;
        return;
      }
      setCreatedPayment(data.payment);
      refresh();
      toast.push("Payment initiated.", "success");
      setModal(null);
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  if (detail.isLoading || schemas.isLoading || form.isLoading) return <PageLoader label="Loading application workflow…" />;
  if (detail.isError || !item) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-16">
        <Alert title="Application unavailable">This application could not be found or you do not have access to it.</Alert>
      </div>
    );
  }

  const requirements = item.document_requirements || [];
  const documents = item.documents || [];
  const events = item.events || [];
  const notes = item.notes || [];
  const readiness = item.readiness || { ready: false, blockers: [] };
  const completeness = form.data?.completeness || {};

  function run(url, payload, message, method = "post") {
    setError("");
    action.mutate({ url, payload, message, method });
  }

  function saveDetails() {
    if (!schema) return;
    run(`${baseDocumentPath(id)}/details/`, { data: normaliseFormData(schema, formData) }, "Application details saved.", "patch");
  }

  function submitDecision(event) {
    event.preventDefault();
    let conditions = [];
    try {
      conditions = JSON.parse(decision.conditions || "[]");
      if (!Array.isArray(conditions)) throw new Error("Conditions must be a JSON array.");
      if (conditions.some((condition) => !condition.title)) throw new Error("Each condition requires a title.");
    } catch (parseError) {
      setError(parseError.message || "Conditions must be valid JSON.");
      return;
    }
    run(`${baseDocumentPath(id)}/decision/`, {
      outcome: decision.outcome,
      reason: decision.reason,
      notes: decision.notes,
      conditions,
    }, "Application decision recorded.");
  }

  function submitIssue(event) {
    event.preventDefault();
    run(`${baseDocumentPath(id)}/issue-policy/`, issueForm, "Policy issued and certificate generated.");
  }

  function submitRequirement(event) {
    event.preventDefault();
    if (!requirementDraft.key.trim() || !requirementDraft.document_type.trim()) {
      setError("A requirement key and document type are required.");
      return;
    }
    const payload = {
      items: [
        {
          key: requirementDraft.key.trim(),
          document_type: requirementDraft.document_type.trim(),
          label: requirementDraft.label.trim() || titleize(requirementDraft.document_type),
          instructions: requirementDraft.instructions.trim(),
          required: requirementDraft.required,
          sensitive: requirementDraft.sensitive,
        },
      ],
    };
    if (requirementDraft.due_at) payload.due_at = new Date(requirementDraft.due_at).toISOString();
    run(`${baseDocumentPath(id)}/requirements/`, payload, "Document requirement requested.");
  }

  function submitInformation(event) {
    event.preventDefault();
    if (!reason.trim()) {
      setError("Describe the information you are providing.");
      return;
    }
    run(`${baseDocumentPath(id)}/information-submitted/`, { reason }, "Information resubmitted.");
  }

  function submitNote(event) {
    event.preventDefault();
    if (!note.trim()) return;
    run(`${baseDocumentPath(id)}/notes/`, { body: note, visibility: noteVisibility }, "Note added.");
  }

  async function download(document) {
    setError("");
    try {
      await downloadFile(document.download_endpoint, document.original_name || "document");
    } catch (err) {
      setError(getErrorMessage(err));
    }
  }

  return (
    <div>
      <Link to={basePath} className="mb-4 inline-flex items-center gap-1.5 text-xs font-semibold text-ink-500 hover:text-ink-900">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to applications
      </Link>

      <PageHeader
        eyebrow={item.reference}
        title={`${item.application?.product_name || titleize(item.category_code)} · ${item.application?.insurer_name || "Insurer"}`}
        description={`Category ${item.category_profile_name || titleize(item.category_code)} · Underwriting ${item.underwriting_reference || "not started"}`}
        actions={
          <>
            {canEdit ? <Button variant="secondary" onClick={saveDetails} loading={action.isPending}>Save details</Button> : null}
            {isCustomer && item.status === "draft" ? (
              <Button variant="brand" onClick={() => run(`${baseDocumentPath(id)}/submit/`, {}, "Application submitted.")} loading={action.isPending}>
                Submit application
              </Button>
            ) : null}
            {isCustomer && item.status === "information_required" ? (
              <Button variant="brand" onClick={() => setModal("information")}>Submit information</Button>
            ) : null}
            {isCustomer && canWithdrawApplication(role, item.status) ? (
              <Button variant="danger-soft" onClick={() => run(`${baseDocumentPath(id)}/withdraw/`, {}, "Application withdrawn.")}>
                Withdraw
              </Button>
            ) : null}
            {isCustomer && (item.status === "approved" || readiness.ready) ? (
              <Button variant="lime" icon={CreditCard} onClick={() => setModal("pay")}>
                Pay premium
              </Button>
            ) : null}
            {isInsurer ? (
              <Button variant="secondary" icon={Plus} onClick={() => run(`${baseDocumentPath(id)}/refresh-requirements/`, {}, "Document requirements refreshed.")}>
                Refresh requirements
              </Button>
            ) : null}
            {isInsurer ? <Button variant="secondary" onClick={() => setModal("requirement")}>Request document</Button> : null}
            {isInsurer && ["submitted", "validation_pending", "documents_under_review", "underwriting_review"].includes(item.status) ? (
              <Button variant="brand" onClick={() => run(`${baseDocumentPath(id)}/start-review/`, {}, "Underwriting review started.")}>
                Start review
              </Button>
            ) : null}
            {isInsurer && item.status === "underwriting_review" ? (
              <Button variant="secondary" onClick={() => run(`${baseDocumentPath(id)}/send-for-decision/`, {}, "Sent for decision.")}>
                Send for decision
              </Button>
            ) : null}
            {isInsurer ? (
              <Button variant="secondary" onClick={() => setModal("information")}>Request information</Button>
            ) : null}
            {isInsurer && APPLICATION_DECISION_STATUSES.includes(item.status) ? (
              <Button variant="lime" onClick={() => setModal("decision")}>Record decision</Button>
            ) : null}
            {isInsurer ? (
              <Button variant="secondary" onClick={() => run(`${baseDocumentPath(id)}/ensure-underwriting-case/`, {}, "Underwriting case ensured.")}>
                Ensure underwriting case
              </Button>
            ) : null}
            {isInsurer && APPLICATION_ISSUANCE_STATUSES.includes(item.status) ? (
              <Button
                variant="brand"
                icon={ShieldCheck}
                disabled={!readiness.ready}
                onClick={() => run(`${baseDocumentPath(id)}/issuance-handoff/`, {}, "Issuance handoff prepared.")}
              >
                Prepare issuance handoff
              </Button>
            ) : null}
            {(isInsurer || isAdmin) && item.status === "ready_for_policy_issuance" && item.issuance_handoff?.status === "ready" ? (
              <Button variant="lime" icon={ShieldCheck} onClick={() => setModal("issue")}>
                Issue policy
              </Button>
            ) : null}
          </>
        }
      />

      {error ? <div className="mb-5"><Alert>{error}</Alert></div> : null}
      {createdPayment ? (
        <div className="mb-5">
          <Alert title={`Payment ${createdPayment.reference} · ${titleize(createdPayment.status)}`}>
            {selectedMethod?.instructions || createdPayment.metadata?.instructions || "Your payment is recorded. Await confirmation from the insurer."}
            <div className="mt-3"><Link to="/app/payments"><Button size="sm" variant="secondary">View payment status</Button></Link></div>
          </Alert>
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-6">
          <section className="surface p-6">
            <SectionTitle title="Application overview" description="Snapshotted product and workflow details." />
            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              <DetailItem label="Status"><StatusBadge status={item.status} /></DetailItem>
              <DetailItem label="Category">{titleize(item.category_code)}</DetailItem>
              <DetailItem label="Submitted">{formatDate(item.submitted_at)}</DetailItem>
              <DetailItem label="Last transition">{formatDateTime(item.last_transition_at)}</DetailItem>
              <DetailItem label="Assigned to">{item.assigned_to?.full_name || item.assigned_to?.email || "Unassigned"}</DetailItem>
              <DetailItem label="Broker">{item.broker?.display_name || "Direct"}</DetailItem>
              <DetailItem label="Schema version">{item.application_schema_version}</DetailItem>
              <DetailItem label="Product version">{item.product_version_number}</DetailItem>
            </div>
            <div className="mt-5 border-t border-ink-100 pt-4 text-xs text-ink-500">
              Approval records a decision only. A policy is never issued from this screen.
            </div>
          </section>

          <section className="surface p-6">
            <SectionTitle
              title="Application details"
              description={schema?.label || "Category schema"}
              action={
                <Badge tone={completeness.complete ? "green" : "amber"}>
                  {completeness.completed_fields || 0}/{completeness.required_fields || 0} required answers
                </Badge>
              }
            />
            {schema ? (
              <>
                <ApplicationSchemaForm schema={schema} value={formData} onChange={setFormData} disabled={!canEdit} />
                {canEdit ? (
                  <div className="mt-6 flex justify-end">
                    <Button variant="brand" onClick={saveDetails} loading={action.isPending}>Save application details</Button>
                  </div>
                ) : (
                  <p className="mt-6 rounded-xl bg-ink-50 p-3 text-xs text-ink-500">
                    {isAdmin ? "Platform administrators have read-only access to application forms." : "This form is read-only at the current workflow stage."}
                  </p>
                )}
              </>
            ) : (
              <Alert title="Schema unavailable">The category form for this application could not be loaded.</Alert>
            )}
          </section>

          <section className="surface p-6">
            <SectionTitle title="Secure documents" description="Protected, versioned uploads tied to individual requirements." />
            <DataTable
              rows={requirements}
              caption="Application document requirements"
              empty={<p className="surface p-6 text-center text-sm text-ink-500">No document requirements have been generated yet.</p>}
              columns={[
                {
                  header: "Requirement",
                  cell: (row) => (
                    <div>
                      <p className="text-xs font-bold text-ink-900">{row.label || titleize(row.document_type)}</p>
                      <p className="mt-0.5 text-[10px] text-ink-400">{row.instructions || row.source}</p>
                    </div>
                  ),
                },
                {
                  header: "Status",
                  cell: (row) => (
                    <div className="flex items-center gap-1.5">
                      <StatusBadge status={row.status} />
                      {row.sensitivity === "sensitive" ? <LockKeyhole className="h-3.5 w-3.5 text-amber-600" aria-label="Sensitive document" /> : null}
                    </div>
                  ),
                },
                {
                  header: "Document",
                  cell: (row) =>
                    row.submitted_document ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        icon={Download}
                        onClick={() => download(row.submitted_document)}
                      >
                        {row.submitted_document.original_name || "Download"}
                      </Button>
                    ) : row.sensitivity === "sensitive" ? (
                      <span className="text-[11px] text-ink-500">Restricted</span>
                    ) : (
                      <span className="text-[11px] text-ink-400">Not submitted</span>
                    ),
                },
                {
                  header: "Review",
                  cell: (row) => {
                    if (!isInsurer || !row.submitted_document || !["submitted", "under_review"].includes(row.status)) return "—";
                    return (
                      <div className="flex min-w-[220px] flex-col gap-2">
                        <Input
                          aria-label={`Review note for ${row.label || row.document_type}`}
                          value={reviewNotes[row.id] || ""}
                          onChange={(event) => setReviewNotes((current) => ({ ...current, [row.id]: event.target.value }))}
                          placeholder="Review note"
                        />
                        <div className="flex gap-2">
                          <Button
                            size="sm"
                            variant="lime"
                            onClick={() => run(`${baseDocumentPath(id)}/documents/${row.submitted_document.id}/review/`, { verified: true, note: reviewNotes[row.id] || "" }, "Document verified.")}
                          >
                            Verify
                          </Button>
                          <Button
                            size="sm"
                            variant="danger-soft"
                            onClick={() => run(`${baseDocumentPath(id)}/documents/${row.submitted_document.id}/review/`, { verified: false, note: reviewNotes[row.id] || "" }, "Document rejected.")}
                          >
                            Reject
                          </Button>
                        </div>
                      </div>
                    );
                  },
                },
                {
                  header: "Upload",
                  cell: (row) => {
                    if (!canManageDocuments || ["verified", "waived"].includes(row.status)) return "—";
                    return (
                      <div className="flex min-w-[220px] items-center gap-2">
                        <Input
                          type="file"
                          aria-label={`Upload ${row.label || row.document_type}`}
                          onChange={(event) => setFiles((current) => ({ ...current, [row.id]: event.target.files?.[0] || null }))}
                          className="h-9 py-1.5 text-[11px]"
                        />
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={!files[row.id]}
                          loading={upload.isPending}
                          onClick={() => upload.mutate({ requirementId: row.id, file: files[row.id] })}
                        >
                          Upload
                        </Button>
                      </div>
                    );
                  },
                },
              ]}
            />
            {documents.length ? (
              <div className="mt-5 border-t border-ink-100 pt-4">
                <p className="text-xs font-bold uppercase tracking-[0.12em] text-ink-400">Document history</p>
                <div className="mt-3 space-y-2">
                  {documents.map((document) => (
                    <div key={document.id} className="flex items-center justify-between rounded-xl bg-ink-50 px-3 py-2 text-xs">
                      <span className="flex items-center gap-2 font-semibold text-ink-800">
                        <FileText className="h-3.5 w-3.5 text-ink-400" />
                        {document.original_name} · v{document.version}
                      </span>
                      <span className="text-ink-500">{formatDateTime(document.created_at)}</span>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
          </section>

          <section className="surface p-6">
            <SectionTitle title="Activity" description="Auditable workflow transitions and operator actions." />
            {events.length ? (
              <div className="space-y-3">
                {events.map((event) => (
                  <div key={event.id} className="border-l-2 border-brand-200 pl-3">
                    <p className="text-xs font-bold text-ink-900">
                      {titleize(event.action)} {event.from_status ? `· ${titleize(event.from_status)} → ${titleize(event.to_status)}` : ""}
                    </p>
                    <p className="mt-0.5 text-[11px] text-ink-500">
                      {event.actor?.full_name || event.actor?.email || "System"} · {formatDateTime(event.created_at)}
                    </p>
                    {event.reason ? <p className="mt-1 text-xs text-ink-600">{event.reason}</p> : null}
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-ink-500">No workflow events recorded.</p>
            )}
          </section>
        </div>

        <aside className="space-y-6">
          <section className="surface p-5">
            <SectionTitle title="Issuance readiness" description="Backend-computed blockers." />
            <div className={`rounded-xl border p-3 text-sm ${readiness.ready ? "border-emerald-200 bg-emerald-50 text-emerald-800" : "border-amber-200 bg-amber-50 text-amber-800"}`}>
              <p className="font-bold">{readiness.ready ? "Ready for issuance handoff" : "Not ready"}</p>
              <p className="mt-1 text-xs leading-relaxed">
                {readiness.ready ? "All required documents and application data are complete." : `${(readiness.blockers || []).length} outstanding item(s).`}
              </p>
            </div>
            {(readiness.blockers || []).length ? (
              <ul className="mt-3 space-y-2 text-xs text-ink-600">
                {readiness.blockers.map((blocker, index) => (
                  <li key={`${blocker.requirement_id || blocker.field || "blocker"}-${index}`} className="rounded-lg bg-ink-50 p-2">
                    <span className="font-semibold">{blocker.label || blocker.field || titleize(blocker.document_type || "Requirement")}</span>
                    <span className="block text-ink-500">{blocker.reason || titleize(blocker.status || "Outstanding")}</span>
                  </li>
                ))}
              </ul>
            ) : null}
          </section>

          <section className="surface p-5">
            <SectionTitle title="Decision" description="Recorded insurer decision only." />
            {item.latest_decision ? (
              <div className="space-y-2 text-xs">
                <StatusBadge status={item.latest_decision.outcome} />
                <p className="font-semibold text-ink-800">{item.latest_decision.authority_role}</p>
                <p className="text-ink-500">{item.latest_decision.reason || "No reason recorded"}</p>
                <p className="text-ink-400">{formatDateTime(item.latest_decision.decided_at)}</p>
              </div>
            ) : (
              <p className="text-sm text-ink-500">No decision has been recorded.</p>
            )}
            {item.issuance_handoff ? (
              <div className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
                <p className="font-bold">Handoff {titleize(item.issuance_handoff.status)}</p>
                <p className="mt-1">{item.issuance_handoff.external_reference || "No external reference recorded."}</p>
              </div>
            ) : null}
          </section>

          <section className="surface p-5">
            <SectionTitle title="Notes" description="Visible according to note permissions." />
            <form onSubmit={submitNote} className="space-y-3">
              {isInsurer ? (
                <Select
                  aria-label="Note visibility"
                  value={noteVisibility}
                  onChange={(event) => setNoteVisibility(event.target.value)}
                  options={[
                    { value: "customer", label: "Customer and insurer" },
                    { value: "insurer", label: "Insurer only" },
                    { value: "broker", label: "Broker" },
                  ]}
                />
              ) : null}
              <Textarea aria-label="New note" value={note} onChange={(event) => setNote(event.target.value)} placeholder="Add a note" />
              <Button type="submit" size="sm" variant="secondary" disabled={!note.trim()} loading={action.isPending}>Add note</Button>
            </form>
            <div className="mt-4 space-y-3">
              {notes.map((entry) => (
                <div key={entry.id} className="rounded-xl bg-ink-50 p-3 text-xs">
                  <p className="font-semibold text-ink-800">{entry.author?.full_name || entry.author?.email || "System"}</p>
                  <p className="mt-1 leading-relaxed text-ink-600">{entry.body}</p>
                  <p className="mt-1 text-[10px] uppercase tracking-wide text-ink-400">{titleize(entry.visibility)} · {formatDateTime(entry.created_at)}</p>
                </div>
              ))}
              {!notes.length ? <p className="text-sm text-ink-500">No notes yet.</p> : null}
            </div>
          </section>
        </aside>
      </div>

      <Modal
        open={modal === "information"}
        onClose={() => setModal(null)}
        title={isInsurer ? "Request information" : "Submit information"}
        description={isInsurer ? "The workflow will move to Information required." : "Describe the information you have supplied."}
      >
        <form id="application-information-form" onSubmit={isInsurer ? (event) => {
          event.preventDefault();
          run(`${baseDocumentPath(id)}/request-information/`, { reason }, "Information requested.");
        } : submitInformation} className="space-y-4">
          <Textarea label="Reason" required value={reason} onChange={(event) => setReason(event.target.value)} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setModal(null)}>Cancel</Button>
            <Button type="submit" variant="brand" loading={action.isPending}>{isInsurer ? "Request information" : "Submit information"}</Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={modal === "requirement"}
        onClose={() => setModal(null)}
        title="Request a document"
        description="Manual insurer requests are added to the same secure document workflow."
      >
        <form onSubmit={submitRequirement} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Input label="Key" required value={requirementDraft.key} onChange={(event) => setRequirementDraft((current) => ({ ...current, key: event.target.value }))} />
            <Input label="Document type" required value={requirementDraft.document_type} onChange={(event) => setRequirementDraft((current) => ({ ...current, document_type: event.target.value }))} />
            <Input label="Label" value={requirementDraft.label} onChange={(event) => setRequirementDraft((current) => ({ ...current, label: event.target.value }))} />
            <Input label="Due at" type="datetime-local" value={requirementDraft.due_at} onChange={(event) => setRequirementDraft((current) => ({ ...current, due_at: event.target.value }))} />
          </div>
          <Textarea label="Instructions" value={requirementDraft.instructions} onChange={(event) => setRequirementDraft((current) => ({ ...current, instructions: event.target.value }))} />
          <div className="grid gap-4 sm:grid-cols-2">
            <Select
              label="Required"
              value={requirementDraft.required ? "true" : "false"}
              onChange={(event) => setRequirementDraft((current) => ({ ...current, required: event.target.value === "true" }))}
              options={[{ value: "true", label: "Yes" }, { value: "false", label: "No" }]}
            />
            <Select
              label="Sensitive"
              value={requirementDraft.sensitive ? "true" : "false"}
              onChange={(event) => setRequirementDraft((current) => ({ ...current, sensitive: event.target.value === "true" }))}
              options={[{ value: "true", label: "Yes" }, { value: "false", label: "No" }]}
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setModal(null)}>Cancel</Button>
            <Button type="submit" variant="brand" loading={action.isPending}>Request document</Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={modal === "decision"}
        onClose={() => setModal(null)}
        title="Record application decision"
        description="This records a decision only; it never issues a policy."
      >
        <form onSubmit={submitDecision} className="space-y-4">
          <Select
            label="Outcome"
            value={decision.outcome}
            onChange={(event) => setDecision((current) => ({ ...current, outcome: event.target.value }))}
            options={[
              { value: "approved", label: "Approved" },
              { value: "approved_with_conditions", label: "Approved with conditions" },
              { value: "declined", label: "Declined" },
            ]}
          />
          <Textarea label="Reason" value={decision.reason} onChange={(event) => setDecision((current) => ({ ...current, reason: event.target.value }))} />
          <Textarea label="Notes" value={decision.notes} onChange={(event) => setDecision((current) => ({ ...current, notes: event.target.value }))} />
          <Textarea
            label="Conditions"
            hint="JSON list of objects. Each condition requires a title."
            value={decision.conditions}
            onChange={(event) => setDecision((current) => ({ ...current, conditions: event.target.value }))}
          />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setModal(null)}>Cancel</Button>
            <Button type="submit" variant="lime" loading={action.isPending}>Record decision</Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={modal === "issue"}
        onClose={() => setModal(null)}
        title="Issue multiline policy"
        description="Issue the insurer-approved policy and generate a platform certificate. Finance recognition remains subject to the approved accounting decision."
      >
        <form onSubmit={submitIssue} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Input label="Start date" type="date" required value={issueForm.start_date} onChange={(event) => setIssueForm((current) => ({ ...current, start_date: event.target.value }))} />
            <Input label="End date" type="date" required value={issueForm.end_date} onChange={(event) => setIssueForm((current) => ({ ...current, end_date: event.target.value }))} />
          </div>
          <Input label="Provider reference" hint="Optional insurer policy or certificate reference." value={issueForm.provider_reference} onChange={(event) => setIssueForm((current) => ({ ...current, provider_reference: event.target.value }))} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setModal(null)}>Cancel</Button>
            <Button type="submit" variant="lime" loading={action.isPending}>Issue policy</Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={modal === "pay"}
        onClose={() => setModal(null)}
        title="Pay your premium"
        description="Payment details are fetched from the verified insurer configuration."
        footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button onClick={() => pay.mutate()} loading={pay.isPending} disabled={!payMethod}>Initiate payment</Button></>}
      >
        <div className="space-y-4">
          {directMethods.isLoading && <Alert tone="info">Loading insurer-approved payment methods…</Alert>}
          {directMethods.isError && <Alert>Could not load payment methods for this insurer.</Alert>}
          <Select label="Payment method" value={payMethod} onChange={(event) => setPayMethod(event.target.value)} options={methodOptions} />
          {selectedMethod?.instructions && <Alert tone="info">{selectedMethod.instructions}</Alert>}
          {payMethod === "mpesa" && <Input label="M-Pesa phone" required value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="07XX XXX XXX" />}
          <Alert tone="warning">The policy is issued only after the insurer confirms this payment.</Alert>
        </div>
      </Modal>
    </div>
  );
}
