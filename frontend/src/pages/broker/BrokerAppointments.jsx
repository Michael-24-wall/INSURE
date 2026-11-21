import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileCheck2, RefreshCw } from "lucide-react";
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
  StatusBadge,
} from "../../components/ui";

export default function BrokerAppointments() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [renewing, setRenewing] = useState(null);
  const [expiry, setExpiry] = useState("");
  const [error, setError] = useState("");

  const appointments = useQuery({
    queryKey: ["broker", "appointments"],
    queryFn: async () => listData(await api.get("/broker-network/appointments/?page_size=100")),
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["broker", "appointments"] });
    queryClient.invalidateQueries({ queryKey: ["broker", "dashboard"] });
  };

  const actionMutation = useMutation({
    mutationFn: async ({ id, action, payload = {} }) =>
      (await api.post(`/broker-network/appointments/${id}/${action}/`, payload)).data,
    onSuccess: (_, variables) => {
      invalidate();
      if (variables.action === "renew") setRenewing(null);
      toast.push(variables.action === "withdraw" ? "Appointment withdrawn." : "Appointment renewed.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  if (appointments.isLoading) return <PageLoader label="Loading appointments…" />;
  if (appointments.isError) {
    return (
      <div className="surface p-5">
        <Alert title="We couldn't load your appointments.">{getErrorMessage(appointments.error)}</Alert>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        eyebrow="Broker workspace"
        title="Insurer appointments"
        description="Each insurer appointment is independent. Suspension or expiry affects only that insurer."
      />
      {error && <div className="mb-4"><Alert>{error}</Alert></div>}

      <div className="surface overflow-hidden">
        {(appointments.data || []).length ? (
          <div className="divide-y divide-ink-100">
            {appointments.data.map((appointment) => (
              <div key={appointment.id} className="p-5">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-[0.1em] text-ink-400">{appointment.appointment_number}</p>
                    <h2 className="mt-1 font-display text-base font-bold text-ink-950">{appointment.insurer_name}</h2>
                    <p className="mt-1 text-xs text-ink-500">
                      Effective {formatDate(appointment.effective_from)} · {appointment.expires_at ? `Expires ${formatDate(appointment.expires_at)}` : "No expiry date"}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={appointment.status} />
                    {appointment.can_create_referrals && <StatusBadge status="verified" label="Referral eligible" />}
                  </div>
                </div>
                {appointment.suspension_reason && (
                  <p className="mt-3 rounded-xl bg-amber-50 p-3 text-xs text-amber-800">{appointment.suspension_reason}</p>
                )}
                <div className="mt-4 flex flex-wrap items-center gap-2">
                  {appointment.status === "expired" && (
                    <Button size="sm" variant="secondary" onClick={() => { setRenewing(appointment); setExpiry(""); }}>
                      <RefreshCw className="h-4 w-4" /> Renew
                    </Button>
                  )}
                  {!["withdrawn", "renewed"].includes(appointment.status) && (
                    <Button
                      size="sm"
                      variant="danger-soft"
                      onClick={() => actionMutation.mutate({ id: appointment.id, action: "withdraw" })}
                    >
                      Withdraw
                    </Button>
                  )}
                  {!appointment.can_create_referrals && (
                    <span className="text-[11px] text-ink-500">Not valid for new referrals.</span>
                  )}
                </div>
                <div className="mt-4 flex flex-wrap gap-4 text-[11px] text-ink-500">
                  {(appointment.history || []).map((item) => (
                    <span key={item.id}>{formatDate(item.created_at)} · {item.from_status || "created"} → {item.to_status}</span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState icon={FileCheck2} title="No appointments yet" description="Approved insurer applications create appointments here." />
        )}
      </div>

      <Modal
        open={Boolean(renewing)}
        onClose={() => setRenewing(null)}
        title={`Renew appointment — ${renewing?.insurer_name}`}
        footer={
          <>
            <Button variant="secondary" onClick={() => setRenewing(null)}>Cancel</Button>
            <Button
              onClick={() => actionMutation.mutate({ id: renewing.id, action: "renew", payload: { expires_at: expiry } })}
              loading={actionMutation.isPending}
              disabled={!expiry}
            >
              Renew appointment
            </Button>
          </>
        }
      >
        <Input label="New expiry date" type="date" value={expiry} onChange={(event) => setExpiry(event.target.value)} />
      </Modal>
    </div>
  );
}
