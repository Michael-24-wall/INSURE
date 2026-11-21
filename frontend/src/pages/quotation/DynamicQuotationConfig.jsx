import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileJson, Send, Settings2, ShieldCheck } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { formatDate, titleize } from "../../lib/format";
import { Alert, Badge, Button, Input, Modal, PageHeader, PageLoader, Select, StatusBadge, Tabs, Textarea } from "../../components/ui";

const CONFIGS = {
  questionnaire: { path: "questionnaire-schemas", label: "Questionnaire schemas", title: "Questionnaire definition" },
  pricing: { path: "pricing-configurations", label: "Pricing configurations", title: "Pricing definition" },
  eligibility: { path: "eligibility-rule-sets", label: "Eligibility rule sets", title: "Eligibility definition" },
};

const STRATEGIES = ["fixed_premium", "rate_table", "deterministic_rule", "external_api", "manual_assessment"];

function templateFor(kind, strategy = "manual_assessment") {
  if (kind === "questionnaire") {
    return JSON.stringify({
      title: "Dynamic quotation questionnaire",
      groups: [
        {
          key: "customer",
          label: "Customer details",
          questions: [
            { key: "full_name", label: "Full name", type: "short_text", required: true },
            { key: "date_of_birth", label: "Date of birth", type: "date", required: true },
            { key: "cover_type", label: "Cover type", type: "select", required: true, options: [{ value: "standard", label: "Standard" }, { value: "comprehensive", label: "Comprehensive" }] },
          ],
        },
      ],
    }, null, 2);
  }
  if (kind === "eligibility") {
    return JSON.stringify({
      description: "Pending requests are routed to the insurer.",
      default_result: "insurer_review",
      rules: [
        { id: "manual_review", field: "__customer_type__", operator: "truthy", result: "insurer_review", reason: "Insurer assessment required" },
      ],
    }, null, 2);
  }
  const definitions = {
    fixed_premium: { currency: "KES", amount: "5000", validity_days: 30 },
    rate_table: { currency: "KES", field: "cover_type", bands: [{ min: "1", max: "2", amount: "5000" }], validity_days: 30 },
    deterministic_rule: { currency: "KES", base_field: "sum_insured", factor: "0.05", min_premium: "1000", validity_days: 30 },
    external_api: { provider_reference: "insurer-pricing-service", instructions: "Call the insurer pricing service during review." },
    manual_assessment: { instructions: "Assess this request manually and submit a premium." },
  };
  return JSON.stringify(definitions[strategy] || definitions.manual_assessment, null, 2);
}

