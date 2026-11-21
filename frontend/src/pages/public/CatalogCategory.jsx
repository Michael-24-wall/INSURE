import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, ShieldCheck } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import api, { listData } from "../../api/client";
import { Alert, Badge, Button, PageLoader } from "../../components/ui";
import { CatalogIcon } from "../../components/CatalogIcon";

export default function CatalogCategory() {
  const { code } = useParams();
  const categories = useQuery({
    queryKey: ["public-catalog-categories"],
    queryFn: async () => (await api.get("/catalog/public/categories/?page_size=100")).data,
  });
  const products = useQuery({
    queryKey: ["public-catalog-products", code],
    queryFn: async () => (await api.get(`/catalog/public/products/?page_size=200&ordering=name&category_profile__stable_code=${encodeURIComponent(code)}`)).data,
  });

  if (categories.isLoading || products.isLoading) return <PageLoader label="Loading category…" />;
  const category = listData(categories.data).find((entry) => entry.stable_code === code);
  const productRows = listData(products.data);

  if (!category) {
    return <div className="mx-auto max-w-4xl px-4 py-16"><Alert title="Category not found">This insurance category is not active in the registry.</Alert><div className="mt-5"><Link to="/marketplace/catalog"><Button variant="secondary" icon={ArrowLeft}>Back to catalogue</Button></Link></div></div>;
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
      <Link to="/marketplace/catalog" className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700"><ArrowLeft className="h-3.5 w-3.5" /> All categories</Link>
      <div className="mt-6 flex flex-col gap-5 rounded-3xl bg-brand-800 p-8 text-white sm:flex-row sm:items-center">
        <span className="grid h-16 w-16 place-items-center rounded-2xl bg-white/10"><CatalogIcon name={category.icon} className="h-7 w-7" /></span>
        <div className="flex-1"><h1 className="font-display text-3xl font-bold">{category.display_name}</h1><p className="mt-2 max-w-2xl text-sm text-brand-100">{category.description}</p></div>
        <Badge tone={category.publication_available ? "green" : "amber"} className={category.publication_available ? "" : "border-amber-200 bg-amber-50 text-amber-700"}>{category.publication_available ? "Available" : "Expanding"}</Badge>
      </div>

      <div className="mt-10 grid gap-4 lg:grid-cols-3">
        <div className="surface p-5"><p className="text-xs font-bold uppercase tracking-wide text-ink-400">Regulatory classification</p><p className="mt-2 text-sm font-semibold text-ink-900">{category.regulatory_classification?.line_of_business || category.display_name}</p><p className="mt-1 text-[11px] text-ink-400">{category.regulatory_classification?.class || "General"}</p></div>
        <div className="surface p-5"><p className="text-xs font-bold uppercase tracking-wide text-ink-400">Supported structure</p><p className="mt-2 text-sm font-semibold text-ink-900">{category.supported_configuration?.coverage_model || "groups-items-packages"}</p><p className="mt-1 text-[11px] text-ink-400">{category.supported_configuration?.configuration_schema || "category configuration"}</p></div>
        <div className="surface p-5"><p className="text-xs font-bold uppercase tracking-wide text-ink-400">Published products</p><p className="mt-2 font-display text-2xl font-bold text-ink-950">{productRows.length}</p><p className="mt-1 text-[11px] text-ink-400">From authorised, verified insurers</p></div>
      </div>

      <div className="mt-10">
        <h2 className="font-display text-xl font-bold text-ink-950">Published products</h2>
        {productRows.length ? (
          <div className="mt-5 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {productRows.map((product) => (
              <div key={product.id} className="surface p-5">
                <div className="flex items-center justify-between"><Badge tone="green"><ShieldCheck className="mr-1 h-3 w-3" /> Published</Badge><span className="text-[10px] text-ink-400">v{product.version}</span></div>
                <p className="mt-4 font-display text-base font-bold text-ink-950">{product.name}</p>
                <p className="mt-1 text-[11px] text-ink-400">{product.insurer?.display_name}</p>
                <p className="mt-3 line-clamp-2 text-xs text-ink-500">{product.description || "Insurer-defined product definition."}</p>
                <Link to={`/marketplace/catalog/product/${product.id}`} className="mt-5 inline-flex items-center gap-1 text-xs font-bold text-brand-700">View definition <ArrowRight className="h-3.5 w-3.5" /></Link>
              </div>
            ))}
          </div>
        ) : (
          <div className="surface mt-5 p-10 text-center"><p className="text-sm font-bold text-ink-800">No published products in this category yet</p><p className="mt-1 text-xs text-ink-400">The category is expanding. Insurer definitions must complete verification, authorisation, review and publication first.</p></div>
        )}
      </div>
    </div>
  );
}
