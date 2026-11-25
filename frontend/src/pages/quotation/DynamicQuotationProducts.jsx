import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, FileSearch, ShieldCheck } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import api, { listData } from "../../api/client";
import { Badge, Button, EmptyState, PageLoader, SearchInput, Select } from "../../components/ui";
import { titleize } from "../../lib/format";
import { catalogCategoryCode } from "../../lib/insurance";

export default function DynamicQuotationProducts() {
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState("");
  const categoryParam = params.get("category") || "";
  const category = categoryParam ? catalogCategoryCode(categoryParam) : "";
  const products = useQuery({
    queryKey: ["dynamic-quotation-public-products"],
    queryFn: async () => (await api.get("/dynamic-quotation/public/products/?page_size=200&ordering=name")).data,
  });
  const categories = useQuery({
    queryKey: ["public-catalog-categories"],
    queryFn: async () => (await api.get("/catalog/public/categories/?page_size=100")).data,
  });

  useEffect(() => {
    if (!categoryParam || categoryParam === category) return;
    const next = new URLSearchParams(params);
    next.set("category", category);
    setParams(next, { replace: true });
  }, [category, categoryParam, params, setParams]);

  if (products.isLoading) return <PageLoader label="Loading dynamic quotation products…" />;

  const rows = listData(products.data);
  const categoryOptions = listData(categories.data)
    .filter((profile) => profile.active !== false && profile.publication_available !== false)
    .map((profile) => ({ value: profile.stable_code, label: profile.display_name || titleize(profile.stable_code) }));
  const knownCodes = new Set(categoryOptions.map((option) => option.value));
  rows.forEach((product) => {
    const code = catalogCategoryCode(product.category_code);
    if (code && !knownCodes.has(code)) {
      knownCodes.add(code);
      categoryOptions.push({ value: code, label: titleize(code) });
    }
  });
  const term = search.toLowerCase();
  const visible = rows.filter((product) => {
    if (category && catalogCategoryCode(product.category_code) !== category) return false;
    if (!term) return true;
    return [product.name, product.code, product.insurer_name, product.description].join(" ").toLowerCase().includes(term);
  });

  function changeCategory(value) {
    const next = new URLSearchParams(params);
    if (value) next.set("category", value);
    else next.delete("category");
    setParams(next, { replace: true });
  }

  function clearFilters() {
    setSearch("");
    const next = new URLSearchParams(params);
    next.delete("category");
    setParams(next, { replace: true });
  }

  return (
    <div className="min-h-screen bg-ink-50">
      <section className="bg-brand-800 px-4 py-16 text-white sm:px-6 lg:px-8">
        <div className="mx-auto max-w-7xl">
          <Badge className="border-white/20 bg-white/10 text-white">Backend-driven quotations</Badge>
          <h1 className="mt-5 max-w-3xl font-display text-3xl font-bold tracking-tight sm:text-5xl">Answer an insurer questionnaire and request a real quotation.</h1>
          <p className="mt-5 max-w-2xl text-sm leading-relaxed text-brand-100 sm:text-base">Questions, eligibility and pricing come from approved insurer configurations. Availability depends on insurers publishing definitions and platform review; no premium is invented in the browser.</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <a href="#products"><Button variant="accent" icon={ArrowRight}>Browse products</Button></a>
            <Link to="/marketplace/catalog"><Button variant="dark">View all insurance lines</Button></Link>
          </div>
        </div>
      </section>

      <section id="products" className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="eyebrow">Dynamic quotation marketplace</p>
            <h2 className="mt-2 font-display text-2xl font-bold text-ink-950">Available products</h2>
          </div>
          <p className="text-sm text-ink-500">{visible.length} of {rows.length} products</p>
        </div>

        <div className="surface mb-6 grid gap-3 p-4 sm:grid-cols-[1fr_240px]">
          <SearchInput value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search product or insurer" aria-label="Search dynamic quotation products" />
          <Select value={category} onChange={(event) => changeCategory(event.target.value)} aria-label="Filter by category" placeholder="All categories" options={categoryOptions} />
        </div>

        {visible.length ? (
          <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3">
            {visible.map((product) => (
              <div key={product.id} className="surface flex flex-col p-5 transition hover:-translate-y-0.5 hover:shadow-soft">
                <div className="flex items-start justify-between gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-600"><FileSearch className="h-5 w-5" /></span>
                  <Badge tone="green"><ShieldCheck className="mr-1 h-3 w-3" /> Published</Badge>
                </div>
                <p className="mt-4 font-display text-base font-bold text-ink-950">{product.name}</p>
                <p className="mt-1 text-[11px] text-ink-400">{product.code} · v{product.version} · {titleize(product.category_code)}</p>
                <p className="mt-3 line-clamp-2 text-xs leading-relaxed text-ink-500">{product.description || "Insurer-defined product definition."}</p>
                <p className="mt-3 text-xs font-semibold text-ink-700">{product.insurer_name}</p>
                <div className="mt-3 flex flex-wrap gap-1.5">{(product.product_features || []).slice(0, 3).map((feature) => <Badge key={feature} tone="blue">{feature}</Badge>)}</div>
                <div className="mt-5 flex items-center justify-between border-t border-ink-100 pt-4">
                  <span className="text-[11px] capitalize text-ink-400">{product.target_customer_type || "all"}</span>
                  <Link to={`/marketplace/quotations/${product.id}`} className="inline-flex items-center gap-1 text-xs font-bold text-brand-600 hover:text-brand-700">Start quote <ArrowRight className="h-3.5 w-3.5" /></Link>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState icon={FileSearch} title="No matching products" description="Try another search or category. Only approved and published definitions appear here; availability depends on insurer publication and platform review." action={<Button variant="secondary" onClick={clearFilters}>Clear filters</Button>} />
        )}
      </section>
    </div>
  );
}
