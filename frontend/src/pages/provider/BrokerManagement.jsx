import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileSearch, ShieldCheck, Users } from "lucide-react";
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
  Stat,
  StatusBadge,
  Tabs,
  Textarea,
} from "../../components/ui";

const emptyAction = { type: "", item: null, notes: "", reason: "", expires_at: "" };

export default function ProviderBrokerManagement() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState("applications");
  const [action, setAction] = useState(emptyAction);
  const [documentApp, setDocumentApp] = useState(null);
  const [error, setError] = useState("");

  const applications = useQuery({
    queryKey: ["provider", "broker-applications"],
    queryFn: async () => listData(await api.get("/broker-network/applications/?page_size=100")),
  });
  const appointments = useQuery({
    queryKey: ["provider", "broker-appointments"],
    queryFn: async () => listData(await api.get("/broker-network/appointments/?page_size=100")),
  });
  const dashboard = useQuery({
    queryKey: ["provider", "broker-dashboard"],
    queryFn: async () => (await api.get("/broker-network/dashboard/")).data,
  });
  const appDocuments = useQuery({
    queryKey: ["provider", "broker-app-documents", documentApp?.id],
    queryFn: async () => listData(await api.get(`/broker-network/applications/${documentApp.id}/documents/`)),
    enabled: Boolean(documentApp),
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["provider", "broker-applications"] });
    queryClient.invalidateQueries({ queryKey: ["provider", "broker-appointments"] });
    queryClient.invalidateQueries({ queryKey: ["provider", "broker-dashboard"] });
  };

  const actionMutation = useMutation({
    mutationFn: async () => {
      const base = action.type === "suspend" || action.type === "expire" ? "appointments" : "applications";
      const payload = action.type === "suspend"
        ? { reason: action.reason }
        : action.type === "approve"
          ? { notes: action.notes, expires_at: action.expires_at }
          : { notes: action.notes };
      return (await api.post(`/broker-network/${base}/${action.item.id}/${action.type}/`, payload)).data;
    },
    onSuccess: () => {
      invalidate();
      setAction(emptyAction);
      setError("");
      toast.push("Broker workflow updated.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const brokers = useMemo(() => {
    const rows = new Map();
    (appointments.data || []).forEach((item) => {
      rows.set(item.broker, { id: item.broker, name: item.broker_name, number: item.broker_number, appointments: (rows.get(item.broker)?.appointments || 0) + 1 });
    });
    (applications.data || []).forEach((item) => {
      if (!rows.has(item.broker)) {
        rows.set(item.broker, { id: item.broker, name: item.broker_name, number: item.broker_number, appointments: 0 });
      }
    });
    return Array.from(rows.values());
  }, [appointments.data, applications.data]);

  if (applications.isLoading || appointments.isLoading || dashboard.isLoading) return <PageLoader />;
  if (applications.isError || appointments.isError || dashboard.isError) {
    return (
      <div className="surface p-5">
        <Alert title="We couldn't load the broker network.">{getErrorMessage(applications.error || appointments.error || dashboard.error)}</Alert>
      </div>
    );
  }

  function openAction(type, item) {
    setAction({ ...emptyAction, type, item });
    setError("");
  }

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

  const counts = dashboard.data?.counts || {};

  return (
    <div>
      <PageHeader
        eyebrow="Insurer workspace"
        title="Broker network"
        description="Review broker applications, verify documents and manage independent insurer appointments."
      />

      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat icon={FileSearch} label="Pending applications" value={counts.pending_applications || 0} tone="amber" />
        <Stat icon={ShieldCheck} label="Approved applications" value={counts.approved_applications || 0} tone="brand" />
        <Stat icon={ShieldCheck} label="Active appointments" value={counts.active_appointments || 0} tone="blue" />
        <Stat icon={Users} label="Brokers" value={counts.brokers || 0} tone="brand" />
      </div>

      {error && <div className="mb-4"><Alert>{error}</Alert></div>}

      <Tabs
        active={tab}
        onChange={setTab}
        tabs={[
          { value: "applications", label: "Broker applications" },
          { value: "appointments", label: "Appointments" },
          { value: "brokers", label: "Brokers" },
        ]}
      />

      <div className="surface mt-6 overflow-hidden">
        {tab === "applications" && (
          <div className="divide-y divide-ink-100">
            {(applications.data || []).map((application) => (
              <div key={application.id} className="p-5">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-[0.1em] text-ink-400">{application.application_number}</p>
                    <h2 className="mt-1 font-display text-base font-bold text-ink-950">{application.broker_name}</h2>
                    <p className="mt-1 text-xs text-ink-500">{application.broker_number} · {formatDate(application.submitted_at || application.created_at)}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={application.status} />
                    <Button size="sm" variant="secondary" onClick={() => setDocumentApp(application)}>Documents</Button>
                    {["submitted", "more_info"].includes(application.status) && (
                      <>
                        <Button size="sm" variant="secondary" onClick={() => openAction("request-info", application)}>Request info</Button>
                        <Button size="sm" variant="danger-soft" onClick={() => openAction("reject", application)}>Reject</Button>
                        <Button size="sm" variant="brand" onClick={() => openAction("approve", application)}>Approve</Button>
                      </>
                    )}
                  </div>
                </div>
                {application.notes && <p className="mt-3 text-xs text-ink-600">{application.notes}</p>}
                {application.decision_notes && <p className="mt-2 text-xs text-ink-500">Decision: {application.decision_notes}</p>}
              </div>
            ))}
            {!applications.data?.length && <EmptyState icon={FileSearch} title="No broker applications" description="Broker applications for your insurer will appear here." />}
          </div>
        )}

        {tab === "appointments" && (
          <div className="divide-y divide-ink-100">
            {(appointments.data || []).map((appointment) => (
              <div key={appointment.id} className="flex flex-wrap items-center justify-between gap-3 p-5">
                <div>
                  <p className="text-xs font-bold uppercase tracking-[0.1em] text-ink-400">{appointment.appointment_number}</p>
                  <p className="mt-1 text-sm font-semibold text-ink-900">{appointment.broker_name}</p>
                  <p className="mt-1 text-[11px] text-ink-500">{appointment.expires_at ? `Expires ${formatDate(appointment.expires_at)}` : "No expiry date"}</p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={appointment.status} />
                  {appointment.status === "active" && <Button size="sm" variant="secondary" onClick={() => openAction("suspend", appointment)}>Suspend</Button>}
                  {["active", "suspended"].includes(appointment.status) && <Button size="sm" variant="danger-soft" onClick={() => openAction("expire", appointment)}>Expire</Button>}
                </div>
              </div>
            ))}
            {!appointments.data?.length && <EmptyState icon={ShieldCheck} title="No appointments" description="Approved applications create insurer-specific appointments." />}
          </div>
        )}

        {tab === "brokers" && (
          <div className="divide-y divide-ink-100">
            {brokers.map((broker) => (
              <div key={broker.id} className="flex items-center justify-between gap-3 p-5">
                <div>
                  <p className="text-sm font-semibold text-ink-900">{broker.name}</p>
                  <p className="mt-0.5 text-[11px] text-ink-500">{broker.number}</p>
                </div>
                <p className="text-xs text-ink-500">{broker.appointments} appointment{broker.appointments === 1 ? "" : "s"}</p>
              </div>
            ))}
            {!brokers.length && <EmptyState icon={Users} title="No brokers yet" description="Brokers appear after they apply to your insurer." />}
          </div>
        )}
      </div>

      <Modal
        open={Boolean(action.item)}
        onClose={() => setAction(emptyAction)}
        title={`${action.type.replace("-", " ")} — ${action.item?.broker_name || action.item?.broker_name || ""}`}
        footer={
          <>
            <Button variant="secondary" onClick={() => setAction(emptyAction)}>Cancel</Button>
            <Button
              variant={action.type === "reject" || action.type === "suspend" ? "danger" : "brand"}
              onClick={() => actionMutation.mutate()}
              loading={actionMutation.isPending}
              disabled={
                (["request-info", "reject"].includes(action.type) && !action.notes.trim()) ||
                (action.type === "suspend" && !action.reason.trim()) ||
                (action.type === "approve" && !action.expires_at)
              }
            >
              Confirm
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          {action.type === "suspend" ? (
            <Textarea label="Suspension reason" value={action.reason} onChange={(event) => setAction((current) => ({ ...current, reason: event.target.value }))} />
          ) : action.type === "approve" ? (
            <>
              <Input label="Appointment expiry date" type="date" value={action.expires_at} onChange={(event) => setAction((current) => ({ ...current, expires_at: event.target.value }))} />
              <Textarea label="Decision notes" value={action.notes} onChange={(event) => setAction((current) => ({ ...current, notes: event.target.value }))} />
            </>
          ) : action.type === "expire" ? (
            <Textarea label="Expiry notes" value={action.notes} onChange={(event) => setAction((current) => ({ ...current, notes: event.target.value }))} />
          ) : (
            <Textarea label="Notes" value={action.notes} onChange={(event) => setAction((current) => ({ ...current, notes: event.target.value }))} />
          )}
        </div>
      </Modal>

      <Modal
        open={Boolean(documentApp)}
        onClose={() => setDocumentApp(null)}
        title={`Documents — ${documentApp?.broker_name}`}
        description="Scoped application documents for insurer review."
      >
        <div className="space-y-3">
          {(appDocuments.data || []).map((document) => (
            <div key={document.id} className="flex items-center justify-between gap-3 rounded-xl border border-ink-100 p-3">
              <div>
                <p className="text-xs font-semibold text-ink-900">{document.title}</p>
                <p className="text-[11px] text-ink-500">{document.document_type} · {document.status}</p>
              </div>
              <Button size="sm" variant="secondary" onClick={() => download(document)}><Download className="h-4 w-4" /> Download</Button>
            </div>
          ))}
          {!appDocuments.data?.length && <p className="text-sm text-ink-500">No documents attached to this application.</p>}
        </div>
      </Modal>
    </div>
  );
}
