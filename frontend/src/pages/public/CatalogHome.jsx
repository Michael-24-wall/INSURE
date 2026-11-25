import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, GitCompareArrows, ShieldCheck } from "lucide-react";
import { Link } from "react-router-dom";
import api, { listData } from "../../api/client";
import { catalogCategoryHref } from "../../lib/insurance";
import { Badge, Button, PageLoader } from "../../components/ui";
import { CatalogIcon } from "../../components/CatalogIcon";
import { readCompareIds, toggleCompareId, writeCompareIds } from "./catalogStore";

export default function CatalogHome() {
  const [compareIds, setCompareIds] = useState(readCompareIds());
  const categories = useQuery({
    queryKey: ["public-catalog-categories"],
    queryFn: async () => (await api.get("/catalog/public/categories/?page_size=100")).data,
  });
  const products = useQuery({
    queryKey: ["public-catalog-products"],
    queryFn: async () => (await api.get("/catalog/public/products/?page_size=200&ordering=name")).data,
  });

  if (categories.isLoading || products.isLoading) return <PageLoader label="Loading insurance catalogue…" />;

  const categoryRows = listData(categories.data);
  const productRows = listData(products.data);

  function toggle(id) {
    toggleCompareId(id);
    setCompareIds(readCompareIds());
  }

  return (
    <div className="bg-sand-50">
      <section className="bg-brand-800 px-4 py-16 text-white sm:px-6 lg:px-8">
        <div className="mx-auto max-w-7xl">
          <Badge className="border-white/20 bg-white/10 text-white">Multi-line insurance marketplace</Badge>
          <h1 className="mt-5 max-w-3xl font-display text-3xl font-bold tracking-tight sm:text-5xl">Explore cover across ten insurance categories.</h1>
          <p className="mt-5 max-w-2xl text-sm leading-relaxed text-brand-100 sm:text-base">Browse insurer-configured products across all ten lines. Availability depends on insurers publishing definitions and platform review; no prices or benefits are invented here.</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <a href="#categories"><Button variant="accent" icon={ArrowRight}>Browse categories</Button></a>
            <Link to="/marketplace/quotations"><Button variant="dark">Browse dynamic quotations</Button></Link>
          </div>
        </div>
      </section>

      <section id="categories" className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div><p className="eyebrow">Insurance lines</p><h2 className="mt-2 font-display text-2xl font-bold text-ink-950">Categories</h2></div>
          <p className="text-sm text-ink-500">{categoryRows.length} categories in the registry</p>
        </div>
        <div className="mt-7 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
          {categoryRows.map((category) => (
            <Link key={category.id} to={catalogCategoryHref(category.stable_code)} className="surface group p-5 transition hover:-translate-y-0.5 hover:shadow-soft">
              <span className="grid h-11 w-11 place-items-center rounded-xl bg-brand-50 text-brand-700"><CatalogIcon name={category.icon} /></span>
              <p className="mt-4 font-display text-sm font-bold text-ink-950">{category.display_name}</p>
              <p className="mt-2 line-clamp-2 text-[11px] leading-relaxed text-ink-500">{category.description}</p>
              <div className="mt-4 flex items-center justify-between"><Badge tone={category.publication_available ? "green" : "amber"}>{category.publication_available ? "Available" : "Awaiting configuration"}</Badge><ArrowRight className="h-4 w-4 text-ink-300 transition group-hover:text-brand-600" /></div>
            </Link>
          ))}
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-4 pb-20 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div><p className="eyebrow">Published definitions</p><h2 className="mt-2 font-display text-2xl font-bold text-ink-950">Live products</h2></div>
          <p className="text-sm text-ink-500">Only approved and published products appear here</p>
        </div>
        {productRows.length ? (
          <div className="mt-7 grid gap-4 lg:grid-cols-2 xl:grid-cols-3">
            {productRows.map((product) => (
              <div key={product.id} className="surface p-5">
                <div className="flex items-start justify-between gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><CatalogIcon name={product.category?.icon} /></span>
                  <Badge tone="green"><ShieldCheck className="mr-1 h-3 w-3" /> Published</Badge>
                </div>
                <p className="mt-4 font-display text-base font-bold text-ink-950">{product.name}</p>
                <p className="mt-1 text-[11px] text-ink-400">{product.category?.display_name} · {product.insurer?.display_name}</p>
                <p className="mt-3 line-clamp-2 text-xs leading-relaxed text-ink-500">{product.description || "Insurer-defined product definition."}</p>
                <div className="mt-4 flex flex-wrap gap-1.5">{(product.product_features || []).slice(0, 3).map((feature) => <Badge key={feature} tone="blue">{feature}</Badge>)}</div>
                <div className="mt-5 flex items-center justify-between border-t border-ink-100 pt-4">
                  <label className="flex items-center gap-2 text-[11px] font-semibold text-ink-600"><input type="checkbox" checked={compareIds.includes(product.id)} onChange={() => toggle(product.id)} aria-label={`Compare ${product.name}`} /> Compare</label>
                  <Link to={`/marketplace/catalog/product/${product.id}`} className="inline-flex items-center gap-1 text-xs font-bold text-brand-700 hover:text-brand-800">View definition <ArrowRight className="h-3.5 w-3.5" /></Link>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="surface mt-7 p-12 text-center"><GitCompareArrows className="mx-auto h-9 w-9 text-ink-300" /><p className="mt-3 text-sm font-bold text-ink-800">No published products yet</p><p className="mt-1 text-xs text-ink-400">Categories listed above accept insurer-configured products. Definitions appear here only after platform approval and publication.</p></div>
        )}
      </section>

      {compareIds.length > 0 && (
        <div className="fixed bottom-0 left-0 right-0 z-40 border-t border-ink-200 bg-white/95 p-4 backdrop-blur">
          <div className="mx-auto flex max-w-7xl flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm font-semibold text-ink-800">{compareIds.length} product{compareIds.length === 1 ? "" : "s"} selected for comparison</p>
            <div className="flex gap-2"><Button size="sm" variant="secondary" onClick={() => { writeCompareIds([]); setCompareIds([]); }}>Clear</Button><Link to="/marketplace/catalog/compare"><Button size="sm" variant="accent" icon={GitCompareArrows}>Compare products</Button></Link></div>
          </div>
        </div>
      )}
    </div>
  );
}