export default function DynamicQuotationConfig() {
  const { user } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();
  const orgId = user?.memberships?.[0]?.organization_id;
  const [kind, setKind] = useState("questionnaire");
  const [form, setForm] = useState({ product: "", version: "1", definition: templateFor("questionnaire"), strategy: "manual_assessment" });
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");

  const insurers = useQuery({ queryKey: ["insurers", "dynamic-config"], queryFn: async () => (await api.get("/insurers/?page_size=100")).data });
  const products = useQuery({ queryKey: ["catalog-products", "dynamic-config"], queryFn: async () => (await api.get("/catalog/products/?page_size=200&ordering=name")).data });
  const configs = useQuery({
    queryKey: ["dynamic-configurations", kind],
    queryFn: async () => (await api.get(`/dynamic-quotation/${CONFIGS[kind].path}/?page_size=100`)).data,
  });

  const ownInsurer = useMemo(() => listData(insurers.data).find((insurer) => String(insurer.organization) === String(orgId)) || null, [insurers.data, orgId]);
  const productRows = useMemo(() => {
    const rows = listData(products.data);
    return ownInsurer ? rows.filter((product) => String(product.insurer) === String(ownInsurer.id)) : rows;
  }, [products.data, ownInsurer]);
  const selectedProduct = productRows.find((product) => String(product.id) === String(form.product));
  const configRows = listData(configs.data);

  function refresh() {
    queryClient.invalidateQueries({ queryKey: ["dynamic-configurations"] });
  }

  const createConfig = useMutation({
    mutationFn: async (payload) => (await api.post(`/dynamic-quotation/${CONFIGS[kind].path}/`, payload)).data,
    onSuccess: () => {
      refresh();
      setForm({ product: "", version: "1", definition: templateFor(kind, form.strategy), strategy: form.strategy });
      toast.push(`${CONFIGS[kind].label} draft created.`, "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const submitConfig = useMutation({
    mutationFn: async (config) => (await api.post(`/dynamic-quotation/${CONFIGS[kind].path}/${config.id}/submit/`, { reason: "" })).data,
    onSuccess: () => {
      refresh();
      setDetail(null);
      toast.push("Configuration submitted for platform review.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  function changeKind(next) {
    setKind(next);
    setError("");
    setForm({ product: "", version: "1", definition: templateFor(next, form.strategy), strategy: form.strategy });
  }

  function changeStrategy(next) {
    setForm({ ...form, strategy: next, definition: templateFor(kind, next) });
  }

  function submit(event) {
    event.preventDefault();
    setError("");
    if (!ownInsurer) {
      setError("Your organisation does not have an insurer profile yet.");
      return;
    }
    if (!selectedProduct) {
      setError("Select a product for this configuration.");
      return;
    }
    let definition;
    try {
      definition = JSON.parse(form.definition);
      if (!definition || typeof definition !== "object" || Array.isArray(definition)) throw new Error("Definition must be a JSON object.");
    } catch (err) {
      setError(err.message || "Definition must be valid JSON.");
      return;
    }
    const payload = {
      insurer: ownInsurer.id,
      product: selectedProduct.id,
      category_profile: selectedProduct.category_profile,
      version: Number(form.version),
      definition,
    };
    if (kind === "pricing") payload.strategy = form.strategy;
    createConfig.mutate(payload);
  }

  if (insurers.isLoading || products.isLoading) return <PageLoader label="Loading configuration data…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Insurer configuration"
        title="Dynamic quotation configuration"
        description="Create questionnaire, pricing and eligibility drafts against your published products. Platform admins review and approve configurations separately."
        actions={<Badge tone="blue"><ShieldCheck className="mr-1 h-3 w-3" /> Drafts only</Badge>}
      />

      {error && <div className="mb-5"><Alert>{error}</Alert></div>}
      {!ownInsurer && <div className="mb-5"><Alert tone="warning">No insurer profile is linked to your organisation, so configurations cannot be created yet.</Alert></div>}

      <Tabs className="mb-5" active={kind} onChange={changeKind} tabs={Object.entries(CONFIGS).map(([value, config]) => ({ value, label: config.label }))} />

      <div className="grid gap-6 xl:grid-cols-[380px_1fr]">
        <section className="surface h-fit p-6">
          <h2 className="font-display text-lg font-bold text-ink-950">Create {CONFIGS[kind].label.toLowerCase()} draft</h2>
          <p className="mt-1 text-xs text-ink-500">Store a versioned, validated definition. Submission sends it to platform moderation.</p>
          <form onSubmit={submit} className="mt-5 space-y-4">
            <Select label="Product" required value={form.product} onChange={(event) => setForm({ ...form, product: event.target.value })} options={productRows.map((product) => ({ value: product.id, label: `${product.name} · v${product.version}` }))} placeholder="Select a product" />
            <Input label="Version" required type="number" min="1" value={form.version} onChange={(event) => setForm({ ...form, version: event.target.value })} />
            {kind === "pricing" && <Select label="Pricing strategy" value={form.strategy} onChange={(event) => changeStrategy(event.target.value)} options={STRATEGIES.map((value) => ({ value, label: titleize(value) }))} />}
            <Textarea label={CONFIGS[kind].title} required className="min-h-[320px] font-mono text-[11px]" value={form.definition} onChange={(event) => setForm({ ...form, definition: event.target.value })} />
            <Button type="submit" className="w-full" loading={createConfig.isPending} icon={FileJson}>Create draft</Button>
          </form>
        </section>

        <section className="space-y-3">
          {configs.isLoading ? <PageLoader label="Loading configurations…" /> : configRows.length ? configRows.map((config) => (
            <div key={config.id} className="surface p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="font-display text-sm font-bold text-ink-950">{config.product_detail?.name || config.product_name || "Product configuration"}</p>
                  <p className="mt-0.5 text-[11px] text-ink-400">{config.insurer_name || "Insurer"} · v{config.version} · updated {formatDate(config.updated_at)}</p>
                </div>
                <StatusBadge status={config.status} />
              </div>
              {config.rejection_reason && <p className="mt-3 rounded-lg bg-red-50 p-2 text-[11px] text-red-700">{config.rejection_reason}</p>}
              <div className="mt-4 flex flex-wrap justify-end gap-2 border-t border-ink-100 pt-4">
                <Button size="sm" variant="secondary" onClick={() => setDetail(config)}>View definition</Button>
                {["draft", "rejected", "inactive"].includes(config.status) && <Button size="sm" icon={Send} loading={submitConfig.isPending} onClick={() => submitConfig.mutate(config)}>Submit for review</Button>}
              </div>
            </div>
          )) : <div className="surface p-12 text-center"><Settings2 className="mx-auto h-9 w-9 text-ink-300" /><p className="mt-3 text-sm font-bold text-ink-800">No configurations yet</p><p className="mt-1 text-xs text-ink-400">Create a draft to begin the moderation workflow.</p></div>}
        </section>
      </div>

      <Modal open={Boolean(detail)} onClose={() => setDetail(null)} title={CONFIGS[kind].title} description={`Version ${detail?.version ?? ""} · ${titleize(detail?.status || "")}`} size="lg" footer={<Button variant="secondary" onClick={() => setDetail(null)}>Close</Button>}>
        <pre className="max-h-[60vh] overflow-auto rounded-xl bg-ink-950 p-4 text-[11px] leading-relaxed text-brand-100">{JSON.stringify(detail?.definition || {}, null, 2)}</pre>
      </Modal>
    </div>
  );
}
