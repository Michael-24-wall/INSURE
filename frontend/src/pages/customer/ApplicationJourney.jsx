import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, CheckCircle2, FileText, MessageSquare, ShieldCheck } from "lucide-react";
import api, { getErrorMessage } from "../../api/client";
import { useToast } from "../../context/ToastContext";
import { formatDateTime, titleize } from "../../lib/format";
import { Alert, Button, Input, PageLoader, StatusBadge } from "../../components/ui";

export default function ApplicationJourney() {
  const { id } = useParams();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [references, setReferences] = useState({});
  const [error, setError] = useState("");

  const journey = useQuery({
    queryKey: ["insurer-crm", "customer-journey", id],
    queryFn: async () => (await api.get(`/insurer-crm/customer/applications/${id}/journey/`)).data,
  });

  const submitDocument = useMutation({
    mutationFn: ({ documentId, reference }) => api.post(`/insurer-crm/customer/documents/${documentId}/submit/`, { reference }),
    onSuccess: () => {
      setError("");
      queryClient.invalidateQueries({ queryKey: ["insurer-crm", "customer-journey", id] });
      queryClient.invalidateQueries({ queryKey: ["insurer-crm", "customer-documents"] });
      toast.push("Document submitted to the insurer.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  if (journey.isLoading) return <PageLoader />;
  if (journey.isError) return <Alert title="Application progress is unavailable">Please retry in a moment.</Alert>;

  const app = journey.data;
  const timeline = [
    {
      label: "Application created",
      done: true,
      at: app.created_at,
    },
    {
      label: "Submitted to insurer",
      done: Boolean(app.submitted_at),
      at: app.submitted_at,
    },
    {
      label: "Insurer review",
      done: ["under_review", "more_info", "approved", "policy_issued"].includes(app.status),
      at: app.status_history?.find((item) => item.to_status === "under_review")?.occurred_at,
    },
    {
      label: "Decision returned",
      done: ["approved", "rejected", "policy_issued"].includes(app.status),
      at: app.status_history?.find((item) => ["approved", "rejected"].includes(item.to_status))?.occurred_at,
    },
    {
      label: "Policy issued",
      done: app.status === "policy_issued",
      at: app.policy_issued_at,
    },
  ];

  return (
    <div>
      <Link to="/app/applications" className="mb-4 inline-flex items-center gap-1.5 text-xs font-semibold text-ink-500 hover:text-ink-900">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to applications
      </Link>

      {error && <div className="mb-5"><Alert>{error}</Alert></div>}

      <div className="rounded-3xl border border-brand-100 bg-gradient-to-br from-brand-50 via-white to-white p-6 sm:p-8">
        <div className="flex flex-wrap items-center gap-2">
          <p className="eyebrow">{app.application_number}</p>
          <StatusBadge status={app.status} />
        </div>
        <h1 className="mt-2 font-display text-2xl font-bold tracking-tight text-ink-950">{app.product_name}</h1>
        <p className="mt-2 text-sm text-ink-500">{app.insurer_name} · Submitted {formatDateTime(app.submitted_at)}</p>
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1.1fr_0.9fr]">
        <div className="space-y-6">
          <div className="surface p-6">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-5 w-5 text-brand-600" />
              <h2 className="font-display text-base font-bold text-ink-950">Application status timeline</h2>
            </div>
            <div className="mt-5 space-y-0">
              {timeline.map((item, index) => (
                <div key={item.label} className="flex gap-3">
                  <div className="flex flex-col items-center">
                    <span className={`grid h-7 w-7 place-items-center rounded-full text-[10px] font-bold ${item.done ? "bg-emerald-500 text-white" : "bg-ink-100 text-ink-400"}`}>
                      {item.done ? <CheckCircle2 className="h-4 w-4" /> : index + 1}
                    </span>
                    {index < timeline.length - 1 && <span className={`h-9 w-px ${item.done ? "bg-emerald-200" : "bg-ink-100"}`} />}
                  </div>
                  <div className="pt-1">
                    <p className={`text-xs font-bold ${item.done ? "text-ink-900" : "text-ink-400"}`}>{item.label}</p>
                    {item.at && <p className="mt-0.5 text-[10px] text-ink-400">{formatDateTime(item.at)}</p>}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="surface p-6">
            <div className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-brand-600" />
              <h2 className="font-display text-base font-bold text-ink-950">Documents</h2>
            </div>
            <div className="mt-4 space-y-3">
              {app.document_requests?.length ? app.document_requests.map((doc) => (
                <div key={doc.id} className="rounded-xl border border-ink-100 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-bold text-ink-900">{doc.name}</p>
                    <StatusBadge status={doc.status} label={doc.status_label} />
                  </div>
                  {doc.description && <p className="mt-1 text-xs text-ink-500">{doc.description}</p>}
                  {doc.reviewer_note && <p className="mt-2 rounded-lg bg-amber-50 p-2 text-xs text-amber-900">{doc.reviewer_note}</p>}
                  {doc.status === "requested" && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      <Input
                        placeholder="Upload or reference"
                        value={references[doc.id] || ""}
                        onChange={(event) => setReferences((current) => ({ ...current, [doc.id]: event.target.value }))}
                      />
                      <Button size="sm" disabled={submitDocument.isPending} onClick={() => submitDocument.mutate({ documentId: doc.id, reference: references[doc.id] || "" })}>
                        Mark submitted
                      </Button>
                    </div>
                  )}
                </div>
              )) : <p className="text-sm text-ink-500">No documents requested for this application.</p>}
            </div>
          </div>
        </div>

        <div className="space-y-6">
          <div className="surface p-6">
            <div className="flex items-center gap-2">
              <MessageSquare className="h-5 w-5 text-brand-600" />
              <h2 className="font-display text-base font-bold text-ink-950">Messages from your insurer</h2>
            </div>
            <div className="mt-4 space-y-3">
              {app.communications?.length ? app.communications.map((event) => (
                <div key={event.id} className="rounded-xl border border-ink-100 p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs font-bold text-ink-900">{event.subject}</p>
                    <span className="text-[10px] text-ink-400">{formatDateTime(event.created_at)}</span>
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-ink-600">{event.message}</p>
                </div>
              )) : <p className="text-sm text-ink-500">No messages yet.</p>}
            </div>
          </div>

          <div className="rounded-3xl bg-ink-950 p-6 text-white">
            <ShieldCheck className="h-6 w-6 text-lime-300" />
            <p className="mt-4 font-display text-lg font-bold">{app.policy_number ? `Policy ${app.policy_number}` : "Policy not issued yet"}</p>
            <p className="mt-2 text-xs leading-relaxed text-white/60">
              {app.policy_status
                ? `Current policy status: ${titleize(app.policy_status)}.`
                : "Once approved and premium payment is verified, your insurer will issue the policy here."}
            </p>
            <Link to={`/app/applications/${id}`} className="mt-4 inline-flex text-xs font-bold text-lime-300">Open application details</Link>
          </div>
        </div>
      </div>
    </div>
  );
}
