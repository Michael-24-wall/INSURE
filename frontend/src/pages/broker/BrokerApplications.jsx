import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileSearch, Plus } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useToast } from "../../context/ToastContext";
import { formatDate } from "../../lib/format";
import {
  Alert,
  Button,
  EmptyState,
  Modal,
  PageHeader,
  PageLoader,
  StatusBadge,
  Textarea,
} from "../../components/ui";

const emptyForm = { insurer: "", notes: "", document_ids: [] };

export default function BrokerApplications() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [error, setError] = useState("");

  const applications = useQuery({
    queryKey: ["broker", "applications"],
    queryFn: async () => listData(await api.get("/broker-network/applications/?page_size=100")),
  });
  const insurers = useQuery({
    queryKey: ["broker", "insurers"],
    queryFn: async () => listData(await api.get("/broker-network/insurers/?page_size=100")),
  });
  const documents = useQuery({
    queryKey: ["broker", "documents"],
    queryFn: async () => listData(await api.get("/broker-network/documents/?page_size=100")),
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["broker", "applications"] });
    queryClient.invalidateQueries({ queryKey: ["broker", "dashboard"] });
  };

  const createMutation = useMutation({
    mutationFn: async () => (await api.post("/broker-network/applications/", form)).data,
    onSuccess: () => {
      setFormOpen(false);
      setForm(emptyForm);
      setError("");
      invalidate();
      toast.push("Draft application created.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const actionMutation = useMutation({
    mutationFn: async ({ id, action }) =>
      (await api.post(`/broker-network/applications/${id}/${action}/`, {})).data,
    onSuccess: (_, variables) => {
      invalidate();
      toast.push(variables.action === "submit" ? "Application submitted." : "Application withdrawn.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const rows = applications.data || [];
  const openInsurers = useMemo(
    () => insurers.data?.filter((insurer) => !insurer.has_active_appointment) || [],
    [insurers.data]
  );

  if (applications.isLoading || insurers.isLoading || documents.isLoading) return <PageLoader />;
  if (applications.isError || insurers.isError || documents.isError) {
    return (
      <div className="surface p-5">
        <Alert title="We couldn't load broker applications.">{getErrorMessage(applications.error || insurers.error || documents.error)}</Alert>
      </div>
    );
  }

  function toggleDocument(id) {
    setForm((current) => ({
      ...current,
      document_ids: current.document_ids.includes(id)
        ? current.document_ids.filter((item) => item !== id)
        : [...current.document_ids, id],
    }));
  }

  return (
    <div>
      <PageHeader
        eyebrow="Broker workspace"
        title="Insurer applications"
        description="Apply to multiple insurers. Each insurer reviews and decides independently."
        actions={<Button variant="brand" onClick={() => setFormOpen(true)}><Plus className="h-4 w-4" /> New application</Button>}
      />
      {error && <div className="mb-4"><Alert>{error}</Alert></div>}

      <div className="surface overflow-hidden">
        {rows.length ? (
          <div className="divide-y divide-ink-100">
            {rows.map((application) => (
              <div key={application.id} className="p-5">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-[0.1em] text-ink-400">{application.application_number}</p>
                    <h2 className="mt-1 font-display text-base font-bold text-ink-950">{application.insurer_name}</h2>
                    <p className="mt-1 text-xs text-ink-500">Created {formatDate(application.created_at)}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={application.status} />
                    {["draft", "more_info"].includes(application.status) && (
                      <Button size="sm" variant="brand" onClick={() => actionMutation.mutate({ id: application.id, action: "submit" })}>Submit</Button>
                    )}
                    {!["approved", "rejected", "withdrawn"].includes(application.status) && (
                      <Button size="sm" variant="danger-soft" onClick={() => actionMutation.mutate({ id: application.id, action: "withdraw" })}>Withdraw</Button>
                    )}
                  </div>
                </div>
                {application.decision_notes && (
                  <p className="mt-3 rounded-xl bg-ink-50 p-3 text-xs text-ink-600">{application.decision_notes}</p>
                )}
                {application.appointment_number && (
                  <p className="mt-3 text-xs font-semibold text-brand-700">
                    Appointment {application.appointment_number} · {application.appointment_status}
                  </p>
                )}
                <div className="mt-4 flex flex-wrap gap-4 text-[11px] text-ink-500">
                  {(application.history || []).map((item) => (
                    <span key={item.id}>{formatDate(item.created_at)} · {item.from_status || "created"} → {item.to_status}</span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState icon={FileSearch} title="No applications yet" description="Apply to an insurer to begin appointment review." />
        )}
      </div>

      <Modal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        title="Apply to an insurer"
        description="Your broker verification must be complete before submission."
        footer={
          <>
            <Button variant="secondary" onClick={() => setFormOpen(false)}>Cancel</Button>
            <Button onClick={() => createMutation.mutate()} loading={createMutation.isPending} disabled={!form.insurer}>Create draft</Button>
          </>
        }
      >
        <div className="space-y-4">
          <label className="block">
            <span className="mb-1.5 block text-xs font-semibold text-ink-700">Insurer</span>
            <select
              value={form.insurer}
              onChange={(event) => setForm((current) => ({ ...current, insurer: event.target.value }))}
              className="w-full rounded-xl border border-ink-200 bg-white px-3 py-2.5 text-sm text-ink-900"
            >
              <option value="">Select an insurer</option>
              {openInsurers.map((insurer) => <option key={insurer.id} value={insurer.id}>{insurer.display_name}</option>)}
            </select>
          </label>
          <Textarea label="Message to the insurer" value={form.notes} onChange={(event) => setForm((current) => ({ ...current, notes: event.target.value }))} />
          <div>
            <p className="mb-2 text-xs font-semibold text-ink-700">Attach verified or pending documents</p>
            <div className="space-y-2">
              {(documents.data || []).map((document) => (
                <label key={document.id} className="flex items-center gap-2 text-xs text-ink-600">
                  <input type="checkbox" checked={form.document_ids.includes(document.id)} onChange={() => toggleDocument(document.id)} />
                  {document.title} <span className="text-ink-400">· {document.status}</span>
                </label>
              ))}
              {!documents.data?.length && <p className="text-xs text-ink-500">Upload documents first.</p>}
            </div>
          </div>
        </div>
      </Modal>
    </div>
  );
}
