import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileUp, ShieldCheck } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useToast } from "../../context/ToastContext";
import { formatDate } from "../../lib/format";
import {
  Alert,
  Button,
  EmptyState,
  Input,
  Modal,
  PageHeader,
  PageLoader,
  Select,
  StatusBadge,
} from "../../components/ui";

const documentTypes = [
  { value: "license", label: "Broker licence" },
  { value: "certificate", label: "Professional certificate" },
  { value: "identification", label: "Identification document" },
  { value: "tax", label: "Tax document" },
  { value: "other", label: "Other supporting document" },
];

const emptyForm = { document_type: "license", title: "", file: null };

export default function BrokerDocuments() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [error, setError] = useState("");

  const documents = useQuery({
    queryKey: ["broker", "documents"],
    queryFn: async () => listData(await api.get("/broker-network/documents/?page_size=100")),
  });

  const uploadMutation = useMutation({
    mutationFn: async () => {
      const payload = new FormData();
      payload.append("document_type", form.document_type);
      payload.append("title", form.title);
      payload.append("file", form.file);
      return (await api.post("/broker-network/documents/", payload)).data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["broker", "documents"] });
      queryClient.invalidateQueries({ queryKey: ["broker", "dashboard"] });
      setOpen(false);
      setForm(emptyForm);
      setError("");
      toast.push("Document uploaded for review.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  async function download(document) {
    try {
      const response = await api.get(`/broker-network/documents/${document.id}/download/`, { responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const link = window.document.createElement("a");
      link.href = url;
      link.download = document.original_name || document.title;
      link.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setError(getErrorMessage(err));
    }
  }

  if (documents.isLoading) return <PageLoader label="Loading documents…" />;
  if (documents.isError) {
    return (
      <div className="surface p-5">
        <Alert title="We couldn't load your documents.">{getErrorMessage(documents.error)}</Alert>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        eyebrow="Broker workspace"
        title="Broker documents"
        description="Upload regulated broker documents. Platform administrators review and verify each file."
        actions={<Button variant="brand" onClick={() => setOpen(true)}><FileUp className="h-4 w-4" /> Upload document</Button>}
      />

      <div className="mb-5 flex items-start gap-2.5 rounded-xl border border-sky-200 bg-sky-50 p-3.5 text-sm text-sky-800">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" />
        <p>Downloads are private, time-limited responses scoped to your broker identity. Other brokers cannot access these files.</p>
      </div>

      {error && <div className="mb-4"><Alert>{error}</Alert></div>}

      <div className="surface overflow-hidden">
        {(documents.data || []).length ? (
          <div className="divide-y divide-ink-100">
            {documents.data.map((document) => (
              <div key={document.id} className="flex flex-wrap items-center justify-between gap-3 p-5">
                <div>
                  <p className="text-sm font-semibold text-ink-900">{document.title}</p>
                  <p className="mt-0.5 text-[11px] text-ink-500">{document.original_name} · {formatDate(document.created_at)}</p>
                  {document.review_notes && <p className="mt-1 text-[11px] text-ink-500">{document.review_notes}</p>}
                </div>
                <div className="flex items-center gap-3">
                  <StatusBadge status={document.status} />
                  <Button size="sm" variant="secondary" onClick={() => download(document)}><Download className="h-4 w-4" /> Download</Button>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState icon={FileUp} title="No documents yet" description="Upload your broker licence and supporting documents." />
        )}
      </div>

      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title="Upload broker document"
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button onClick={() => uploadMutation.mutate()} loading={uploadMutation.isPending} disabled={!form.file || !form.title}>Upload</Button>
          </>
        }
      >
        <div className="space-y-4">
          <Select
            label="Document type"
            options={documentTypes}
            value={form.document_type}
            onChange={(event) => setForm((current) => ({ ...current, document_type: event.target.value }))}
          />
          <Input label="Title" value={form.title} onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))} placeholder="Professional indemnity certificate" />
          <label className="block">
            <span className="mb-1.5 block text-xs font-semibold text-ink-700">File (PDF, Word or image)</span>
            <input
              type="file"
              accept=".pdf,.doc,.docx,.jpg,.jpeg,.png,.webp,.gif,.heic"
              onChange={(event) => setForm((current) => ({ ...current, file: event.target.files?.[0] || null }))}
              className="w-full rounded-xl border border-ink-200 bg-white px-3 py-2.5 text-sm text-ink-900"
            />
          </label>
        </div>
      </Modal>
    </div>
  );
}
