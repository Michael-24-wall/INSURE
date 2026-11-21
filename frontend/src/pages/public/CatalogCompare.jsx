import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { ArrowLeft, GitCompareArrows, ShieldCheck, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import api, { getErrorMessage } from "../../api/client";
import { Alert, Badge, Button, PageHeader, PageLoader } from "../../components/ui";
import { CatalogIcon } from "../../components/CatalogIcon";
import { readCompareIds, writeCompareIds } from "./catalogStore";

export default function CatalogCompare() {
  const [ids] = useState(readCompareIds());
  const compare = useMutation({
    mutationFn: async () => (await api.post("/catalog/public/products/compare/", { ids })).data,
  });

  useEffect(() => {
    if (ids.length && compare.isIdle) compare.mutate();
  }, [ids.length, compare]);

  if (!ids.length) {
    return <div className="mx-auto max-w-4xl px-4 py-16"><PageHeader eyebrow="Product comparison" title="No products selected" description="Choose up to four published product definitions from the catalogue to compare side by side." actions={<Link to="/marketplace/catalog"><Button icon={GitCompareArrows}>Browse catalogue</Button></Link>} /></div>;
  }

  if (compare.isLoading) return <PageLoader label="Comparing published definitions…" />;
  const products = compare.data || [];

  return (
    <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
      <PageHeader
        eyebrow="Product comparison"
        title="Compare published definitions"
        description="Coverage structures differ by insurance category. Only real published product data is shown."
        actions={<><Button variant="secondary" icon={Trash2} onClick={() => writeCompareIds([])}>Clear selection</Button><Link to="/marketplace/catalog"><Button variant="secondary" icon={ArrowLeft}>Catalogue</Button></Link></>}
      />
      {compare.isError && <Alert>{getErrorMessage(compare.error)}</Alert>}
      <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-4">
        {products.map((product) => (
          <div key={product.id} className="surface flex flex-col p-5">
            <div className="flex items-start justify-between"><span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><CatalogIcon name={product.category?.icon} /></span><Badge tone="green"><ShieldCheck className="mr-1 h-3 w-3" /> Published</Badge></div>
            <p className="mt-4 font-display text-base font-bold text-ink-950">{product.name}</p>
            <p className="mt-1 text-[11px] text-ink-400">{product.category?.display_name} · {product.insurer?.display_name}</p>
            <p className="mt-3 text-xs leading-relaxed text-ink-500">{product.description || "Insurer-defined product definition."}</p>
            <div className="mt-5 space-y-3 border-t border-ink-100 pt-4 text-xs">
              <div><p className="text-[10px] font-bold uppercase tracking-wide text-ink-400">Version</p><p className="mt-1 font-semibold text-ink-800">v{product.version}</p></div>
              <div><p className="text-[10px] font-bold uppercase tracking-wide text-ink-400">Coverage items</p><p className="mt-1 font-semibold text-ink-800">{(product.coverage_items || []).length}</p></div>
              <div><p className="text-[10px] font-bold uppercase tracking-wide text-ink-400">Packages</p><p className="mt-1 font-semibold text-ink-800">{(product.coverage_packages || []).length}</p></div>
              <div><p className="text-[10px] font-bold uppercase tracking-wide text-ink-400">Features</p><div className="mt-1 flex flex-wrap gap-1">{(product.product_features || []).map((feature) => <Badge key={feature} tone="blue">{feature}</Badge>)}</div></div>
            </div>
            <Link to={`/marketplace/catalog/product/${product.id}`} className="mt-5 text-xs font-bold text-brand-700">View full definition</Link>
          </div>
        ))}
      </div>
    </div>
  );
}
