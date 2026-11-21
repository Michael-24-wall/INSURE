import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ClipboardCheck, ShieldX, XCircle } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useToast } from "../../context/ToastContext";
import { formatDate, titleize } from "../../lib/format";
import { Alert, Badge, Button, Modal, PageHeader, PageLoader, StatusBadge, Tabs, Textarea } from "../../components/ui";

const CONFIGS = {
  questionnaire: { path: "questionnaire-schemas", label: "Questionnaires" },
  pricing: { path: "pricing-configurations", label: "Pricing" },
  eligibility: { path: "eligibility-rule-sets", label: "Eligibility" },
};

export default function DynamicQuotationModeration() {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [kind, setKind] = useState("questionnaire");
  const [modal, setModal] = useState(null);
  const [selected, setSelected] = useState(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");

  const configs = useQuery({
    queryKey: ["dynamic-moderation", kind],
    queryFn: async () => (await api.get(`/dynamic-quotation/${CONFIGS[kind].path}/?page_size=100`)).data,
  });

  const moderate = useMutation({
    mutationFn: async ({ id, name, payload }) => (await api.post(`/dynamic-quotation/${CONFIGS[kind].path}/${id}/${name}/`, payload)).data,
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["dynamic-moderation"] });
      queryClient.invalidateQueries({ queryKey: ["dynamic-configurations"] });
      toast.push(`Configuration ${titleize(variables.name).toLowerCase()}.`, "success");
      setModal(null);
      setSelected(null);
      setReason("");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  function open(action, config) {
    setError("");
    setReason("");
    setSelected(config);
    setModal(action);
  }

  function submit() {
    setError("");
    if (["reject", "request-information"].includes(modal) && !reason.trim()) {
      setError("Provide a reason for this decision.");
      return;
    }
    moderate.mutate({ id: selected.id, name: modal, payload: { reason } });
  }

  if (configs.isLoading) return <PageLoader label="Loading configuration queue…" />;

  const rows = listData(configs.data);

  return (
    <div>
      <PageHeader
        eyebrow="Platform governance"
        title="Dynamic quotation configuration control"
        description="Review insurer-submitted questionnaires, pricing and eligibility definitions. Approval activates a version for quotation use; insurers cannot approve their own work."
        actions={<Badge tone="blue"><ClipboardCheck className="mr-1 h-3 w-3" /> Platform moderation</Badge>}
      />

      {error && <div className="mb-5"><Alert>{error}</Alert></div>}

      <Tabs className="mb-5" active={kind} onChange={setKind} tabs={Object.entries(CONFIGS).map(([value, config]) => ({ value, label: config.label }))} />

      {rows.length ? (
        <div className="grid gap-4 xl:grid-cols-2">
          {rows.map((config) => (
            <div key={config.id} className="surface p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="font-display text-sm font-bold text-ink-950">{config.product_detail?.name || config.product_name || "Product configuration"}</p>
                  <p className="mt-0.5 text-[11px] text-ink-400">{config.insurer_name || "Insurer"} · v{config.version} · updated {formatDate(config.updated_at)}</p>
                </div>
                <StatusBadge status={config.status} />
              </div>
              <p className="mt-3 line-clamp-2 text-xs text-ink-500">{config.category_profile_detail?.display_name || titleize(config.category_profile || "Category")} · {CONFIGS[kind].label}</p>
              {config.rejection_reason && <p className="mt-3 rounded-lg bg-red-50 p-2 text-[10px] text-red-700">{config.rejection_reason}</p>}
              <div className="mt-4 flex flex-wrap justify-end gap-2 border-t border-ink-100 pt-4">
                {config.status === "submitted" && <Button size="sm" variant="secondary" onClick={() => open("start-review", config)}>Start review</Button>}
                {config.status === "under_review" && (
                  <>
                    <Button size="sm" icon={CheckCircle2} onClick={() => open("approve", config)}>Approve</Button>
                    <Button size="sm" variant="secondary" onClick={() => open("request-information", config)}>Request information</Button>
                    <Button size="sm" variant="danger-soft" icon={XCircle} onClick={() => open("reject", config)}>Reject</Button>
                  </>
                )}
                {config.status === "submitted" && <Button size="sm" variant="danger-soft" icon={XCircle} onClick={() => open("reject", config)}>Reject</Button>}
                {config.status === "approved" && <Button size="sm" variant="danger-soft" icon={ShieldX} onClick={() => open("deactivate", config)}>Deactivate</Button>}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="surface p-12 text-center"><ClipboardCheck className="mx-auto h-9 w-9 text-ink-300" /><p className="mt-3 text-sm font-bold text-ink-800">Nothing in this queue</p><p className="mt-1 text-xs text-ink-400">Submitted configurations will appear here for platform review.</p></div>
      )}

      <Modal
        open={Boolean(modal)}
        onClose={() => setModal(null)}
        title={titleize(modal || "")}
        description={selected ? `${selected.insurer_name || "Insurer"} · v${selected.version}` : ""}
        footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button variant={["reject"].includes(modal) ? "danger" : "primary"} loading={moderate.isPending} onClick={submit}>{titleize(modal || "")}</Button></>}
      >
        <div className="space-y-4">
          {modal === "approve" && <Alert tone="info">Approval activates this configuration version for dynamic quotations. Existing approved versions are replaced for new requests.</Alert>}
          {["reject", "request-information"].includes(modal) && <Textarea label="Reason" required value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Explain the moderation decision." />}
          {["start-review", "deactivate"].includes(modal) && <p className="text-sm text-ink-600">Confirm this action for the selected configuration version.</p>}
        </div>
      </Modal>
    </div>
  );
}
