import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Clock3, Download, FileText, GitCompareArrows, LockKeyhole, ShieldCheck } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import api, { downloadFile, getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { formatCurrency, formatDate, formatDateTime, titleize } from "../../lib/format";
import { Alert, Badge, Button, Input, PageLoader, SectionTitle, Select, StatusBadge } from "../../components/ui";
import { DetailItem } from "../../components/DataTable";
import { toggleQuoteCompareId } from "./DynamicQuotationCompare";

const REVIEWABLE = ["pending_review", "under_review", "quoted"];

export default function DynamicQuotationDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const [error, setError] = useState("");
  const [documentType, setDocumentType] = useState("supporting_document");
  const [sensitivity, setSensitivity] = useState("standard");
  const [file, setFile] = useState(null);

  const quotation = useQuery({
    queryKey: ["dynamic-quotation", id],
    queryFn: async () => (await api.get(`/dynamic-quotation/quotations/${id}/`)).data,
  });
  const events = useQuery({
    queryKey: ["dynamic-quotation-events", id],
    queryFn: async () => (await api.get(`/dynamic-quotation/quotations/${id}/events/`)).data,
  });
  const documents = useQuery({
    queryKey: ["dynamic-quotation-documents", id],
    queryFn: async () => (await api.get(`/dynamic-quotation/quotations/${id}/documents/`)).data,
  });

  function refresh() {
    queryClient.invalidateQueries({ queryKey: ["dynamic-quotation", id] });
    queryClient.invalidateQueries({ queryKey: ["dynamic-quotation-events", id] });
    queryClient.invalidateQueries({ queryKey: ["dynamic-quotation-documents", id] });
    queryClient.invalidateQueries({ queryKey: ["dynamic-quotations"] });
  }

  const action = useMutation({
    mutationFn: async ({ url, payload }) => (await api.post(url, payload || {})).data,
    onSuccess: (data, variables) => {
      refresh();
      toast.push(variables.message || "Quotation updated.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const upload = useMutation({
    mutationFn: async () => {
      const body = new FormData();
      body.append("document_type", documentType);
      body.append("sensitivity", sensitivity);
      body.append("file", file);
      return (await api.post(`/dynamic-quotation/quotations/${id}/documents/`, body, { headers: { "Content-Type": "multipart/form-data" } })).data;
    },
    onSuccess: () => {
      refresh();
      setFile(null);
      toast.push("Document uploaded.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  if (quotation.isLoading) return <PageLoader label="Loading quotation…" />;
  if (quotation.isError || !quotation.data) return <div className="mx-auto max-w-4xl px-4 py-16"><Alert title="Quotation unavailable">This quotation could not be found or you do not have access to it.</Alert></div>;

  const item = quotation.data;
  const premium = item.premium;
  const isCustomer = user?.role === "customer";
  const eventRows = listData(events.data);
  const documentRows = listData(documents.data);

  function download(document) {
    const path = document.download_url || `/api/v1/dynamic-quotation/quotations/${id}/documents/${document.id}/download/`;
    downloadFile(path, document.original_name || "document");
  }

  return (
    <div>
      <Link to={isCustomer ? "/app/quotations" : "/provider/quotations"} className="inline-flex items-center gap-1 text-xs font-semibold text-brand-600"><ArrowLeft className="h-3.5 w-3.5" /> Back to quotations</Link>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1fr_340px]">
        <div className="space-y-6">
          <section className="surface p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <p className="eyebrow">{item.reference}</p>
                <h1 className="mt-2 font-display text-2xl font-bold text-ink-950">{item.product_name}</h1>
                <p className="mt-1 text-sm text-ink-500">{item.insurer_name} · {titleize(item.category_code)}</p>
              </div>
              <StatusBadge status={item.status} />
            </div>
            <div className="mt-6 grid gap-4 sm:grid-cols-3">
              <DetailItem label="Submitted">{formatDate(item.submitted_at)}</DetailItem>
              <DetailItem label="Customer type">{titleize(item.customer_type)}</DetailItem>
              <DetailItem label="Questionnaire">v{item.questionnaire_version}</DetailItem>
              <DetailItem label="Insurer reference">{item.reference}</DetailItem>
              <DetailItem label="Valid until">{formatDate(item.expires_at)}</DetailItem>
              <DetailItem label="Sensitive answers">{item.sensitive_answer_count ?? 0} stored securely</DetailItem>
            </div>
            {item.message && <Alert tone="info" className="mt-5">{item.message}</Alert>}
            {item.declined_reason && <Alert tone="warning" className="mt-3">Declined: {item.declined_reason}</Alert>}
            {error && <Alert className="mt-3">{error}</Alert>}
          </section>

          <section className="surface p-6">
            <SectionTitle title="Timeline" description="Recorded insurer and customer activity for this request." />
            <div className="space-y-3">
              {eventRows.map((event) => (
                <div key={event.id} className="flex gap-3 rounded-xl border border-ink-100 p-3">
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-brand-50 text-brand-600"><Clock3 className="h-4 w-4" /></span>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2"><p className="text-xs font-bold text-ink-900">{titleize(event.action)}</p>{event.to_status && <Badge tone="blue">{titleize(event.to_status)}</Badge>}</div>
                    <p className="mt-1 text-[11px] text-ink-400">{formatDateTime(event.created_at)}{event.actor_email ? ` · ${event.actor_email}` : ""}</p>
                    {event.reason && <p className="mt-1 text-xs text-ink-600">{event.reason}</p>}
                  </div>
                </div>
              ))}
              {!eventRows.length && <p className="rounded-xl bg-ink-50 p-4 text-center text-xs text-ink-400">No events recorded yet.</p>}
            </div>
          </section>

          <section className="surface p-6">
            <SectionTitle title="Documents" description="Upload and download supporting evidence for this quotation." />
            <div className="grid gap-3 sm:grid-cols-[1fr_160px_180px_auto]">
              <Input label="Document type" value={documentType} onChange={(event) => setDocumentType(event.target.value)} />
              <Select label="Sensitivity" value={sensitivity} onChange={(event) => setSensitivity(event.target.value)} options={[{ value: "standard", label: "Standard" }, { value: "sensitive", label: "Sensitive" }]} />
              <div>
                <p className="label">File</p>
                <input type="file" onChange={(event) => setFile(event.target.files?.[0] || null)} className="control" aria-label="Supporting document" />
              </div>
              <div className="flex items-end"><Button variant="secondary" disabled={!file} loading={upload.isPending} onClick={() => upload.mutate()}>Upload</Button></div>
            </div>
            <div className="mt-5 space-y-2">
              {documentRows.map((document) => (
                <div key={document.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-ink-100 p-3">
                  <div className="flex items-center gap-2">
                    <FileText className="h-4 w-4 text-brand-600" />
                    <div><p className="text-xs font-bold text-ink-900">{document.original_name}</p><p className="text-[11px] text-ink-400">{titleize(document.document_type)} · {formatDate(document.created_at)}</p></div>
                    {document.sensitivity === "sensitive" && <Badge tone="purple"><LockKeyhole className="mr-1 h-3 w-3" /> Sensitive</Badge>}
                  </div>
                  <Button size="sm" variant="ghost" icon={Download} onClick={() => download(document)}>Download</Button>
                </div>
              ))}
              {!documentRows.length && <p className="rounded-xl bg-ink-50 p-4 text-center text-xs text-ink-400">No documents uploaded.</p>}
            </div>
          </section>
        </div>

        <aside className="space-y-6">
          <section className="surface p-6">
            <h2 className="font-display text-lg font-bold text-ink-950">Outcome</h2>
            {premium?.final_premium ? (
              <div className="mt-4 rounded-2xl bg-brand-50 p-4">
                <p className="text-[11px] font-bold uppercase tracking-wide text-brand-700">Final premium</p>
                <p className="mt-2 font-display text-2xl font-bold text-brand-800">{formatCurrency(premium.final_premium, premium.currency || item.currency || "KES")}</p>
                <p className="mt-1 text-[11px] text-brand-700">{titleize(premium.strategy_display || premium.strategy || "insurer assessed")}</p>
              </div>
            ) : (
              <div className="mt-4 rounded-2xl bg-ink-50 p-4">
                <p className="text-sm font-semibold text-ink-800">Awaiting insurer outcome</p>
                <p className="mt-1 text-xs leading-relaxed text-ink-500">The insurer will issue an outcome through the review workflow. Nothing is calculated here.</p>
              </div>
            )}
            <div className="mt-4 flex items-center gap-2 text-[11px] text-ink-400"><ShieldCheck className="h-3.5 w-3.5" /> {item.pricing_status ? titleize(item.pricing_status) : "Insurer managed"}</div>
          </section>

          {isCustomer && (
            <section className="surface p-6">
              <h2 className="font-display text-lg font-bold text-ink-950">Your actions</h2>
              <div className="mt-4 space-y-2">
                <Button className="w-full" variant="secondary" icon={GitCompareArrows} onClick={() => { toggleQuoteCompareId(item.id); toast.push("Comparison selection updated.", "success"); }}>Add to comparison</Button>
                <Link to="/app/quotations/compare" className="block"><Button className="w-full" variant="secondary">Open comparison</Button></Link>
                {REVIEWABLE.includes(item.status) && <Button className="w-full" variant="danger-soft" loading={action.isPending} onClick={() => action.mutate({ url: `/dynamic-quotation/quotations/${id}/withdraw/`, message: "Quotation withdrawn." })}>Withdraw request</Button>}
                {item.status === "quoted" && <Button className="w-full" loading={action.isPending} onClick={() => action.mutate({ url: `/dynamic-quotation/quotations/${id}/convert-to-application/`, payload: { notes: "" }, message: "Application created from quotation." })}>Convert to application</Button>}
                {item.application_reference && <div className="rounded-xl bg-emerald-50 p-3 text-xs font-semibold text-emerald-800">Application {item.application_reference} created.</div>}
              </div>
            </section>
          )}

          {!isCustomer && (REVIEWABLE.includes(item.status)) && (
            <section className="surface p-6">
              <h2 className="font-display text-lg font-bold text-ink-950">Insurer actions</h2>
              <p className="mt-2 text-xs leading-relaxed text-ink-500">Use the review workspace to issue or decline this quotation.</p>
              <Link to="/provider/quotations" className="mt-4 block"><Button className="w-full">Open review workspace</Button></Link>
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}
