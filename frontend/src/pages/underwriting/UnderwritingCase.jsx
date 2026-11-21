import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Clock3, FileCheck2, FileText, LockKeyhole, ShieldCheck } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import api, { getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { formatDate, formatDateTime, titleize } from "../../lib/format";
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
import { DetailItem } from "../../components/DataTable";

const OPEN_STATUSES = [
  "not_started",
  "submitted",
  "initial_review",
  "underwriting_review",
  "referred",
  "additional_information_required",
];

const DECISIONS = [
  { value: "approved", label: "Approved" },
  { value: "approved_with_conditions", label: "Approved with conditions" },
  { value: "declined", label: "Declined" },
  { value: "pending_external_assessment", label: "Pending external assessment" },
];

const EMPTY_REQUIREMENT = {
  key: "",
  document_type: "identity_document",
  label: "",
  instructions: "",
  sensitivity: "standard",
  required: true,
  due_at: "",
};

const EMPTY_DECISION = { outcome: "approved", reason: "", notes: "", conditions: "[]" };

function basePathFor(role) {
  if (role === "customer") return "/app/underwriting";
  if (role === "broker") return "/broker/underwriting";
  if (["admin", "super_admin"].includes(role)) return "/admin/underwriting";
  return "/provider/underwriting";
}

export default function UnderwritingCase() {
  const { id } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const [error, setError] = useState("");
  const [reason, setReason] = useState("");
  const [assignee, setAssignee] = useState("");
  const [requirement, setRequirement] = useState(EMPTY_REQUIREMENT);
  const [decision, setDecision] = useState(EMPTY_DECISION);
  const [decisionOpen, setDecisionOpen] = useState(false);
  const [selectedDocuments, setSelectedDocuments] = useState({});
  const [reviewNotes, setReviewNotes] = useState({});

  const assessment = useQuery({
    queryKey: ["underwriting-assessment", id],
    queryFn: async () => (await api.get(`/underwriting/assessments/${id}/`)).data,
  });
  const quotationId = assessment.data?.quotation;
  const documents = useQuery({
    queryKey: ["dynamic-quotation-documents", quotationId],
    queryFn: async () => (await api.get(`/dynamic-quotation/quotations/${quotationId}/documents/`)).data,
    enabled: Boolean(quotationId),
  });

  function refresh() {
    queryClient.invalidateQueries({ queryKey: ["underwriting-assessment", id] });
    queryClient.invalidateQueries({ queryKey: ["underwriting-assessments"] });
    queryClient.invalidateQueries({ queryKey: ["dynamic-quotation-documents", quotationId] });
  }

  const action = useMutation({
    mutationFn: async ({ url, payload }) => (await api.post(url, payload || {})).data,
    onSuccess: (_, variables) => {
      refresh();
      setError("");
      setReason("");
      setDecisionOpen(false);
      setDecision(EMPTY_DECISION);
      setRequirement(EMPTY_REQUIREMENT);
      toast.push(variables.message || "Underwriting case updated.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  if (assessment.isLoading) return <PageLoader label="Loading underwriting case…" />;
  if (assessment.isError || !assessment.data) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-16">
        <Alert title="Case unavailable">This underwriting case could not be found or you do not have access to it.</Alert>
      </div>
    );
  }

  const item = assessment.data;
  const basePath = basePathFor(user?.role);
  const isCustomer = user?.role === "customer";
  const isBroker = user?.role === "broker";
  const isInsurer = !isCustomer && !isBroker;
  const documentRows = listData(documents.data);
  const events = listData(item.events);
  const conditions = listData(item.conditions);
  const requirements = listData(item.document_requirements);
  const open = OPEN_STATUSES.includes(item.status);

  function run(url, payload, message) {
    setError("");
    action.mutate({ url, payload, message });
  }

  function transition(name, message) {
    run(`/underwriting/assessments/${id}/${name}/`, { reason }, message);
  }

  function submitDecision(event) {
    event.preventDefault();
    let parsedConditions = [];
    try {
      parsedConditions = JSON.parse(decision.conditions || "[]");
      if (!Array.isArray(parsedConditions)) throw new Error("Conditions must be a JSON array.");
    } catch (parseError) {
      setError(parseError.message || "Conditions must be valid JSON.");
      return;
    }
    run(`/underwriting/assessments/${id}/decide/`, {
      outcome: decision.outcome,
      reason: decision.reason,
      notes: decision.notes,
      conditions: parsedConditions,
    }, "Underwriting decision recorded.");
  }

  function createRequirement(event) {
    event.preventDefault();
    const payload = {
      assessment: item.id,
      key: requirement.key.trim(),
      document_type: requirement.document_type.trim(),
      label: requirement.label.trim(),
      instructions: requirement.instructions.trim(),
      sensitivity: requirement.sensitivity,
      required: requirement.required,
    };
    if (requirement.due_at) payload.due_at = requirement.due_at;
    run("/underwriting/document-requirements/", payload, "Document requirement added.");
  }

  function submitDocument(requirementId) {
    const documentId = selectedDocuments[requirementId] || documentRows[0]?.id;
    if (!documentId) {
      setError("Upload a document on the source quotation before submitting it.");
      return;
    }
    run(`/underwriting/document-requirements/${requirementId}/submit/`, { document: documentId }, "Document submitted.");
  }

  function reviewDocument(requirementId, verified) {
    run(`/underwriting/document-requirements/${requirementId}/review/`, {
      verified,
      reason: reviewNotes[requirementId] || "",
    }, verified ? "Document verified." : "Document rejected.");
  }

  return (
    <div>
      <Link to={basePath} className="inline-flex items-center gap-1 text-xs font-semibold text-brand-600"><ArrowLeft className="h-3.5 w-3.5" /> Back to underwriting</Link>

      <PageHeader
        eyebrow={item.reference}
        title={item.product_name || "Underwriting case"}
        description={`${item.insurer_name || "Insurer"} · ${titleize(item.category_code)} · Application ${item.application_reference || "—"}`}
        actions={<StatusBadge status={item.status} />}
      />

      {error && <div className="mb-5"><Alert>{error}</Alert></div>}

      <div className="grid gap-6 xl:grid-cols-[1fr_340px]">
        <div className="space-y-6">
          <section className="surface p-6">
            <SectionTitle
              title={isInsurer ? "Case record" : "Review progress"}
              description={isInsurer ? "Recorded snapshots and advisory assessment used for this case." : item.customer_summary || "Your underwriting review is in progress."}
            />
            <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <DetailItem label="Case reference">{item.reference}</DetailItem>
              <DetailItem label="Current status">{titleize(item.status)}</DetailItem>
              <DetailItem label="Decision">{item.decision ? titleize(item.decision) : "Pending"}</DetailItem>
              <DetailItem label="Questionnaire">{item.questionnaire_version ? `v${item.questionnaire_version}` : "—"}</DetailItem>
              {isInsurer && <DetailItem label="Rule set">{item.rule_set_version ? `v${item.rule_set_version}` : "Not applied"}</DetailItem>}
              {isInsurer && <DetailItem label="Assigned">{item.assigned_to_name || "Unassigned"}</DetailItem>}
              <DetailItem label="Created">{formatDate(item.created_at)}</DetailItem>
              {item.expires_at && <DetailItem label="Expires">{formatDate(item.expires_at)}</DetailItem>}
              {isInsurer && <DetailItem label="Sensitive answers">{item.sensitive_answer_count ?? 0} stored securely</DetailItem>}
            </div>
            {!isInsurer && item.customer_summary && <div className="mt-5 rounded-xl bg-brand-50 p-4 text-xs leading-relaxed text-brand-800">{item.customer_summary}</div>}
            {isInsurer && item.assessment_summary && <div className="mt-5 rounded-xl bg-ink-50 p-4 text-xs leading-relaxed text-ink-600">{item.assessment_summary}</div>}
            {isInsurer && item.recommendation && <div className="mt-3"><Badge tone="blue">Advisory: {titleize(item.recommendation)}</Badge></div>}
          </section>

          <section className="surface p-6">
            <SectionTitle title="Requested documents" description="Requirements and recorded submissions for this case." />

            {isInsurer && (
              <form onSubmit={createRequirement} className="mt-5 grid gap-3 rounded-2xl border border-ink-100 p-4 sm:grid-cols-2 lg:grid-cols-3">
                <Input label="Key" required value={requirement.key} onChange={(event) => setRequirement({ ...requirement, key: event.target.value.toLowerCase().replace(/[^a-z0-9_]/g, "_") })} placeholder="identity_document" />
                <Input label="Document type" required value={requirement.document_type} onChange={(event) => setRequirement({ ...requirement, document_type: event.target.value })} />
                <Input label="Label" required value={requirement.label} onChange={(event) => setRequirement({ ...requirement, label: event.target.value })} />
                <Input label="Instructions" className="lg:col-span-2" value={requirement.instructions} onChange={(event) => setRequirement({ ...requirement, instructions: event.target.value })} />
                <Select label="Sensitivity" value={requirement.sensitivity} onChange={(event) => setRequirement({ ...requirement, sensitivity: event.target.value })} options={[{ value: "standard", label: "Standard" }, { value: "sensitive", label: "Sensitive" }]} />
                <Input label="Due date" type="date" value={requirement.due_at} onChange={(event) => setRequirement({ ...requirement, due_at: event.target.value })} />
                <label className="flex items-end gap-2 pb-2 text-xs font-semibold text-ink-700">
                  <input type="checkbox" checked={requirement.required} onChange={(event) => setRequirement({ ...requirement, required: event.target.checked })} />
                  Required
                </label>
                <div className="flex items-end lg:col-span-3">
                  <Button type="submit" size="sm" variant="secondary" loading={action.isPending}>Add requirement</Button>
                </div>
              </form>
            )}

            <div className="mt-5 space-y-3">
              {requirements.map((entry) => (
                <div key={entry.id} className="rounded-xl border border-ink-100 p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="flex items-start gap-2">
                      <FileText className="mt-0.5 h-4 w-4 text-brand-600" />
                      <div>
                        <p className="text-xs font-bold text-ink-900">{entry.label || titleize(entry.document_type)}</p>
                        <p className="mt-1 text-[11px] text-ink-500">{entry.instructions || "No additional instructions."}</p>
                        <div className="mt-2 flex flex-wrap gap-2">
                          <Badge tone={entry.status === "verified" ? "green" : entry.status === "submitted" ? "blue" : "gray"}>{titleize(entry.status)}</Badge>
                          {entry.required && <Badge>Required</Badge>}
                          {entry.sensitivity === "sensitive" && <Badge tone="purple"><LockKeyhole className="mr-1 h-3 w-3" /> Sensitive</Badge>}
                        </div>
                      </div>
                    </div>
                    <span className="text-[11px] text-ink-400">{entry.submitted_file_name || (entry.due_at ? `Due ${formatDate(entry.due_at)}` : "")}</span>
                  </div>

                  {!isInsurer && !["submitted", "verified"].includes(entry.status) && (
                    <div className="mt-4 flex flex-wrap items-end gap-3">
                      <Select
                        label="Uploaded document"
                        value={selectedDocuments[entry.id] || documentRows[0]?.id || ""}
                        onChange={(event) => setSelectedDocuments({ ...selectedDocuments, [entry.id]: event.target.value })}
                        options={documentRows.map((document) => ({ value: document.id, label: document.original_name || titleize(document.document_type) }))}
                        placeholder={documentRows.length ? "Choose a document" : "No uploaded documents"}
                        className="min-w-56 flex-1"
                      />
                      <Button size="sm" loading={action.isPending} onClick={() => submitDocument(entry.id)}>Submit document</Button>
                    </div>
                  )}

                  {isInsurer && entry.status === "submitted" && (
                    <div className="mt-4 flex flex-wrap items-end gap-3">
                      <Input label="Review note" value={reviewNotes[entry.id] || ""} onChange={(event) => setReviewNotes({ ...reviewNotes, [entry.id]: event.target.value })} placeholder="Optional note" className="min-w-56 flex-1" />
                      <Button size="sm" loading={action.isPending} icon={FileCheck2} onClick={() => reviewDocument(entry.id, true)}>Verify</Button>
                      <Button size="sm" variant="danger-soft" loading={action.isPending} onClick={() => reviewDocument(entry.id, false)}>Reject</Button>
                    </div>
                  )}
                  {isInsurer && entry.reviewer_note && <p className="mt-3 text-[11px] text-ink-500">Reviewer note: {entry.reviewer_note}</p>}
                </div>
              ))}
              {!requirements.length && <p className="rounded-xl bg-ink-50 p-4 text-center text-xs text-ink-400">No documents have been requested.</p>}
            </div>
          </section>

          {conditions.length > 0 && (
            <section className="surface p-6">
              <SectionTitle title="Conditions" description="Recorded conditions, exclusions, limitations and external assessment requirements." />
              <div className="mt-5 space-y-3">
                {conditions.map((condition) => (
                  <div key={condition.id} className="rounded-xl border border-ink-100 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <p className="text-xs font-bold text-ink-900">{condition.title}</p>
                        <p className="mt-1 text-[11px] text-ink-500">{condition.description || condition.required_action || "No additional action recorded."}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge tone={condition.status === "satisfied" ? "green" : condition.status === "waived" ? "gray" : "blue"}>{titleize(condition.status)}</Badge>
                        {isInsurer && condition.status === "pending" && (
                          <>
                            <Button size="sm" variant="secondary" loading={action.isPending} onClick={() => run(`/underwriting/conditions/${condition.id}/satisfy/`, {}, "Condition satisfied.")}>Satisfy</Button>
                            <Button size="sm" variant="ghost" loading={action.isPending} onClick={() => run(`/underwriting/conditions/${condition.id}/waive/`, {}, "Condition waived.")}>Waive</Button>
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          <section className="surface p-6">
            <SectionTitle title="Timeline" description={isInsurer ? "Recorded actions, reasons and status changes." : "Recorded progress updates for this case."} />
            <div className="mt-5 space-y-3">
              {events.map((event) => (
                <div key={event.id} className="flex gap-3 rounded-xl border border-ink-100 p-3">
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-brand-50 text-brand-600"><Clock3 className="h-4 w-4" /></span>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-xs font-bold text-ink-900">{titleize(event.action)}</p>
                      {event.to_status && <Badge tone="blue">{titleize(event.to_status)}</Badge>}
                    </div>
                    <p className="mt-1 text-[11px] text-ink-400">{formatDateTime(event.created_at)}{event.actor_name ? ` · ${event.actor_name}` : ""}</p>
                    {event.reason && <p className="mt-1 text-xs text-ink-600">{event.reason}</p>}
                  </div>
                </div>
              ))}
              {!events.length && <p className="rounded-xl bg-ink-50 p-4 text-center text-xs text-ink-400">No events recorded yet.</p>}
            </div>
          </section>
        </div>

        <aside className="space-y-6">
          <section className="surface p-6">
            <h2 className="font-display text-lg font-bold text-ink-950">Outcome</h2>
            {item.decision ? (
              <div className="mt-4 rounded-2xl bg-brand-50 p-4">
                <p className="text-[11px] font-bold uppercase tracking-wide text-brand-700">Recorded decision</p>
                <p className="mt-2 font-display text-lg font-bold text-brand-800">{titleize(item.decision)}</p>
                {item.decided_at && <p className="mt-1 text-[11px] text-brand-700">{formatDateTime(item.decided_at)}</p>}
              </div>
            ) : (
              <div className="mt-4 rounded-2xl bg-ink-50 p-4">
                <p className="text-sm font-semibold text-ink-800">Awaiting decision</p>
                <p className="mt-1 text-xs leading-relaxed text-ink-500">No final underwriting decision has been recorded.</p>
              </div>
            )}
            {isInsurer && item.decision_reason && <p className="mt-3 text-xs text-ink-600">Reason: {item.decision_reason}</p>}
            {isInsurer && item.decision_notes && <p className="mt-2 text-xs text-ink-600">Notes: {item.decision_notes}</p>}
            <div className="mt-4 flex items-center gap-2 text-[11px] text-ink-400"><ShieldCheck className="h-3.5 w-3.5" /> Insurer-managed decision record</div>
          </section>

          {isInsurer && (
            <section className="surface p-6">
              <h2 className="font-display text-lg font-bold text-ink-950">Case actions</h2>
              <div className="mt-4 space-y-2">
                <Button className="w-full" variant="secondary" loading={action.isPending} onClick={() => run(`/underwriting/assessments/${id}/assess/`, {}, "Advisory assessment refreshed.")}>Refresh advisory assessment</Button>
                {open && <Button className="w-full" variant="secondary" loading={action.isPending} onClick={() => transition("start_review", "Initial review started.")}>Start review</Button>}
                {item.status === "initial_review" && <Button className="w-full" variant="secondary" loading={action.isPending} onClick={() => transition("under_review", "Case moved to underwriting review.")}>Move to underwriting review</Button>}
                {open && <Button className="w-full" variant="secondary" loading={action.isPending} onClick={() => transition("request_information", "Additional information requested.")}>Request information</Button>}
                {open && <Button className="w-full" variant="secondary" loading={action.isPending} onClick={() => transition("refer", "Case referred.")}>Refer case</Button>}
                {open && <Button className="w-full" loading={action.isPending} onClick={() => setDecisionOpen(true)}>Record decision</Button>}
                <Textarea label="Action reason" value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Optional or required reason" rows={3} />
                <div className="flex gap-2">
                  <Input label="Assign to user ID" value={assignee} onChange={(event) => setAssignee(event.target.value)} placeholder="UUID" />
                  <div className="flex items-end">
                    <Button size="sm" variant="secondary" disabled={!assignee.trim()} loading={action.isPending} onClick={() => run(`/underwriting/assessments/${id}/assign/`, { user: assignee.trim(), reason }, "Case assigned.")}>Assign</Button>
                  </div>
                </div>
                {item.assigned_to && <Button className="w-full" variant="ghost" loading={action.isPending} onClick={() => run(`/underwriting/assessments/${id}/unassign/`, { reason }, "Case unassigned.")}>Unassign</Button>}
                {open && <Button className="w-full" variant="danger-soft" loading={action.isPending} onClick={() => transition("expire", "Case expired.")}>Expire case</Button>}
              </div>
            </section>
          )}

          {!isInsurer && (
            <section className="surface p-6">
              <h2 className="font-display text-lg font-bold text-ink-950">Your actions</h2>
              <div className="mt-4 space-y-2">
                {item.status === "additional_information_required" && (
                  <Button className="w-full" loading={action.isPending} onClick={() => transition("provide_information", "Information provided.")}>Information submitted</Button>
                )}
                {isCustomer && open && (
                  <Button className="w-full" variant="danger-soft" loading={action.isPending} onClick={() => transition("withdraw", "Case withdrawn.")}>Withdraw case</Button>
                )}
                <p className="text-[11px] leading-relaxed text-ink-400">Upload supporting files on the source quotation, then submit the matching document requirement above.</p>
              </div>
            </section>
          )}
        </aside>
      </div>

      <Modal
        open={decisionOpen}
        onClose={() => setDecisionOpen(false)}
        title="Record underwriting decision"
        description="The decision is recorded with the active insurer authority and audit history."
        footer={<><Button variant="secondary" onClick={() => setDecisionOpen(false)}>Cancel</Button><Button form="underwriting-decision-form" type="submit" loading={action.isPending}>Record decision</Button></>}
      >
        <form id="underwriting-decision-form" onSubmit={submitDecision} className="space-y-4">
          <Select label="Outcome" value={decision.outcome} onChange={(event) => setDecision({ ...decision, outcome: event.target.value })} options={DECISIONS} />
          <Textarea label="Reason" value={decision.reason} onChange={(event) => setDecision({ ...decision, reason: event.target.value })} placeholder="Recorded decision reason" />
          <Textarea label="Internal notes" value={decision.notes} onChange={(event) => setDecision({ ...decision, notes: event.target.value })} placeholder="Internal underwriting notes" />
          <Textarea label="Conditions JSON" value={decision.conditions} onChange={(event) => setDecision({ ...decision, conditions: event.target.value })} placeholder='[{"kind":"condition","title":"Medical review","description":"Complete the requested assessment","due_days":14}]' />
          <p className="text-[11px] leading-relaxed text-ink-400">Conditions must be a JSON array using supported condition fields. Unsupported syntax is rejected by the server.</p>
        </form>
      </Modal>
    </div>
  );
}
