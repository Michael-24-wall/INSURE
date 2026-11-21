import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { History, Layers, Pencil, Plus, Send, Settings2, ShieldCheck, Trash2, Undo2 } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { formatDate, titleize } from "../../lib/format";
import { Alert, Badge, Button, Input, Modal, PageHeader, PageLoader, Select, StatusBadge, Textarea } from "../../components/ui";
import { CatalogIcon } from "../../components/CatalogIcon";

const emptyProduct = {
  category_profile: "",
  name: "",
  code: "",
  description: "",
  target_customer_type: "all",
  product_features: "",
  terms_and_conditions: "",
  pricing_configuration_reference: "",
  underwriting_configuration_reference: "",
  effective_from: "",
  effective_to: "",
};

const definitionSections = [
  {
    key: "coverage_groups",
    path: "coverage-groups",
    label: "Coverage groups",
    fields: [
      { key: "name", label: "Name", required: true },
      { key: "description", label: "Description", type: "textarea" },
      { key: "display_order", label: "Display order", type: "number" },
    ],
  },
  {
    key: "coverage_items",
    path: "coverage-items",
    label: "Coverage items",
    fields: [
      { key: "name", label: "Name", required: true },
      { key: "coverage_type", label: "Coverage type", required: true },
      { key: "description", label: "Description", type: "textarea" },
      { key: "coverage_limit", label: "Coverage limit", type: "number" },
      { key: "currency", label: "Currency" },
      { key: "deductible_or_excess", label: "Deductible / excess", type: "number" },
      { key: "waiting_period_days", label: "Waiting period (days)", type: "number" },
      { key: "is_mandatory", label: "Mandatory", type: "checkbox" },
    ],
  },
  {
    key: "exclusions",
    path: "exclusions",
    label: "Exclusions",
    fields: [
      { key: "title", label: "Title", required: true },
      { key: "description", label: "Description", type: "textarea" },
      { key: "applies_to", label: "Applies to" },
    ],
  },
  {
    key: "eligibility_requirements",
    path: "eligibility",
    label: "Eligibility",
    fields: [
      { key: "label", label: "Label", required: true },
      { key: "description", label: "Description", type: "textarea" },
      { key: "requirement_type", label: "Requirement type" },
      { key: "is_mandatory", label: "Mandatory", type: "checkbox" },
    ],
  },
  {
    key: "required_documents",
    path: "documents",
    label: "Required documents",
    fields: [
      { key: "name", label: "Name", required: true },
      { key: "description", label: "Description", type: "textarea" },
      { key: "is_mandatory", label: "Mandatory", type: "checkbox" },
    ],
  },
  {
    key: "add_ons",
    path: "add-ons",
    label: "Optional add-ons",
    fields: [
      { key: "name", label: "Name", required: true },
      { key: "description", label: "Description", type: "textarea" },
      { key: "coverage_summary", label: "Coverage summary", type: "textarea" },
      { key: "pricing_configuration_reference", label: "Pricing reference" },
    ],
  },
];

function initialDefinition(section) {
  return Object.fromEntries(section.fields.map((field) => [field.key, field.type === "checkbox" ? true : ""]));
}

function definitionLabel(entry) {
  return entry.name || entry.label || entry.title || "Definition";
}

