import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgeCheck, Building2, CheckCircle2, Clock3, FileText, Send, ShieldAlert, Upload } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { formatDate } from "../../lib/format";
import { Alert, Badge, Button, Input, PageLoader, PageHeader, Select, Textarea } from "../../components/ui";
import FileDownload from "../../components/FileDownload";

const DOCUMENT_TYPES = [
  ["certificate_of_incorporation", "Certificate of incorporation"],
  ["ira_license", "Regulatory / IRA licence"],
  ["tax_compliance", "Tax compliance certificate"],
  ["cr12", "CR12 / directors extract"],
  ["audited_financials", "Audited financial statements"],
  ["professional_indemnity", "Professional indemnity"],
  ["representative_id", "Authorised representative ID"],
  ["board_resolution", "Board resolution"],
  ["other", "Other supporting document"],
];

const emptyForm = {
  company_name: "",
  trading_name: "",
  registration_number: "",
  incorporation_country: "Kenya",
  year_established: "",
  tax_id: "",
  regulator_name: "Insurance Regulatory Authority",
  regulator_jurisdiction: "Kenya",
  regulator_reference: "",
  license_number: "",
  license_issue_date: "",
  license_expiry_date: "",
  website: "",
  email: "",
  phone: "",
  address: "",
  county: "",
  description: "",
  representative_name: "",
  representative_position: "",
  representative_email: "",
  representative_phone: "",
  representative_national_id: "",
  interested_categories: [],
};

