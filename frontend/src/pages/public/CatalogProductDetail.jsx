import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, FileText, ShieldCheck } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import api from "../../api/client";
import { Alert, Badge, Button, PageLoader } from "../../components/ui";
import { CatalogIcon } from "../../components/CatalogIcon";

export default function CatalogProductDetail() {
  const { id } = useParams();
  const product = useQuery({
    queryKey: ["public-catalog-product", id],
    queryFn: async () => (await api.get(`/catalog/public/products/${id}/`)).data,
  });

  if (product.isLoading) return <PageLoader label="Loading product definition…" />;
  if (product.isError || !product.data) return <div className="mx-auto max-w-4xl px-4 py-16"><Alert title="Product not found">This product definition is not publicly published.</Alert></div>;

  const item = product.data;
  return (
    <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
      <Link to="/marketplace/catalog" className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700"><ArrowLeft className="h-3.5 w-3.5" /> Back to catalogue</Link>
      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_320px]">
        <div>
          <div className="surface p-7">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex items-start gap-4">
                <span className="grid h-12 w-12 place-items-center rounded-2xl bg-brand-50 text-brand-700"><CatalogIcon name={item.category?.icon} /></span>
                <div><p className="eyebrow">{item.category?.display_name}</p><h1 className="mt-1 font-display text-2xl font-bold text-ink-950 sm:text-3xl">{item.name}</h1><p className="mt-1 text-xs text-ink-400">{item.code} · version {item.version}</p></div>
              </div>
              <Badge tone="green"><ShieldCheck className="mr-1 h-3 w-3" /> Published</Badge>
            </div>
            <p className="mt-6 text-sm leading-relaxed text-ink-600">{item.description || "Insurer-defined product definition."}</p>
            <div className="mt-6 flex flex-wrap gap-2">{(item.product_features || []).map((feature) => <Badge key={feature} tone="blue">{feature}</Badge>)}</div>
            <div className="mt-8 grid gap-4 sm:grid-cols-2">
              <div className="rounded-2xl bg-ink-50 p-5"><p className="text-xs font-bold uppercase tracking-wide text-ink-400">Insurer</p><p className="mt-2 text-sm font-bold text-ink-900">{item.insurer?.display_name}</p><p className="mt-1 text-[11px] text-ink-400">Licence {item.insurer?.license_number || "verified"}</p></div>
              <div className="rounded-2xl bg-ink-50 p-5"><p className="text-xs font-bold uppercase tracking-wide text-ink-400">Customer type</p><p className="mt-2 text-sm font-bold text-ink-900">{String(item.target_customer_type || "all").replace(/_/g, " ")}</p><p className="mt-1 text-[11px] text-ink-400">Published {item.published_at ? new Date(item.published_at).toLocaleDateString() : "—"}</p></div>
            </div>
          </div>

          <div className="mt-6 space-y-4">
            <section className="surface p-6"><h2 className="font-display text-lg font-bold text-ink-950">Coverage items</h2><div className="mt-4 space-y-3">{(item.coverage_items || []).length ? item.coverage_items.map((coverage) => (
              <div key={coverage.id} className="rounded-xl border border-ink-100 p-4"><div className="flex items-center justify-between gap-3"><p className="text-sm font-bold text-ink-900">{coverage.name}</p><Badge tone={coverage.is_mandatory ? "green" : "gray"}>{coverage.is_mandatory ? "Core" : "Optional"}</Badge></div><p className="mt-1 text-xs text-ink-500">{coverage.description || coverage.coverage_type}</p>{coverage.coverage_limit && <p className="mt-2 text-xs font-semibold text-ink-800">Limit {coverage.coverage_limit} {coverage.currency}</p>}</div>
            )) : <p className="text-xs text-ink-400">No coverage items published.</p>}</div></section>
            <section className="surface p-6"><h2 className="font-display text-lg font-bold text-ink-950">Optional packages</h2><div className="mt-4 grid gap-3 sm:grid-cols-2">{(item.coverage_packages || []).length ? item.coverage_packages.map((pack) => (
              <div key={pack.id} className="rounded-xl bg-ink-50 p-4"><p className="text-sm font-bold text-ink-900">{pack.name}</p><p className="mt-1 text-xs text-ink-500">{pack.description || "Insurer-defined package"}</p><p className="mt-2 text-[11px] text-ink-400">{pack.coverage_items?.length || 0} coverage items</p></div>
            )) : <p className="text-xs text-ink-400">No optional packages published.</p>}</div></section>
            <div className="grid gap-4 lg:grid-cols-2">
              <section className="surface p-6"><h2 className="font-display text-lg font-bold text-ink-950">Exclusions</h2><ul className="mt-4 space-y-2">{(item.exclusions || []).length ? item.exclusions.map((exclusion, index) => <li key={exclusion.id || index} className="rounded-xl bg-red-50 p-3 text-xs text-red-800"><span className="font-bold">{exclusion.title}.</span> {exclusion.description}</li>) : <li className="text-xs text-ink-400">No exclusions published.</li>}</ul></section>
              <section className="surface p-6"><h2 className="font-display text-lg font-bold text-ink-950">Required documents</h2><ul className="mt-4 space-y-2">{(item.required_documents || []).length ? item.required_documents.map((document, index) => <li key={document.id || index} className="flex items-center gap-2 rounded-xl bg-ink-50 p-3 text-xs text-ink-700"><FileText className="h-3.5 w-3.5 text-brand-600" /> {document.name}{document.is_mandatory ? " (required)" : ""}</li>) : <li className="text-xs text-ink-400">No documents specified.</li>}</ul></section>
            </div>
          </div>
        </div>
        <aside className="surface h-fit p-6">
          <CheckCircle2 className="h-8 w-8 text-brand-600" />
          <h2 className="mt-4 font-display text-lg font-bold text-ink-950">Definition information</h2>
          <p className="mt-2 text-xs leading-relaxed text-ink-500">This page shows the insurer&apos;s published product definition. It does not quote a premium, calculate rates, issue cover or create a policy.</p>
          <Alert tone="info" className="mt-5">Motor products remain available through the existing quote and policy workflow on the main marketplace.</Alert>
          <Link to="/marketplace" className="mt-5 block"><Button className="w-full">Visit motor marketplace</Button></Link>
        </aside>
      </div>
    </div>
  );
}