function renderConfigField(field, value, onChange) {
  const fieldId = `config-${field.key}`;
  if (field.type === "boolean") {
    return (
      <label key={field.key} className="flex items-center gap-2 rounded-xl border border-ink-200 px-3 py-2.5 text-sm text-ink-700">
        <input id={fieldId} type="checkbox" checked={Boolean(value)} onChange={(event) => onChange(event.target.checked)} />
        {field.label}
      </label>
    );
  }
  if (field.type === "select") {
    return (
      <Select key={field.key} id={fieldId} label={field.label} required={field.required} value={value ?? ""} onChange={(event) => onChange(event.target.value)} options={field.options || []} placeholder="Select an option" />
    );
  }
  if (field.type === "multiselect") {
    return (
      <Input key={field.key} id={fieldId} label={`${field.label} (comma separated)`} required={field.required} value={Array.isArray(value) ? value.join(", ") : value || ""} onChange={(event) => onChange(event.target.value.split(",").map((item) => item.trim()).filter(Boolean))} />
    );
  }
  if (field.type === "textarea" || field.type === "json") {
    return (
      <Textarea key={field.key} id={fieldId} label={field.label} required={field.required} value={typeof value === "string" ? value : JSON.stringify(value ?? {}, null, 2)} onChange={(event) => onChange(event.target.value)} />
    );
  }
  return (
    <Input key={field.key} id={fieldId} label={field.label} required={field.required} type={["number", "decimal"].includes(field.type) ? "number" : field.type === "date" ? "date" : "text"} value={value ?? ""} onChange={(event) => onChange(["number", "decimal"].includes(field.type) ? Number(event.target.value) : event.target.value)} />
  );
}

