import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldAlert } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { Alert, Badge, Button, EmptyState, PageHeader, PageLoader, StatusBadge } from "../../components/ui";
import { useToast } from "../../context/ToastContext";
import { formatDate } from "../../lib/format";

export default function AdminAttribution() {
  const queryClient = useQueryClient();
  const toast = useToast();

  const referrals = useQuery({
    queryKey: ["admin", "attribution-referrals"],
    queryFn: async () => listData((await api.get("/customer-attribution/admin/referrals/?page_size=100")).data),
  });
  const attributions = useQuery({
    queryKey: ["admin", "attributions"],
    queryFn: async () => listData((await api.get("/customer-attribution/admin/attributions/?page_size=100")).data),
  });
  const requests = useQuery({
    queryKey: ["admin", "attribution-requests"],
    queryFn: async () => listData((await api.get("/customer-attribution/admin/change-requests/?page_size=100")).data),
  });
  const attempts = useQuery({
    queryKey: ["admin", "referral-attempts"],
    queryFn: async () => listData((await api.get("/customer-attribution/admin/validation-attempts/?page_size=100")).data),
  });

  const review = useMutation({
    mutationFn: async ({ id, action }) => (await api.post(`/customer-attribution/change-requests/${id}/${action}/`, { notes: "" })).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin", "attribution-requests"] });
      queryClient.invalidateQueries({ queryKey: ["admin", "attributions"] });
      toast.push("Attribution request reviewed.", "success");
    },
    onError: (err) => toast.push(getErrorMessage(err), "error"),
  });

  if (referrals.isLoading || attributions.isLoading || requests.isLoading || attempts.isLoading) {
    return <PageLoader label="Loading attribution oversight…" />;
  }
  if (referrals.isError || attributions.isError || requests.isError || attempts.isError) {
    return (
      <div className="surface p-5">
        <Alert title="We couldn't load attribution oversight data.">
          {getErrorMessage(referrals.error || attributions.error || requests.error || attempts.error)}
        </Alert>
      </div>
    );
  }

  return (
    <div>
      <PageHeader
        eyebrow="Platform administration"
        title="Broker attribution oversight"
        description="Review customer referrals, attribution records, change requests and referral validation activity."
      />

      <section className="surface mb-6 p-5">
        <h2 className="font-display text-lg font-bold text-ink-950">Pending change requests</h2>
        <div className="mt-4 space-y-3">
          {(requests.data || []).filter((item) => item.status === "pending").map((item) => (
            <div key={item.id} className="rounded-2xl border border-ink-100 p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-bold text-ink-900">{item.reference} · {item.action.replaceAll("_", " ")}</p>
                  <p className="text-xs text-ink-500">{item.customer_email} · {item.current_broker_name}{item.new_broker_name ? ` → ${item.new_broker_name}` : ""}</p>
                  <p className="mt-1 text-xs text-ink-600">{item.reason || "No reason supplied."}</p>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" variant="brand" loading={review.isPending} onClick={() => review.mutate({ id: item.id, action: "approve" })}>Approve</Button>
                  <Button size="sm" variant="danger-soft" loading={review.isPending} onClick={() => review.mutate({ id: item.id, action: "reject" })}>Reject</Button>
                </div>
              </div>
            </div>
          ))}
          {!requests.data?.some((item) => item.status === "pending") && (
            <EmptyState icon={ShieldAlert} title="No pending requests" description="Customer-confirmed attribution changes will appear here." />
          )}
        </div>
      </section>

      <div className="grid gap-6 xl:grid-cols-2">
        <section className="surface p-5">
          <h2 className="font-display text-base font-bold text-ink-950">Referrals</h2>
          <div className="mt-4 space-y-3">
            {(referrals.data || []).map((item) => (
              <div key={item.id} className="rounded-xl border border-ink-100 p-3">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-bold text-ink-900">{item.reference}</p>
                  <StatusBadge status={item.status} />
                </div>
                <p className="mt-1 text-[11px] text-ink-500">{item.customer_email} · {item.broker_name} · {item.insurer_name}</p>
              </div>
            ))}
            {!referrals.data?.length && <EmptyState icon={ShieldAlert} title="No referrals" />}
          </div>
        </section>

        <section className="surface p-5">
          <h2 className="font-display text-base font-bold text-ink-950">Attributions</h2>
          <div className="mt-4 space-y-3">
            {(attributions.data || []).map((item) => (
              <div key={item.id} className="rounded-xl border border-ink-100 p-3">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-bold text-ink-900">{item.reference}</p>
                  <StatusBadge status={item.status} />
                </div>
                <p className="mt-1 text-[11px] text-ink-500">{item.broker_name} · {item.insurer_name} · consent {item.consent_granted ? "recorded" : "absent"}</p>
              </div>
            ))}
            {!attributions.data?.length && <EmptyState icon={ShieldAlert} title="No attributions" />}
          </div>
        </section>
      </div>

      <section className="surface mt-6 p-5">
        <h2 className="font-display text-base font-bold text-ink-950">Referral validation attempts</h2>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {(attempts.data || []).map((item) => (
            <div key={item.id} className="rounded-xl border border-ink-100 p-3">
              <div className="flex items-center justify-between gap-2">
                <p className="truncate font-mono text-[10px] text-ink-500">{item.code_fingerprint}</p>
                <Badge tone="amber">{item.reason}</Badge>
              </div>
              <p className="mt-1 text-[11px] text-ink-400">{item.endpoint} · {formatDate(item.created_at)}</p>
            </div>
          ))}
          {!attempts.data?.length && <EmptyState icon={ShieldAlert} title="No validation attempts" />}
        </div>
      </section>
    </div>
  );
}
