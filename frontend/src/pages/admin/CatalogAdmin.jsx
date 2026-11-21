import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Layers, Send, ShieldCheck, ShieldX, SlidersHorizontal, XCircle } from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { useToast } from "../../context/ToastContext";
import { formatDate, titleize } from "../../lib/format";
import { Alert, Badge, Button, Input, Modal, PageHeader, PageLoader, StatusBadge, Tabs, Textarea } from "../../components/ui";
import { CatalogIcon } from "../../components/CatalogIcon";

const STATUS_FILTERS = ["submitted", "under_review", "approved", "published", "information_required", "rejected", "suspended", "expired", ""];

export default function CatalogAdmin() {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [tab, setTab] = useState("moderation");
  const [status, setStatus] = useState("submitted");
  const [search, setSearch] = useState("");
  const [modal, setModal] = useState(null);
  const [selected, setSelected] = useState(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [categoryForm, setCategoryForm] = useState({ active: true, publication_available: false, display_name: "", description: "", icon: "" });

  const products = useQuery({
    queryKey: ["catalog-admin-products", status, search],
    queryFn: async () => (await api.get(`/catalog/products/?page_size=200&ordering=-created_at${status ? `&status=${status}` : ""}${search ? `&search=${encodeURIComponent(search)}` : ""}`)).data,
  });
  const categories = useQuery({
    queryKey: ["catalog-admin-categories"],
    queryFn: async () => (await api.get("/catalog/categories/?page_size=100")).data,
  });
  const configurations = useQuery({
    queryKey: ["catalog-admin-configurations"],
    queryFn: async () => (await api.get("/catalog/category-configurations/?page_size=200&ordering=-schema_version")).data,
  });

  const moderate = useMutation({
    mutationFn: async () => (await api.post(`/catalog/products/${selected.id}/${modal}/`, { reason })).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["catalog-admin-products"] });
      queryClient.invalidateQueries({ queryKey: ["catalog-products"] });
      toast.push(`Product ${String(modal).replace(/_/g, " ")}.`, "success");
      setModal(null);
      setSelected(null);
      setReason("");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const updateCategory = useMutation({
    mutationFn: async () => (await api.patch(`/catalog/categories/${selected.id}/`, categoryForm)).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["catalog-admin-categories"] });
      queryClient.invalidateQueries({ queryKey: ["catalog-categories"] });
      toast.push("Category updated.", "success");
      setModal(null);
      setSelected(null);
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  const activateSchema = useMutation({
    mutationFn: async (configuration) => (await api.post(`/catalog/category-configurations/${configuration.id}/activate/`)).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["catalog-admin-configurations"] });
      toast.push("Configuration schema activated.", "success");
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  function openModeration(product, action) {
    setError("");
    setSelected(product);
    setReason("");
    setModal(action);
  }

  function openCategory(category) {
    setError("");
    setSelected(category);
    setCategoryForm({
      active: category.active,
      publication_available: category.publication_available,
      display_name: category.display_name,
      description: category.description || "",
      icon: category.icon,
    });
    setModal("category");
  }

  function submit(event) {
    event.preventDefault();
    setError("");
    if (["reject", "suspend", "request_information", "expire"].includes(modal) && !reason.trim()) {
      setError("Provide a reason for this action.");
      return;
    }
    moderate.mutate();
  }

  if (products.isLoading || categories.isLoading || configurations.isLoading) return <PageLoader />;

  const productRows = listData(products.data);
  const categoryRows = listData(categories.data);
  const configurationRows = listData(configurations.data);

  return (
    <div>
      <PageHeader
        eyebrow="Platform governance"
        title="Multi-line catalogue control"
        description="Manage the ten-category registry, validated configuration schemas, and insurer product submission lifecycle. Insurers cannot approve their own products."
        actions={<Badge tone="blue"><ShieldCheck className="mr-1 h-3 w-3" /> Platform moderation</Badge>}
      />

      {error && <div className="mb-5"><Alert>{error}</Alert></div>}

      <Tabs className="mb-5" active={tab} onChange={setTab} tabs={[
        { value: "moderation", label: "Product moderation" },
        { value: "categories", label: "Category registry" },
        { value: "schemas", label: "Configuration schemas" },
      ]} />

      {tab === "moderation" && (
        <>
          <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <Tabs active={status} onChange={setStatus} tabs={STATUS_FILTERS.map((value) => ({ value, label: value ? titleize(value) : "All" }))} />
            <Input placeholder="Search definitions" value={search} onChange={(event) => setSearch(event.target.value)} className="w-full lg:w-72" aria-label="Search product definitions" />
          </div>
          {productRows.length ? (
            <div className="grid gap-4 xl:grid-cols-2">
              {productRows.map((product) => (
                <div key={product.id} className="surface p-5">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><CatalogIcon name={product.category_profile_detail?.icon} /></span>
                      <div>
                        <p className="font-display text-sm font-bold text-ink-950">{product.name}</p>
                        <p className="mt-0.5 text-[11px] text-ink-400">{product.insurer_detail?.display_name} · {product.category_profile_detail?.display_name} · v{product.version}</p>
                      </div>
                    </div>
                    <StatusBadge status={product.status} />
                  </div>
                  <p className="mt-3 line-clamp-2 text-xs text-ink-500">{product.description || "No description."}</p>
                  {product.rejection_reason && <p className="mt-3 rounded-lg bg-red-50 p-2 text-[10px] text-red-700">{product.rejection_reason}</p>}
                  <div className="mt-4 flex flex-wrap justify-end gap-2 border-t border-ink-100 pt-4">
                    {product.status === "submitted" && <Button size="sm" variant="secondary" onClick={() => openModeration(product, "start_review")}>Start review</Button>}
                    {["submitted", "under_review"].includes(product.status) && <Button size="sm" icon={CheckCircle2} onClick={() => openModeration(product, "approve")}>Approve</Button>}
                    {product.status === "approved" && <Button size="sm" icon={Send} onClick={() => openModeration(product, "publish")}>Publish</Button>}
                    {["submitted", "under_review"].includes(product.status) && <Button size="sm" variant="secondary" onClick={() => openModeration(product, "request_information")}>Request information</Button>}
                    {["submitted", "under_review", "information_required", "approved"].includes(product.status) && <Button size="sm" variant="danger-soft" icon={XCircle} onClick={() => openModeration(product, "reject")}>Reject</Button>}
                    {product.status === "published" && <Button size="sm" variant="danger-soft" icon={ShieldX} onClick={() => openModeration(product, "suspend")}>Suspend</Button>}
                    {["approved", "published", "suspended"].includes(product.status) && <Button size="sm" variant="secondary" onClick={() => openModeration(product, "expire")}>Expire</Button>}
                  </div>
                </div>
              ))}
            </div>
          ) : <div className="surface p-12 text-center"><Layers className="mx-auto h-9 w-9 text-ink-300" /><p className="mt-3 text-sm font-bold text-ink-800">Nothing in this queue</p><p className="mt-1 text-xs text-ink-400">Submitted product definitions will appear here.</p></div>}
        </>
      )}

      {tab === "categories" && (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {categoryRows.map((category) => (
            <div key={category.id} className="surface p-5">
              <div className="flex items-start justify-between">
                <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><CatalogIcon name={category.icon} /></span>
                <div className="flex gap-1"><Badge tone={category.active ? "green" : "gray"}>{category.active ? "Active" : "Inactive"}</Badge><Badge tone={category.publication_available ? "green" : "amber"}>{category.publication_available ? "Publishable" : "Expanding"}</Badge></div>
              </div>
              <p className="mt-4 font-display text-sm font-bold text-ink-950">{category.display_name}</p>
              <p className="mt-1 text-[11px] text-ink-400">{category.stable_code} · {category.category_slug}</p>
              <p className="mt-3 line-clamp-3 text-xs leading-relaxed text-ink-500">{category.description || "No description."}</p>
              <div className="mt-4 flex items-center justify-between border-t border-ink-100 pt-4">
                <span className="text-[10px] text-ink-400">Updated {formatDate(category.updated_at)}</span>
                <Button size="sm" variant="secondary" icon={SlidersHorizontal} onClick={() => openCategory(category)}>Manage</Button>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "schemas" && (
        <div className="space-y-3">
          {configurationRows.map((configuration) => (
            <div key={configuration.id} className="surface flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="flex items-center gap-2"><p className="text-sm font-bold text-ink-900">{configuration.category_profile_detail?.display_name}</p><Badge tone={configuration.status === "active" ? "green" : "gray"}>{titleize(configuration.status)}</Badge></div>
                <p className="mt-1 text-[11px] text-ink-400">Schema v{configuration.schema_version} · {Object.keys(configuration.data || {}).length} definition groups · updated {formatDate(configuration.updated_at)}</p>
              </div>
              {configuration.status !== "active" && <Button size="sm" icon={CheckCircle2} loading={activateSchema.isPending} onClick={() => activateSchema.mutate(configuration)}>Activate</Button>}
            </div>
          ))}
        </div>
      )}

      <Modal open={["approve", "publish", "start_review", "reject", "suspend", "expire", "request_information"].includes(modal)} onClose={() => setModal(null)} title={titleize(modal || "")} description={selected?.name} footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button onClick={submit} loading={moderate.isPending} variant={["reject", "suspend", "expire"].includes(modal) ? "danger" : "primary"}>{titleize(modal || "")}</Button></>}>
        <form onSubmit={submit} className="space-y-4">
          {modal === "publish" && <Alert tone="info">Publishing exposes the product to public discovery only while the insurer, authorisation, category availability and effective dates remain valid.</Alert>}
          {modal === "approve" && <Alert tone="info">Approval records platform review. A separate publish action is required for public visibility.</Alert>}
          {["reject", "suspend", "request_information", "expire"].includes(modal) && <Textarea label="Reason" required value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Explain the decision." />}
          {["approve", "publish", "start_review"].includes(modal) && <Textarea label="Note (optional)" value={reason} onChange={(event) => setReason(event.target.value)} />}
        </form>
      </Modal>

      <Modal open={modal === "category"} onClose={() => setModal(null)} title="Manage insurance category" description={selected?.stable_code} footer={<><Button variant="secondary" onClick={() => setModal(null)}>Cancel</Button><Button onClick={() => updateCategory.mutate()} loading={updateCategory.isPending}>Save category</Button></>}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label="Display name" value={categoryForm.display_name} onChange={(event) => setCategoryForm({ ...categoryForm, display_name: event.target.value })} />
          <Input label="Visual identifier" value={categoryForm.icon} onChange={(event) => setCategoryForm({ ...categoryForm, icon: event.target.value })} placeholder="Car, HeartPulse, Ship…" />
          <Textarea label="Description" className="sm:col-span-2" value={categoryForm.description} onChange={(event) => setCategoryForm({ ...categoryForm, description: event.target.value })} />
          <label className="flex items-center gap-2 text-sm text-ink-700"><input type="checkbox" checked={categoryForm.active} onChange={(event) => setCategoryForm({ ...categoryForm, active: event.target.checked })} /> Active in registry</label>
          <label className="flex items-center gap-2 text-sm text-ink-700"><input type="checkbox" checked={categoryForm.publication_available} onChange={(event) => setCategoryForm({ ...categoryForm, publication_available: event.target.checked })} /> Available for publication</label>
        </div>
      </Modal>
    </div>
  );
}