export default function CatalogProducts() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const toast = useToast();
  const orgId = user?.memberships?.[0]?.organization_id;
  const [form, setForm] = useState(emptyProduct);
  const [editing, setEditing] = useState(null);
  const [modal, setModal] = useState(null);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [configValues, setConfigValues] = useState({});
  const [definitionSection, setDefinitionSection] = useState(definitionSections[0].key);
  const [definitionForm, setDefinitionForm] = useState(initialDefinition(definitionSections[0]));

  const categories = useQuery({
    queryKey: ["catalog-categories"],
    queryFn: async () => (await api.get("/catalog/categories/?page_size=100")).data,
  });
  const insurers = useQuery({
    queryKey: ["insurers", "own"],
    queryFn: async () => (await api.get("/insurers/?page_size=100")).data,
  });
  const products = useQuery({
    queryKey: ["catalog-products"],
    queryFn: async () => (await api.get("/catalog/products/?page_size=200&ordering=-created_at")).data,
  });
  const detail = useQuery({
    queryKey: ["catalog-product-detail", selected?.id],
    enabled: Boolean(selected?.id),
    queryFn: async () => (await api.get(`/catalog/products/${selected.id}/`)).data,
  });
  const schema = useQuery({
    queryKey: ["catalog-product-schema", selected?.id],
    enabled: Boolean(selected?.id) && modal === "configuration",
    queryFn: async () => (await api.get(`/catalog/products/${selected.id}/configuration/schema/`)).data,
  });

  const ownInsurer = useMemo(() => listData(insurers.data).find((insurer) => String(insurer.organization) === String(orgId)) || null, [insurers.data, orgId]);
  const categoryRows = listData(categories.data);
  const rows = useMemo(() => {
    const term = search.toLowerCase();
    return listData(products.data).filter((product) => {
      if (statusFilter && product.status !== statusFilter) return false;
      if (categoryFilter && product.category_profile !== categoryFilter) return false;
      if (!term) return true;
      return [product.name, product.code, product.category_profile_detail?.display_name, product.insurer_detail?.display_name].join(" ").toLowerCase().includes(term);
    });
  }, [products.data, search, statusFilter, categoryFilter]);

  const saveProduct = useMutation({
    mutationFn: async () => {
      const payload = {
        ...form,
        insurer: ownInsurer?.id,
        product_features: form.product_features.split("\n").map((item) => item.trim()).filter(Boolean),
      };
      if (editing) {
        delete payload.insurer;
        return (await api.patch(`/catalog/products/${editing.id}/`, payload)).data;
      }
      return (await api.post("/catalog/products/", payload)).data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["catalog-products"] });
      toast.push(editing ? "Product definition updated." : "Product definition created.", "success");
      setModal(null);
      setEditing(null);
      setForm(emptyProduct);
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const lifecycle = useMutation({
    mutationFn: async ({ product, action }) => (await api.post(`/catalog/products/${product.id}/${action}/`)).data,
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["catalog-products"] });
      queryClient.invalidateQueries({ queryKey: ["catalog-product-detail"] });
      toast.push(variables.action === "submit" ? "Product submitted for platform review." : "Product withdrawn.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const saveConfiguration = useMutation({
    mutationFn: async () => {
      const definitions = (schema.data?.data || {}).product_configuration_fields || [];
      const values = { ...configValues };
      definitions.forEach((field) => {
        if ((field.type === "json" || field.type === "textarea" || field.type === "text") && typeof values[field.key] === "string") {
          if (field.type === "json") {
            try {
              values[field.key] = JSON.parse(values[field.key]);
            } catch {
              throw new Error(`${field.label} must be valid JSON`);
            }
          }
        }
      });
      return (await api.post(`/catalog/products/${selected.id}/configuration/`, {
        product: selected.id,
        category_configuration: schema.data.id,
        schema_version: schema.data.schema_version,
        values,
      })).data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["catalog-product-detail"] });
      toast.push("Validated product configuration saved.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const saveDefinition = useMutation({
    mutationFn: async () => {
      const section = definitionSections.find((item) => item.key === definitionSection);
      const payload = { product: selected.id };
      section.fields.forEach((field) => {
        const value = definitionForm[field.key];
        if (field.type === "number") payload[field.key] = value === "" ? null : Number(value);
        else if (field.type === "checkbox") payload[field.key] = Boolean(value);
        else payload[field.key] = value;
      });
      return (await api.post(`/catalog/products/${selected.id}/${section.path}/`, payload)).data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["catalog-product-detail"] });
      setDefinitionForm(initialDefinition(definitionSections.find((item) => item.key === definitionSection)));
      toast.push("Product definition saved.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const deleteDefinition = useMutation({
    mutationFn: async ({ section, id }) => api.delete(`/catalog/products/${selected.id}/${section.path}/${id}/`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["catalog-product-detail"] });
      toast.push("Definition removed.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  useEffect(() => {
    if (!schema.data) return;
    const existing = detail.data?.active_configuration?.values || {};
    setConfigValues(Object.fromEntries(((schema.data.data || {}).product_configuration_fields || []).map((field) => [field.key, existing[field.key] ?? (field.type === "boolean" ? false : field.type === "multiselect" ? [] : "")])));
  }, [schema.data, detail.data]);

  function openCreate() {
    setError("");
    setEditing(null);
    setForm({ ...emptyProduct, category_profile: categoryRows[0]?.id || "" });
    setModal("product");
  }

  function openEdit(product) {
    setError("");
    setEditing(product);
    setForm({
      category_profile: product.category_profile,
      name: product.name,
      code: product.code,
      description: product.description || "",
      target_customer_type: product.target_customer_type,
      product_features: (product.product_features || []).join("\n"),
      terms_and_conditions: product.terms_and_conditions || "",
      pricing_configuration_reference: product.pricing_configuration_reference || "",
      underwriting_configuration_reference: product.underwriting_configuration_reference || "",
      effective_from: product.effective_from || "",
      effective_to: product.effective_to || "",
    });
    setModal("product");
  }

  function openDetail(product, nextModal = "detail") {
    setError("");
    setSelected(product);
    setModal(nextModal);
  }

  function submitProduct(event) {
    event.preventDefault();
    setError("");
    if (!editing && !ownInsurer) {
      setError("No insurer profile is linked to your organization. Ask an administrator to verify your organization first.");
      return;
    }
    saveProduct.mutate();
  }

  if (categories.isLoading || products.isLoading) return <PageLoader />;

  return (
    <div>
      <PageHeader
        eyebrow="Multi-line catalogue"
        title="Insurance product definitions"
        description="Configure products across all ten insurance categories. Publication remains limited to approved, authorised insurers and genuinely available lines."
        actions={<Button icon={Plus} onClick={openCreate}>New definition</Button>}
      />

      {error && <div className="mb-5"><Alert>{error}</Alert></div>}
      {!ownInsurer && <div className="mb-5"><Alert tone="warning">Your organisation does not have an insurer profile yet, so new product definitions cannot be created.</Alert></div>}

      <div className="surface mb-5 grid gap-3 p-4 sm:grid-cols-[1fr_180px_220px]">
        <Input placeholder="Search definitions" value={search} onChange={(event) => setSearch(event.target.value)} aria-label="Search product definitions" />
        <Select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)} aria-label="Filter by status" placeholder="All statuses" options={["draft", "submitted", "under_review", "information_required", "approved", "published", "rejected", "suspended", "expired", "withdrawn"]} />
        <Select value={categoryFilter} onChange={(event) => setCategoryFilter(event.target.value)} aria-label="Filter by category" placeholder="All categories" options={categoryRows.map((category) => ({ value: category.id, label: category.display_name }))} />
      </div>

      {rows.length ? (
        <div className="grid gap-4 xl:grid-cols-2">
          {rows.map((product) => (
            <div key={product.id} className="surface p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><CatalogIcon name={product.category_profile_detail?.icon} /></span>
                  <div>
                    <p className="font-display text-sm font-bold text-ink-950">{product.name}</p>
                    <p className="mt-0.5 text-[11px] text-ink-400">{product.category_profile_detail?.display_name} · {product.code}</p>
                  </div>
                </div>
                <StatusBadge status={product.status} />
              </div>
              <p className="mt-3 line-clamp-2 text-xs leading-relaxed text-ink-500">{product.description || "No description."}</p>
              <div className="mt-4 grid grid-cols-3 gap-3 rounded-xl bg-ink-50 p-3 text-[11px]">
                <div><p className="text-ink-400">Version</p><p className="mt-1 font-bold text-ink-900">v{product.version}</p></div>
                <div><p className="text-ink-400">Coverage items</p><p className="mt-1 font-bold text-ink-900">{product.coverage_items?.length || 0}</p></div>
                <div><p className="text-ink-400">Updated</p><p className="mt-1 font-bold text-ink-900">{formatDate(product.updated_at)}</p></div>
              </div>
              {product.rejection_reason && <p className="mt-3 rounded-lg bg-red-50 p-2 text-[10px] text-red-700">{product.rejection_reason}</p>}
              <div className="mt-4 flex flex-wrap justify-end gap-2 border-t border-ink-100 pt-4">
                <Button size="sm" variant="secondary" icon={Settings2} onClick={() => openDetail(product, "configuration")}>Configure</Button>
                <Button size="sm" variant="secondary" icon={Layers} onClick={() => openDetail(product, "detail")}>Definitions</Button>
                <Button size="sm" variant="secondary" icon={History} onClick={() => openDetail(product, "history")}>History</Button>
                {!["submitted", "under_review"].includes(product.status) && <Button size="sm" variant="secondary" icon={Pencil} onClick={() => openEdit(product)}>Edit</Button>}
                {["draft", "information_required", "rejected", "withdrawn"].includes(product.status) && <Button size="sm" icon={Send} onClick={() => lifecycle.mutate({ product, action: "submit" })}>Submit</Button>}
                {["draft", "submitted", "information_required", "rejected", "approved", "suspended"].includes(product.status) && <Button size="sm" variant="danger-soft" icon={Undo2} onClick={() => lifecycle.mutate({ product, action: "withdraw" })}>Withdraw</Button>}
              </div>
            </div>
          ))}
        </div>
      ) : <div className="surface p-12 text-center"><Layers className="mx-auto h-9 w-9 text-ink-300" /><p className="mt-3 text-sm font-bold text-ink-800">No product definitions</p><p className="mt-1 text-xs text-ink-400">Create a definition or adjust your filters.</p></div>}

      <Modal open={modal === "product"} onClose={() => setModal(null)} title={editing ? "Edit product definition" : "New product definition"} description="Core product metadata. Insurer-specific validated configuration and coverage are added after creation." size="lg" footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button onClick={submitProduct} loading={saveProduct.isPending}>{editing ? "Save changes" : "Create definition"}</Button></>}>
        <form onSubmit={submitProduct} className="grid gap-4 sm:grid-cols-2">
          <Select label="Insurance category" required className="sm:col-span-2" value={form.category_profile} onChange={(event) => setForm({ ...form, category_profile: event.target.value })} options={categoryRows.map((category) => ({ value: category.id, label: category.display_name }))} placeholder="Select a category" />
          <Input label="Product name" required value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
          <Input label="Product code" required value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} />
          <Select label="Target customer type" value={form.target_customer_type} onChange={(event) => setForm({ ...form, target_customer_type: event.target.value })} options={["individual", "business", "group", "all"]} />
          <Input label="Pricing configuration reference" value={form.pricing_configuration_reference} onChange={(event) => setForm({ ...form, pricing_configuration_reference: event.target.value })} placeholder="Reference only — no pricing rules here" />
          <Input label="Underwriting configuration reference" value={form.underwriting_configuration_reference} onChange={(event) => setForm({ ...form, underwriting_configuration_reference: event.target.value })} placeholder="Reference only" />
          <Input label="Effective from" type="date" value={form.effective_from} onChange={(event) => setForm({ ...form, effective_from: event.target.value })} />
          <Input label="Effective to" type="date" value={form.effective_to} onChange={(event) => setForm({ ...form, effective_to: event.target.value })} />
          <Textarea label="Description" className="sm:col-span-2" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />
          <Textarea label="Product features (one per line)" className="sm:col-span-2" value={form.product_features} onChange={(event) => setForm({ ...form, product_features: event.target.value })} />
          <Textarea label="Terms and conditions" className="sm:col-span-2" value={form.terms_and_conditions} onChange={(event) => setForm({ ...form, terms_and_conditions: event.target.value })} />
        </form>
      </Modal>

      <Modal open={modal === "configuration"} onClose={() => setModal(null)} title="Validated product configuration" description={selected?.name} size="lg" footer={<><Button variant="secondary" onClick={() => setModal(null)}>Close</Button><Button onClick={() => saveConfiguration.mutate()} loading={saveConfiguration.isPending || schema.isLoading} disabled={!schema.data}>Save configuration</Button></>}>
        {error && <div className="mb-4"><Alert>{error}</Alert></div>}
        {schema.isLoading ? <PageLoader label="Loading category schema…" /> : (
          <>
            <Alert tone="info">Fields are defined by the category schema. Unknown keys and unsupported types are rejected by the backend.</Alert>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              {((schema.data?.data || {}).product_configuration_fields || []).map((field) => renderConfigField(field, configValues[field.key], (value) => setConfigValues({ ...configValues, [field.key]: value })))}
            </div>
          </>
        )}
      </Modal>

      <Modal open={modal === "detail"} onClose={() => setModal(null)} title="Coverage and supporting definitions" description={selected?.name} size="xl" footer={<Button variant="secondary" onClick={() => setModal(null)}>Close</Button>}>
        {error && <div className="mb-4"><Alert>{error}</Alert></div>}
        <div className="grid gap-5 lg:grid-cols-[220px_1fr]">
          <div className="space-y-1">
            {definitionSections.map((section) => (
              <button key={section.key} type="button" onClick={() => { setDefinitionSection(section.key); setDefinitionForm(initialDefinition(section)); }} className={`w-full rounded-xl px-3 py-2 text-left text-xs font-semibold ${definitionSection === section.key ? "bg-brand-50 text-brand-700" : "text-ink-500 hover:bg-ink-50"}`}>
                {section.label} <span className="ml-1 text-ink-400">({detail.data?.[section.key]?.length || 0})</span>
              </button>
            ))}
          </div>
          <div>
            <div className="surface p-4">
              <p className="text-sm font-bold text-ink-900">Add {definitionSections.find((section) => section.key === definitionSection)?.label.toLowerCase()}</p>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                {definitionSections.find((section) => section.key === definitionSection)?.fields.map((field) => field.type === "checkbox" ? (
                  <label key={field.key} className="flex items-center gap-2 text-xs text-ink-700"><input type="checkbox" checked={Boolean(definitionForm[field.key])} onChange={(event) => setDefinitionForm({ ...definitionForm, [field.key]: event.target.checked })} /> {field.label}</label>
                ) : field.type === "textarea" ? (
                  <Textarea key={field.key} label={field.label} required={field.required} value={definitionForm[field.key]} onChange={(event) => setDefinitionForm({ ...definitionForm, [field.key]: event.target.value })} />
                ) : (
                  <Input key={field.key} label={field.label} required={field.required} type={field.type === "number" ? "number" : "text"} value={definitionForm[field.key]} onChange={(event) => setDefinitionForm({ ...definitionForm, [field.key]: event.target.value })} />
                ))}
              </div>
              <div className="mt-4 flex justify-end"><Button size="sm" icon={Plus} loading={saveDefinition.isPending} onClick={() => saveDefinition.mutate()}>Add definition</Button></div>
            </div>
            <div className="mt-4 space-y-2">
              {(detail.data?.[definitionSection] || []).map((entry) => (
                <div key={entry.id} className="flex items-center justify-between rounded-xl border border-ink-100 px-3 py-2.5">
                  <div><p className="text-xs font-bold text-ink-900">{definitionLabel(entry)}</p><p className="mt-0.5 text-[11px] text-ink-400">{entry.coverage_type || entry.requirement_type || entry.description || "Insurer-defined"}</p></div>
                  <button type="button" onClick={() => deleteDefinition.mutate({ section: definitionSections.find((section) => section.key === definitionSection), id: entry.id })} className="rounded-lg p-1.5 text-ink-400 hover:bg-red-50 hover:text-red-600" aria-label={`Remove ${definitionLabel(entry)}`}><Trash2 className="h-3.5 w-3.5" /></button>
                </div>
              ))}
              {!(detail.data?.[definitionSection] || []).length && <p className="rounded-xl bg-ink-50 p-4 text-center text-xs text-ink-400">No definitions in this section yet.</p>}
            </div>
          </div>
        </div>
      </Modal>

      <Modal open={modal === "history"} onClose={() => setModal(null)} title="Version and moderation history" description={selected?.name} size="lg" footer={<Button variant="secondary" onClick={() => setModal(null)}>Close</Button>}>
        <div className="space-y-5">
          <div>
            <p className="mb-2 text-xs font-bold uppercase tracking-wide text-ink-500">Product versions</p>
            <div className="space-y-2">
              {(detail.data?.versions || []).map((version) => (
                <div key={version.id} className="rounded-xl border border-ink-100 p-3">
                  <div className="flex items-center justify-between"><p className="text-xs font-bold text-ink-900">v{version.version_number}</p><Badge>{titleize(version.status)}</Badge></div>
                  <p className="mt-1 text-[11px] text-ink-500">{version.change_summary || "Version recorded"}</p>
                  <p className="mt-1 text-[10px] text-ink-400">{formatDate(version.created_at)}{version.published_at ? ` · published ${formatDate(version.published_at)}` : ""}</p>
                </div>
              ))}
            </div>
          </div>
          <div>
            <p className="mb-2 text-xs font-bold uppercase tracking-wide text-ink-500">Moderation events</p>
            <div className="space-y-2">
              {(detail.data?.moderation_events || []).map((event) => (
                <div key={event.id} className="rounded-xl bg-ink-50 p-3 text-xs">
                  <div className="flex items-center justify-between"><span className="font-bold text-ink-900">{titleize(event.action)}</span><span className="text-[10px] text-ink-400">{formatDate(event.created_at)}</span></div>
                  <p className="mt-1 text-[11px] text-ink-500">{event.from_status || "—"} → {event.to_status || "—"}{event.reason ? ` · ${event.reason}` : ""}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </Modal>

      <div className="mt-6 flex items-center gap-2 text-[11px] text-ink-400"><ShieldCheck className="h-3.5 w-3.5" /> Motor products continue through the existing quotation, policy and claims engine. This catalogue manages definitions and publication only.</div>
    </div>
  );
}
