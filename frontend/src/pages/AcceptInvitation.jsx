import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import { BadgeCheck, ShieldCheck } from "lucide-react";
import api, { getErrorMessage } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { formatDate } from "../lib/format";
import { Alert, Badge, Button, PageLoader } from "../components/ui";

export default function AcceptInvitation() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token") || "";
  const { refresh } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [error, setError] = useState("");

  const details = useQuery({
    queryKey: ["invitation", "details", token],
    queryFn: async () => (await api.get(`/organizations/invitations/details/?token=${encodeURIComponent(token)}`)).data,
    enabled: Boolean(token),
    retry: false,
  });

  const accept = useMutation({
    mutationFn: async () => (await api.post("/organizations/invitations/accept/", { token })).data,
    onSuccess: async () => {
      const user = await refresh();
      toast.push("Invitation accepted. Your organisation workspace is ready.", "success");
      navigate(user?.role === "provider_staff" || user?.role === "provider_admin" ? "/provider" : "/app", { replace: true });
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  if (!token) return <Alert title="Missing invitation token">Open the invitation link from your organisation administrator.</Alert>;
  if (details.isLoading) return <PageLoader label="Checking invitation…" />;
  if (details.isError) return <Alert title="Invitation unavailable">{getErrorMessage(details.error)}</Alert>;

  const invitation = details.data;
  return (
    <div className="mx-auto max-w-2xl">
      <div className="surface p-6 sm:p-8">
        <span className="grid h-12 w-12 place-items-center rounded-2xl bg-brand-50 text-brand-700">
          <ShieldCheck className="h-6 w-6" />
        </span>
        <p className="eyebrow mt-5">Organisation invitation</p>
        <h1 className="mt-2 font-display text-2xl font-bold text-ink-950 sm:text-3xl">Join {invitation.organization_name}</h1>
        <p className="mt-3 text-sm leading-relaxed text-ink-500">
          Accepting this invitation creates your active membership. You will only receive the permissions attached to the role below.
        </p>

        <div className="mt-6 grid gap-3 rounded-2xl border border-ink-100 bg-ink-50/60 p-4 sm:grid-cols-2">
          <div>
            <p className="text-xs text-ink-400">Invited role</p>
            <p className="mt-1 font-semibold text-ink-900">{invitation.role_label}</p>
          </div>
          <div>
            <p className="text-xs text-ink-400">Department</p>
            <p className="mt-1 font-semibold text-ink-900">{invitation.department_name || "Not assigned"}</p>
          </div>
          <div>
            <p className="text-xs text-ink-400">Invited email</p>
            <p className="mt-1 font-semibold text-ink-900">{invitation.email}</p>
          </div>
          <div>
            <p className="text-xs text-ink-400">Expires</p>
            <p className="mt-1 font-semibold text-ink-900">{formatDate(invitation.expires_at)}</p>
          </div>
        </div>

        {invitation.message && <div className="mt-4 rounded-xl border border-sky-200 bg-sky-50 p-4 text-sm text-sky-900">{invitation.message}</div>}
        {error && <div className="mt-4"><Alert>{error}</Alert></div>}

        <div className="mt-6 flex flex-wrap items-center gap-3">
          <Button icon={BadgeCheck} loading={accept.isPending} onClick={() => accept.mutate()}>Accept invitation</Button>
          <Badge tone="blue">Single-use link</Badge>
        </div>
      </div>
    </div>
  );
}