export default function ProviderOnboarding() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const toast = useToast();
  const membership = user?.memberships?.[0];
  const canManage = Boolean(membership?.permissions?.includes("onboarding")) || ["owner", "admin"].includes(membership?.role) || ["provider_admin", "admin", "super_admin"].includes(user?.role);
  const [form, setForm] = useState(emptyForm);
  const [docType, setDocType] = useState(DOCUMENT_TYPES[0][0]);
  const [replacing, setReplacing] = useState(null);
  const [file, setFile] = useState(null);
  const [error, setError] = useState("");
  const [initialized, setInitialized] = useState(false);

  const application = useQuery({
    queryKey: ["insurer-application", "mine"],
    queryFn: async () => (await api.get("/insurer-applications/mine/")).data,
    enabled: Boolean(membership?.organization_id),
  });
  const categories = useQuery({
    queryKey: ["insurance-categories", "onboarding"],
    queryFn: async () => (await api.get("/insurance-categories/?page_size=50")).data,
  });

  const data = application.data;
  const categoryRows = useMemo(() => listData(categories.data), [categories.data]);

  useEffect(() => {
    if (data && !initialized) {
      setForm({
        ...emptyForm,
        ...Object.fromEntries(Object.keys(emptyForm).map((key) => [key, data[key] ?? emptyForm[key]])),
        year_established: data.year_established || "",
        license_issue_date: data.license_issue_date || "",
        license_expiry_date: data.license_expiry_date || "",
        interested_categories: (data.interested_categories || []).map(String),
      });
      setInitialized(true);
    }
  }, [data, initialized]);

  const save = useMutation({
    mutationFn: async () => {
      const payload = { ...form, year_established: form.year_established ? Number(form.year_established) : null, license_issue_date: form.license_issue_date || null, license_expiry_date: form.license_expiry_date || null };
      return (await api.patch(`/insurer-applications/${data.id}/`, payload)).data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["insurer-application", "mine"] });
      toast.push("Verification application saved.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const upload = useMutation({
    mutationFn: async () => {
      const body = new FormData();
      body.append("document_type", docType);
      body.append("file", file);
      if (replacing) body.append("replaces", replacing);
      return (await api.post(`/insurer-applications/${data.id}/documents/`, body)).data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["insurer-application", "mine"] });
      toast.push(replacing ? "Replacement document uploaded for review." : "Document uploaded for review.", "success");
      setFile(null);
      setReplacing(null);
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const submit = useMutation({
    mutationFn: async () => (await api.post(`/insurer-applications/${data.id}/submit/`)).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["insurer-application", "mine"] });
      toast.push("Application submitted. Platform review can begin.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  if (!membership?.organization_id) return <Alert>No insurer organization is linked to your account.</Alert>;
  if (application.isLoading || categories.isLoading) return <PageLoader label="Loading verification…" />;
  if (application.isError) return <Alert title="We couldn't load your verification application">{getErrorMessage(application.error)}</Alert>;
  if (!data) return null;

  const editable = Boolean(data.can_submit) || data.status === "draft";
  const statusTone = { approved: "green", rejected: "red", suspended: "red", expired: "red", under_review: "amber", submitted: "amber", resubmitted: "amber", information_required: "amber" }[data.status] || "gray";
  const missing = data.missing_requirements || [];
  const documents = data.documents || [];

  function setField(key, value) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function toggleCategory(id) {
    const value = String(id);
    setForm((current) => ({ ...current, interested_categories: current.interested_categories.includes(value) ? current.interested_categories.filter((item) => item !== value) : [...current.interested_categories, value] }));
  }

  function submitForm(event) {
    event.preventDefault();
    setError("");
    save.mutate();
  }

  function submitApplication() {
    setError("");
    submit.mutate();
  }

  function submitDocument(event) {
    event.preventDefault();
    setError("");
    if (!file) { setError("Choose a document to upload."); return; }
    upload.mutate();
  }

  return (
    <div>
      <PageHeader
        eyebrow="Regulatory verification"
        title="Insurer onboarding"
        description="Provide company, regulatory and representative evidence. Only verified insurers can publish products."
        actions={<Badge tone={statusTone}>{data.status_label || data.status}</Badge>}
      />

      {error && <div className="mb-5"><Alert>{error}</Alert></div>}
      {data.status === "information_required" && <div className="mb-5"><Alert tone="warning" title="More information required">{data.status_reason || "Review the platform request and update your application."}</Alert></div>}
      {documents.some((document) => document.status === "replacement_required") && <div className="mb-5"><Alert tone="warning" title="Document replacement required">Open a flagged evidence item and upload a valid replacement. The previous document will be retained as history.</Alert></div>}
      {data.status === "rejected" && <div className="mb-5"><Alert title="Application rejected">{data.status_reason || "Correct the issues described and resubmit."}</Alert></div>}
      {data.status === "suspended" && <div className="mb-5"><Alert title="Insurer suspended">{data.status_reason || "Contact the platform before publishing products."}</Alert></div>}

      <div className="mb-6 surface p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-xs font-bold uppercase tracking-wide text-ink-400">Application</p>
            <p className="mt-1 font-display text-lg font-bold text-ink-950">{data.application_number}</p>
            <p className="mt-1 text-xs text-ink-400">{data.company_name} · created {formatDate(data.created_at)}</p>
          </div>
          <div className="text-right">
            <p className="text-2xl font-bold text-brand-700">{data.progress ?? 0}%</p>
            <p className="text-[10px] uppercase tracking-wide text-ink-400">complete</p>
          </div>
        </div>
        <div className="mt-4 h-2 overflow-hidden rounded-full bg-ink-100"><div className="h-full rounded-full bg-brand-600 transition-all" style={{ width: `${Math.min(100, data.progress || 0)}%` }} /></div>
        {missing.length > 0 && <div className="mt-4 rounded-xl bg-amber-50 p-3 text-xs text-amber-800"><p className="font-bold">Still required before submission</p><ul className="mt-1.5 space-y-1">{missing.map((item) => <li key={item}>• {item}</li>)}</ul></div>}
        {data.status === "under_review" && <Alert tone="info" className="mt-3">Your application is under review. You will be notified if more information is needed.</Alert>}
      </div>

      <div className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
        <form onSubmit={submitForm} className="surface p-5 sm:p-6">
          <div className="flex items-center gap-2"><Building2 className="h-4 w-4 text-brand-700" /><h2 className="font-display text-lg font-bold text-ink-950">Company details</h2></div>
          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            <Input label="Legal company name" required value={form.company_name} onChange={(event) => setField("company_name", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Trading name" value={form.trading_name} onChange={(event) => setField("trading_name", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Registration number" required value={form.registration_number} onChange={(event) => setField("registration_number", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Year established" type="number" value={form.year_established} onChange={(event) => setField("year_established", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Tax ID" value={form.tax_id} onChange={(event) => setField("tax_id", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Incorporation country" value={form.incorporation_country} onChange={(event) => setField("incorporation_country", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Email" type="email" value={form.email} onChange={(event) => setField("email", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Phone" value={form.phone} onChange={(event) => setField("phone", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Website" value={form.website} onChange={(event) => setField("website", event.target.value)} disabled={!editable || !canManage} />
            <Input label="County / region" value={form.county} onChange={(event) => setField("county", event.target.value)} disabled={!editable || !canManage} />
          </div>
          <Textarea className="mt-4" label="Address" value={form.address} onChange={(event) => setField("address", event.target.value)} disabled={!editable || !canManage} />
          <Textarea className="mt-4" label="About the company" value={form.description} onChange={(event) => setField("description", event.target.value)} disabled={!editable || !canManage} />

          <div className="mt-7 flex items-center gap-2"><ShieldAlert className="h-4 w-4 text-brand-700" /><h2 className="font-display text-lg font-bold text-ink-950">Regulatory licence</h2></div>
          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            <Input label="Regulator" value={form.regulator_name} onChange={(event) => setField("regulator_name", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Jurisdiction" value={form.regulator_jurisdiction} onChange={(event) => setField("regulator_jurisdiction", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Regulator reference" value={form.regulator_reference} onChange={(event) => setField("regulator_reference", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Licence number" value={form.license_number} onChange={(event) => setField("license_number", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Licence issue date" type="date" value={form.license_issue_date} onChange={(event) => setField("license_issue_date", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Licence expiry date" type="date" required value={form.license_expiry_date} onChange={(event) => setField("license_expiry_date", event.target.value)} disabled={!editable || !canManage} />
          </div>

          <div className="mt-7 flex items-center gap-2"><BadgeCheck className="h-4 w-4 text-brand-700" /><h2 className="font-display text-lg font-bold text-ink-950">Authorised representative</h2></div>
          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            <Input label="Full name" required value={form.representative_name} onChange={(event) => setField("representative_name", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Position" value={form.representative_position} onChange={(event) => setField("representative_position", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Email" type="email" required value={form.representative_email} onChange={(event) => setField("representative_email", event.target.value)} disabled={!editable || !canManage} />
            <Input label="Phone" value={form.representative_phone} onChange={(event) => setField("representative_phone", event.target.value)} disabled={!editable || !canManage} />
            <Input label="National ID / passport" value={form.representative_national_id} onChange={(event) => setField("representative_national_id", event.target.value)} disabled={!editable || !canManage} />
          </div>

          <div className="mt-7"><h2 className="font-display text-lg font-bold text-ink-950">Insurance classes</h2><p className="mt-1 text-xs text-ink-400">Select every class you are licensed to underwrite. Each class is authorised separately.</p></div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            {categoryRows.map((category) => {
              const checked = form.interested_categories.includes(String(category.id));
              return (
                <label key={category.id} className={`flex items-center gap-3 rounded-xl border p-3 text-sm ${checked ? "border-brand-300 bg-brand-50/60" : "border-ink-100"}`}>
                  <input type="checkbox" checked={checked} onChange={() => toggleCategory(category.id)} disabled={!editable || !canManage} className="h-4 w-4 rounded border-ink-300 text-brand-600" />
                  <span className="font-semibold text-ink-800">{category.name}</span>
                  {category.is_live && <Badge tone="green" className="ml-auto">Live</Badge>}
                </label>
              );
            })}
          </div>

          {editable && canManage && <div className="mt-6 flex justify-end"><Button type="submit" icon={CheckCircle2} loading={save.isPending}>Save application</Button></div>}
        </form>

        <div className="space-y-6">
          <div className="surface p-5">
            <div className="flex items-center gap-2"><FileText className="h-4 w-4 text-brand-700" /><h2 className="font-display text-base font-bold text-ink-950">Required evidence</h2></div>
            <p className="mt-1 text-xs text-ink-400">A certificate of incorporation, regulatory licence and representative ID must be verified by the platform.</p>
            <div className="mt-4 space-y-2">
              {documents.map((document) => (
                <div key={document.id} className="rounded-xl border border-ink-100 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs font-bold text-ink-900">{document.document_type_label || document.document_type}</p>
                    <Badge tone={document.status === "verified" ? "green" : document.status === "rejected" ? "red" : "amber"}>{document.status_label || document.status}</Badge>
                  </div>
                  {document.notes && <p className="mt-2 text-[10px] leading-relaxed text-ink-500">{document.notes}</p>}
                  <div className="mt-2 flex items-center justify-between gap-2 text-[10px] text-ink-400">
                    <span>{formatDate(document.created_at)}</span>
                    <div className="flex items-center gap-3">
                      {document.download_url && <FileDownload url={document.download_url} filename={document.filename} className="font-bold text-brand-700 hover:underline">View</FileDownload>}
                      {canManage && ["rejected", "replacement_required", "replaced"].includes(document.status) && (
                        <button type="button" className="font-bold text-brand-700 hover:underline" onClick={() => { setReplacing(document.id); setDocType(document.document_type); setFile(null); setError(""); }}>Upload replacement</button>
                      )}
                    </div>
                  </div>
                </div>
              ))}
              {!documents.length && <p className="rounded-xl bg-ink-50 p-3 text-xs text-ink-400">No evidence uploaded yet.</p>}
            </div>
            {(editable || replacing || documents.some((document) => ["rejected", "replacement_required", "replaced"].includes(document.status))) && canManage && (
              <form onSubmit={submitDocument} className="mt-4 space-y-3 rounded-xl border border-ink-100 p-4">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-bold text-ink-800">{replacing ? "Upload replacement evidence" : "Upload new evidence"}</p>
                  {replacing && <button type="button" className="text-[10px] font-bold text-ink-500 hover:text-ink-800" onClick={() => { setReplacing(null); setDocType(DOCUMENT_TYPES[0][0]); }}>Cancel replacement</button>}
                </div>
                <Select label="Document type" value={docType} onChange={(event) => setDocType(event.target.value)} options={DOCUMENT_TYPES.map(([value, label]) => ({ value, label }))} />
                <Input label="File" type="file" onChange={(event) => setFile(event.target.files?.[0] || null)} />
                <Button type="submit" size="sm" variant="secondary" icon={Upload} loading={upload.isPending} className="w-full">{replacing ? "Upload replacement" : "Upload evidence"}</Button>
              </form>
            )}
          </div>

          <div className="surface p-5">
            <div className="flex items-center gap-2"><Clock3 className="h-4 w-4 text-brand-600" /><h2 className="font-display text-base font-bold text-ink-950">Review timeline</h2></div>
            <div className="mt-4 space-y-3 text-xs">
              <div className="flex items-center justify-between gap-2"><span className="text-ink-500">Submitted</span><span className="font-semibold text-ink-800">{data.submitted_at ? formatDate(data.submitted_at) : "Not yet"}</span></div>
              <div className="flex items-center justify-between gap-2"><span className="text-ink-500">Reviewed</span><span className="font-semibold text-ink-800">{data.reviewed_at ? formatDate(data.reviewed_at) : "Pending"}</span></div>
              <div className="flex items-center justify-between gap-2"><span className="text-ink-500">Approved</span><span className="font-semibold text-ink-800">{data.approved_at ? formatDate(data.approved_at) : "Pending"}</span></div>
            </div>
            {data.status_reason && <p className="mt-4 rounded-xl bg-ink-50 p-3 text-[10px] leading-relaxed text-ink-500">{data.status_reason}</p>}
          </div>

          {canManage && ["draft", "information_required", "rejected"].includes(data.status) && (
            <div className="surface p-5">
              <p className="text-sm font-bold text-ink-900">Ready for review?</p>
              <p className="mt-1 text-xs leading-relaxed text-ink-500">All required fields and evidence must be complete. The platform will verify documents and regulatory details before approving your organisation.</p>
              <Button className="mt-4 w-full" icon={Send} onClick={submitApplication} loading={submit.isPending} disabled={!data.can_submit}>{data.can_submit ? "Submit application" : "Complete requirements first"}</Button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
