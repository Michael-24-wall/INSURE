import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCircle2, Save } from "lucide-react";
import api, { getErrorMessage, listData } from "../api/client";
import { useToast } from "../context/ToastContext";
import { formatDateTime } from "../lib/format";
import { Alert, Button, EmptyState, PageHeader, PageLoader, SectionTitle, StatusBadge } from "../components/ui";

const PREFERENCE_FIELDS = [
  { key: "email_enabled", label: "Email notifications", description: "Receive important account and transaction updates by email." },
  { key: "sms_enabled", label: "SMS notifications", description: "Receive time-sensitive updates by SMS where configured." },
  { key: "in_app_enabled", label: "In-app notifications", description: "Show notifications in the INSURECONNECT workspace." },
  { key: "marketing_enabled", label: "Product updates", description: "Receive optional product and feature updates." },
];

const DEFAULTS = {
  email_enabled: true,
  sms_enabled: false,
  in_app_enabled: true,
  marketing_enabled: false,
};

export default function NotificationSettings() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [overrides, setOverrides] = useState({});
  const [error, setError] = useState("");

  const preferences = useQuery({
    queryKey: ["notification-preferences"],
    queryFn: async () => (await api.get("/notifications/preferences/")).data,
  });
  const deliveries = useQuery({
    queryKey: ["notification-deliveries"],
    queryFn: async () => (await api.get("/notifications/deliveries/?page_size=50")).data,
  });

  const form = useMemo(() => {
    const next = { ...DEFAULTS };
    for (const field of PREFERENCE_FIELDS) {
      if (typeof preferences.data?.[field.key] === "boolean") next[field.key] = preferences.data[field.key];
    }
    return { ...next, ...overrides };
  }, [preferences.data, overrides]);

  const saveMutation = useMutation({
    mutationFn: async () => (await api.patch("/notifications/preferences/", form)).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notification-preferences"] });
      toast.push("Notification preferences saved.", "success");
      setError("");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const deliveryRows = listData(deliveries.data);

  if (preferences.isLoading || deliveries.isLoading) return <PageLoader label="Loading notification settings…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Account settings"
        title="Notification preferences"
        description="Control how you receive notifications and review recent delivery history."
        actions={<Button icon={Save} loading={saveMutation.isPending} onClick={() => saveMutation.mutate()}>Save preferences</Button>}
      />

      {(preferences.isError || deliveries.isError || error) && (
        <div className="mb-5 space-y-3">
          {preferences.isError && <Alert title="Could not load preferences">{getErrorMessage(preferences.error)}</Alert>}
          {deliveries.isError && <Alert title="Could not load delivery history">{getErrorMessage(deliveries.error)}</Alert>}
          {error && <Alert>{error}</Alert>}
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-[1fr_1.1fr]">
        <section className="surface p-5 sm:p-6">
          <SectionTitle title="Preferences" description="Defaults are applied when values are not returned by the API." />
          <div className="mt-4 space-y-3">
            {PREFERENCE_FIELDS.map((field) => (
              <label key={field.key} className="flex items-start justify-between gap-4 rounded-2xl border border-ink-100 p-4">
                <div>
                  <p className="text-sm font-semibold text-ink-900">{field.label}</p>
                  <p className="mt-1 text-xs leading-relaxed text-ink-500">{field.description}</p>
                </div>
                <input
                  type="checkbox"
                  checked={Boolean(form[field.key])}
                  onChange={(e) => setOverrides((current) => ({ ...current, [field.key]: e.target.checked }))}
                  aria-label={field.label}
                  className="mt-1 h-4 w-4"
                />
              </label>
            ))}
          </div>
        </section>

        <section className="surface p-5 sm:p-6">
          <SectionTitle title="Delivery history" description="Recent notification deliveries for your account." />
          <div className="mt-4 space-y-3">
            {deliveryRows.length ? deliveryRows.map((item) => (
              <div key={item.id} className="rounded-2xl border border-ink-100 p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="text-sm font-bold text-ink-900">{item.title || item.subject || item.notification_type || "Notification"}</p>
                    <p className="mt-1 text-xs text-ink-500">{item.channel || item.delivery_channel || "Delivery"}{item.created_at ? ` · ${formatDateTime(item.created_at)}` : ""}</p>
                  </div>
                  <StatusBadge status={item.status || item.delivery_status || "sent"} />
                </div>
                {item.message && <p className="mt-2 text-xs leading-relaxed text-ink-500">{item.message}</p>}
                {item.error_message && <p className="mt-2 text-xs text-red-600">{item.error_message}</p>}
              </div>
            )) : <EmptyState icon={Bell} title="No delivery history" description="Notification deliveries will appear here when your account receives them." />}
          </div>
        </section>
      </div>

      <div className="mt-6 flex items-center gap-2 text-xs text-ink-400">
        <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Changes apply to future notifications.
      </div>
    </div>
  );
}
