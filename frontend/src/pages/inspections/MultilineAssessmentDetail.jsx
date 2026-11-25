import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useLocation, useParams } from "react-router-dom";
import { ArrowLeft, CalendarCheck, CheckCircle2, ClipboardCheck, MapPin, Play, ShieldCheck } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { ASSESSMENT_RECOMMENDATIONS } from "../../lib/constants";
import { formatDateTime } from "../../lib/format";
import { Alert, Button, Input, Modal, PageLoader, Select, StatusBadge, Textarea } from "../../components/ui";
import { DetailItem } from "../../components/DataTable";
import FileDownload from "../../components/FileDownload";

export default function MultilineAssessmentDetail() {
  const { id } = useParams();
  const location = useLocation();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const toast = useToast();
  const routePrefix = location.pathname.startsWith("/inspector") ? "/inspector" : location.pathname.startsWith("/claims") ? "/claims" : "/inspections";
  const listPath = `${routePrefix}/multiline-assessments`;
  const [modal, setModal] = useState(null);
  const [error, setError] = useState("");
  const [scheduleForm, setScheduleForm] = useState({ inspector: "", scheduled_at: "", location: "" });
  const [startNotes, setStartNotes] = useState("");
  const [completeForm, setCompleteForm] = useState({ report_summary: "", findings: "{}", recommendation: "approve", report_file: null });

  const query = useQuery({
    queryKey: ["multiline-assessment", id],
    queryFn: async () => (await api.get(`/inspections/multiline-assessments/${id}/`)).data,
  });
  const assessment = query.data;
  const orgId = user?.memberships?.[0]?.organization_id;
  const isAdmin = ["admin", "super_admin"].includes(user?.role);
  const isStaff = ["provider_admin", "provider_staff", "claims_officer", "admin", "super_admin"].includes(user?.role);

  const members = useQuery({
    queryKey: ["organization-members", orgId],
    queryFn: async () => (await api.get(`/organizations/${orgId}/members/`)).data,
    enabled: Boolean(orgId) && isStaff,
  });
  const adminInspectors = useQuery({
    queryKey: ["inspectors", "admin"],
    queryFn: async () => (await api.get("/auth/users/?role=inspector&page_size=100")).data,
    enabled: isAdmin,
  });

  const inspectorOptions = isAdmin
    ? listData(adminInspectors.data).map((inspector) => ({ value: inspector.id, label: inspector.full_name || inspector.email }))
    : listData(members.data).filter((member) => member.user_role === "inspector" || member.role === "inspector").map((member) => ({ value: member.user, label: member.user_name }));

  const canSchedule = useMemo(() => Boolean(assessment) && ["requested", "scheduled"].includes(assessment.status) && isStaff, [assessment, isStaff]);
  const assignedInspector = Boolean(assessment) && user?.id === assessment.inspector;
  const canStart = Boolean(assessment) && assessment.status === "scheduled" && assignedInspector;
  const canComplete = Boolean(assessment) && ["scheduled", "in_progress"].includes(assessment.status) && assignedInspector;
  const canCancel = Boolean(assessment) && assessment.status !== "completed" && (isStaff || assessment.requested_by === user?.id);

  const action = useMutation({
    mutationFn: async ({ key, formData, json }) => (await api.post(`/inspections/multiline-assessments/${id}/${key}/`, formData || json, formData ? { headers: { "Content-Type": "multipart/form-data" } } : undefined)).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["multiline-assessment", id] });
      queryClient.invalidateQueries({ queryKey: ["multiline-assessments"] });
      queryClient.invalidateQueries({ queryKey: ["claims"] });
      toast.push("Multiline assessment updated.", "success");
      setModal(null);
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  if (query.isLoading) return <PageLoader />;
  if (query.isError) return <Alert>Could not load this multiline assessment.</Alert>;

  function openSchedule() {
    setError("");
    setScheduleForm({
      inspector: assessment.inspector || "",
      scheduled_at: assessment.scheduled_at ? assessment.scheduled_at.slice(0, 16) : "",
      location: assessment.location || "",
    });
    setModal("schedule");
  }

  function openComplete() {
    setError("");
    setCompleteForm({
      report_summary: assessment.report_summary || "",
      findings: JSON.stringify(assessment.findings || {}, null, 2),
      recommendation: assessment.recommendation || "approve",
      report_file: null,
    });
    setModal("complete");
  }

  function submitSchedule(event) {
    event?.preventDefault();
    setError("");
    if (!scheduleForm.inspector || !scheduleForm.scheduled_at || !scheduleForm.location.trim()) {
      setError("Choose an inspector and enter the schedule and location.");
      return;
    }
    const scheduledAt = new Date(scheduleForm.scheduled_at);
    if (Number.isNaN(scheduledAt.getTime())) {
      setError("Enter a valid assessment date and time.");
      return;
    }
    action.mutate({
      key: "schedule",
      json: {
        inspector: scheduleForm.inspector,
        scheduled_at: scheduledAt.toISOString(),
        location: scheduleForm.location.trim(),
      },
    });
  }

  function submitComplete(event) {
    event?.preventDefault();
    setError("");
    if (!completeForm.report_summary.trim()) {
      setError("Enter an assessment report summary.");
      return;
    }
    let findings;
    try {
      findings = JSON.parse(completeForm.findings || "{}");
    } catch {
      setError("Findings must be valid JSON.");
      return;
    }
    const body = new FormData();
    body.append("report_summary", completeForm.report_summary);
    body.append("findings", JSON.stringify(findings));
    body.append("recommendation", completeForm.recommendation);
    if (completeForm.report_file) body.append("report_file", completeForm.report_file);
    action.mutate({ key: "complete", formData: body });
  }

  return (
    <div>
      <Link to={listPath} className="mb-4 inline-flex items-center gap-1.5 text-xs font-semibold text-ink-500 hover:text-ink-900"><ArrowLeft className="h-3.5 w-3.5" /> Back to multiline assessments</Link>
      <div className="mb-7 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <p className="eyebrow">{assessment.assessment_number}</p>
            <StatusBadge status={assessment.status} />
          </div>
          <h1 className="mt-2 font-display text-2xl font-bold tracking-tight text-ink-950 sm:text-3xl">{assessment.subject_summary?.label || "Multiline loss assessment"}</h1>
          <p className="mt-2 text-sm text-ink-500">{assessment.category_code || "multiline"} · {assessment.insurer_name || "Insurer"}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canStart && <Button icon={Play} onClick={() => { setError(""); setStartNotes(""); setModal("start"); }}>Start assessment</Button>}
          {canComplete && <Button variant="lime" icon={CheckCircle2} onClick={openComplete}>Complete</Button>}
          {canSchedule && <Button variant="secondary" icon={CalendarCheck} onClick={openSchedule}>{assessment.status === "scheduled" ? "Reschedule" : "Schedule"}</Button>}
          {canCancel && <Button variant="danger-soft" onClick={() => action.mutate({ key: "cancel", json: {} })}>Cancel</Button>}
        </div>
      </div>

      {error && <div className="mb-5"><Alert>{error}</Alert></div>}

      <div className="grid gap-6 xl:grid-cols-[1.25fr_0.75fr]">
        <div className="space-y-6">
          <div className="surface p-6">
            <h2 className="font-display text-lg font-bold text-ink-950">Assessment details</h2>
            <div className="mt-5 grid gap-5 sm:grid-cols-3">
              <DetailItem label="Inspector">{assessment.inspector_name || "Unassigned"}</DetailItem>
              <DetailItem label="Requested by">{assessment.requested_by_name || "—"}</DetailItem>
              <DetailItem label="Organization">{assessment.insurer_name || "—"}</DetailItem>
              <DetailItem label="Scheduled">{assessment.scheduled_at ? formatDateTime(assessment.scheduled_at) : "Not scheduled"}</DetailItem>
              <DetailItem label="Location"><span className="inline-flex items-center gap-1"><MapPin className="h-3.5 w-3.5 text-ink-400" />{assessment.location || "—"}</span></DetailItem>
              <DetailItem label="Completed">{assessment.completed_at ? formatDateTime(assessment.completed_at) : "—"}</DetailItem>
              <DetailItem label="Recommendation">{assessment.recommendation || "—"}</DetailItem>
            </div>
            {assessment.notes && <div className="mt-5 rounded-xl bg-ink-50 p-4 text-sm leading-relaxed text-ink-600">{assessment.notes}</div>}
          </div>

          <div className="surface p-6">
            <div className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-emerald-600" /><h2 className="font-display text-base font-bold text-ink-950">Assessment report</h2></div>
            <p className="mt-3 text-sm leading-relaxed text-ink-600">{assessment.report_summary || "No report has been recorded yet."}</p>
            {Object.keys(assessment.findings || {}).length > 0 && (
              <pre className="mt-4 overflow-auto rounded-xl bg-ink-950 p-4 text-[11px] leading-relaxed text-white/80">{JSON.stringify(assessment.findings, null, 2)}</pre>
            )}
            {assessment.report_download_url && (
              <div className="mt-4">
                <FileDownload url={assessment.report_download_url} filename={assessment.report_filename} className="text-xs font-semibold text-brand-700 hover:underline">Download report</FileDownload>
              </div>
            )}
          </div>
        </div>

        <div className="rounded-3xl bg-gradient-to-br from-ink-950 via-ink-900 to-brand-900 p-6 text-white">
          <ClipboardSummary assessment={assessment} />
          <p className="mt-4 text-xs leading-relaxed text-white/55">Multiline assessments use category-neutral findings and recommendations. Vehicle-only damage tools are not shown.</p>
        </div>
      </div>

      <Modal
        open={modal === "schedule"}
        onClose={() => setModal(null)}
        title={assessment.status === "scheduled" ? "Reschedule multiline assessment" : "Schedule multiline assessment"}
        footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button onClick={submitSchedule} loading={action.isPending}>Schedule</Button></>}
      >
        <div className="space-y-4">
          {error && <Alert>{error}</Alert>}
          <Select label="Inspector" required placeholder="Select inspector" value={scheduleForm.inspector} onChange={(event) => setScheduleForm((current) => ({ ...current, inspector: event.target.value }))} options={inspectorOptions} />
          <Input label="Scheduled at" type="datetime-local" required value={scheduleForm.scheduled_at} onChange={(event) => setScheduleForm((current) => ({ ...current, scheduled_at: event.target.value }))} />
          <Input label="Location" required value={scheduleForm.location} onChange={(event) => setScheduleForm((current) => ({ ...current, location: event.target.value }))} />
          {!inspectorOptions.length && <Alert tone="warning">No inspectors found. Add an inspector member first.</Alert>}
        </div>
      </Modal>

      <Modal
        open={modal === "start"}
        onClose={() => setModal(null)}
        title="Start multiline assessment"
        footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button onClick={() => action.mutate({ key: "start", json: { notes: startNotes } })} loading={action.isPending}>Start</Button></>}
      >
        <div className="space-y-4">
          {error && <Alert>{error}</Alert>}
          <Textarea label="Notes" value={startNotes} onChange={(event) => setStartNotes(event.target.value)} placeholder="Optional" />
        </div>
      </Modal>

      <Modal
        open={modal === "complete"}
        onClose={() => setModal(null)}
        title="Complete multiline assessment"
        footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button variant="lime" icon={CheckCircle2} onClick={submitComplete} loading={action.isPending}>Complete assessment</Button></>}
      >
        <div className="space-y-4">
          {error && <Alert>{error}</Alert>}
          <Textarea label="Report summary" required value={completeForm.report_summary} onChange={(event) => setCompleteForm((current) => ({ ...current, report_summary: event.target.value }))} placeholder="Findings and assessment conclusion" />
          <Textarea label="Findings (JSON)" value={completeForm.findings} onChange={(event) => setCompleteForm((current) => ({ ...current, findings: event.target.value }))} />
          <Select label="Recommendation" required value={completeForm.recommendation} onChange={(event) => setCompleteForm((current) => ({ ...current, recommendation: event.target.value }))} options={ASSESSMENT_RECOMMENDATIONS} />
          <Input label="Report file" type="file" onChange={(event) => setCompleteForm((current) => ({ ...current, report_file: event.target.files?.[0] || null }))} />
        </div>
      </Modal>
    </div>
  );
}

function ClipboardSummary({ assessment }) {
  return (
    <>
      <ClipboardCheckIcon />
      <p className="mt-4 font-display text-2xl font-bold tracking-tight">{assessment.category_code || "Multiline"}</p>
      <p className="mt-1 text-xs text-white/50">Category-neutral loss assessment</p>
      <div className="mt-4 space-y-2 text-xs text-white/60">
        <p>Claim: {assessment.claim ? "Linked" : "Policy assessment"}</p>
        <p>Policy: {assessment.multiline_policy ? "Linked" : "—"}</p>
        <p>Status: {assessment.status?.replace(/_/g, " ")}</p>
      </div>
    </>
  );
}

function ClipboardCheckIcon() {
  return <ClipboardCheck className="h-7 w-7 text-lime-300" />;
}
