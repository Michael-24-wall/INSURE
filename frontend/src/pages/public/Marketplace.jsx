import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { ArrowRight, BadgeCheck, Building2, CheckCircle2, Search, ShieldCheck, Store, Tag } from "lucide-react";
import api, { listData } from "../../api/client";
import { formatCurrency } from "../../lib/format";
import { catalogCategoryCode, categoryMeta, categoryStatusMeta } from "../../lib/insurance";
import { Alert, Badge, Button, PageLoader, SectionTitle } from "../../components/ui";

export function PublicProductCard({ product }) {
  const meta = categoryMeta(product.line_slug);
  const status = categoryStatusMeta(product.line_status);
  const Icon = meta.icon;
  return (
    <Link to={`/marketplace/product/${product.id}`} className="surface flex h-full flex-col p-5 transition hover:-translate-y-0.5 hover:shadow-soft">
      <div className="flex items-start justify-between gap-3">
        <span className={`grid h-10 w-10 place-items-center rounded-xl ${meta.tone}`}><Icon className="h-5 w-5" /></span>
        <div className="flex flex-wrap justify-end gap-1.5">
          {product.is_featured && <Badge tone="purple">Featured</Badge>}
          <Badge tone={status.tone}>{status.label}</Badge>
        </div>
      </div>
      <p className="mt-4 font-display text-base font-bold text-ink-950">{product.name}</p>
      <p className="mt-1 text-xs text-ink-400">{product.insurer_name} · {product.line_name}</p>
      <p className="mt-3 line-clamp-2 text-xs leading-relaxed text-ink-500">{product.description || "Contact the insurer for full cover details."}</p>
      <div className="mt-auto flex items-end justify-between gap-3 pt-5">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-wide text-ink-400">{product.pricing_mode === "request_quote" ? "Pricing" : "From"}</p>
          <p className="mt-1 text-sm font-bold text-ink-900">{product.pricing_mode === "request_quote" ? "Quotation required" : formatCurrency(product.minimum_premium)}</p>
        </div>
        <span className="flex items-center gap-1 text-xs font-bold text-brand-700">View cover <ArrowRight className="h-3.5 w-3.5" /></span>
      </div>
    </Link>
  );
}

export default function PublicMarketplace() {
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState(params.get("search") || "");
  const [term, setTerm] = useState(params.get("search") || "");

  const summary = useQuery({
    queryKey: ["public-marketplace-summary"],
    queryFn: async () => (await api.get("/public/marketplace/summary/")).data,
  });
  const catalog = useQuery({
    queryKey: ["public-catalog-categories"],
    queryFn: async () => (await api.get("/catalog/public/categories/?page_size=100")).data,
  });
  const results = useQuery({
    queryKey: ["public-products", term],
    queryFn: async () => (await api.get(`/public/products/?page_size=24${term ? `&search=${encodeURIComponent(term)}` : ""}`)).data,
    enabled: Boolean(term),
  });

  const categories = summary.data?.categories || [];
  const featured = summary.data?.featured_products || [];
  const insurers = summary.data?.insurers || [];
  const deals = summary.data?.deals || [];
  const stats = summary.data?.stats;
  const catalogRows = listData(catalog.data);
  const publishableLines = catalogRows.filter((entry) => entry.active !== false && entry.publication_available !== false).length;
  const searchRows = useMemo(() => listData(results.data), [results.data]);

  function submit(event) {
    event.preventDefault();
    const value = search.trim();
    setTerm(value);
    setParams(value ? { search: value } : {});
  }

  if (summary.isLoading) return <PageLoader label="Loading the marketplace…" />;
  if (summary.isError) {
    return <div className="mx-auto max-w-3xl px-4 py-20"><Alert title="The marketplace is unavailable">Please check your connection and try again. No quote or policy records were changed.</Alert></div>;
  }

  return (
    <div>
      <section className="relative overflow-hidden bg-ink-950 text-white">
        <div className="landing-grid absolute inset-0 opacity-25" />
        <div className="absolute -right-24 -top-24 h-96 w-96 rounded-full bg-brand-500/25 blur-[100px]" />
        <div className="relative mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8 lg:py-24">
          <p className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1.5 text-[11px] font-bold uppercase tracking-[0.14em] text-brand-200">
            <ShieldCheck className="h-3.5 w-3.5" /> Verified provider marketplace
          </p>
          <h1 className="mt-6 max-w-4xl font-display text-4xl font-bold leading-tight tracking-[-0.03em] sm:text-5xl lg:text-6xl">
            Find the right cover from insurers you can verify.
          </h1>
          <p className="mt-5 max-w-2xl text-base leading-relaxed text-white/60">
            Explore published products and insurer-configured cover across all ten lines. Availability depends on insurers publishing definitions and platform review.
          </p>
          <form onSubmit={submit} className="mt-8 flex max-w-2xl flex-col gap-2 sm:flex-row">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-400" />
              <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search products, insurers or cover" className="control h-12 border-0 pl-11 text-ink-950" aria-label="Search the marketplace" />
            </div>
            <Button type="submit" variant="accent" size="lg" className="shrink-0">Search marketplace</Button>
          </form>
          <div className="mt-7 flex flex-wrap gap-x-6 gap-y-2 text-xs text-white/55">
            <span className="flex items-center gap-1.5"><CheckCircle2 className="h-4 w-4 text-lime-300" /> {stats?.published_products || 0} published products</span>
            <span className="flex items-center gap-1.5"><BadgeCheck className="h-4 w-4 text-lime-300" /> {stats?.verified_insurers || 0} verified insurers</span>
            <span className="flex items-center gap-1.5"><Store className="h-4 w-4 text-lime-300" /> {catalogRows.length ? publishableLines : (stats?.categories || 0)} insurance lines mapped</span>
          </div>
        </div>
      </section>

      {term ? (
        <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
          <SectionTitle title={`Results for “${term}”`} description={`${searchRows.length} published product${searchRows.length === 1 ? "" : "s"} matched your search.`} action={<Button variant="secondary" size="sm" onClick={() => { setTerm(""); setSearch(""); setParams({}); }}>Clear search</Button>} />
          {results.isLoading ? <PageLoader label="Searching published products…" /> : searchRows.length ? (
            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{searchRows.map((product) => <PublicProductCard key={product.id} product={product} />)}</div>
          ) : <Alert tone="info" className="mt-6">No published products matched. Try a different term or browse an insurance line below.</Alert>}
        </section>
      ) : null}

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <SectionTitle title="Browse by insurance line" description="All ten lines accept insurer-configured products. Availability depends on insurers publishing and platform review." />
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {categories.map((category) => {
            const meta = categoryMeta(category.slug);
            const Icon = meta.icon;
            const profile = catalogRows.find((entry) => entry.stable_code === catalogCategoryCode(category.slug) || entry.stable_code === category.slug || entry.category_slug === category.slug);
            const publishable = profile ? profile.publication_available : true;
            return (
              <Link key={category.id} to={`/marketplace/${category.slug}`} className={`group rounded-3xl border p-5 transition hover:-translate-y-0.5 hover:shadow-soft ${publishable ? "border-brand-200 bg-brand-50/60" : "border-ink-100 bg-white"}`}>
                <div className="flex items-start justify-between gap-2">
                  <span className={`grid h-10 w-10 place-items-center rounded-2xl ${meta.tone}`}><Icon className="h-5 w-5" /></span>
                  <Badge tone={publishable ? "blue" : "amber"}>{publishable ? "Available" : "Awaiting configuration"}</Badge>
                </div>
                <h3 className="mt-5 font-display text-base font-bold text-ink-950">{category.name}</h3>
                <p className="mt-2 line-clamp-3 text-xs leading-relaxed text-ink-500">{category.tagline || category.description}</p>
                <div className="mt-4 flex items-center justify-between text-[11px] text-ink-400">
                  <span>{category.product_count} products · {category.insurer_count} insurers</span>
                  <ArrowRight className="h-3.5 w-3.5 transition group-hover:translate-x-0.5" />
                </div>
              </Link>
            );
          })}
        </div>
      </section>

      {deals.length > 0 && (
        <section className="border-y border-ink-100 bg-white">
          <div className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
            <SectionTitle title="Active provider offers" description="Approved promotions from verified insurers. Always review the policy terms before buying." />
            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {deals.map((deal) => (
                <div key={deal.id} className="rounded-3xl border border-accent-200 bg-accent-50/60 p-5">
                  <span className="grid h-9 w-9 place-items-center rounded-xl bg-accent-500 text-white"><Tag className="h-4 w-4" /></span>
                  <p className="mt-4 font-display text-base font-bold text-ink-950">{deal.title}</p>
                  <p className="mt-1 text-xs text-ink-500">{deal.insurer_name} · {deal.product_name}</p>
                  <p className="mt-3 text-sm font-bold text-accent-700">{deal.discount_type === "percentage" ? `${Number(deal.discount_value)}% off` : `${formatCurrency(deal.discount_value)} off`}</p>
                  <p className="mt-1 text-[11px] text-ink-400">Ends {new Date(deal.ends_at).toLocaleDateString()}</p>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}

      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <SectionTitle title="Featured cover" description="Published products from verified providers across the ten insurance lines." action={<Link to="/marketplace/insurers" className="text-sm font-bold text-brand-700 hover:underline">View all insurers</Link>} />
        {featured.length ? (
          <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{featured.map((product) => <PublicProductCard key={product.id} product={product} />)}</div>
        ) : (
          <div className="surface mt-8 p-10 text-center">
            <Store className="mx-auto h-9 w-9 text-ink-300" />
            <p className="mt-3 text-sm font-bold text-ink-800">No products published yet</p>
            <p className="mt-1 text-xs text-ink-400">Verified insurers will appear here once their products complete review.</p>
          </div>
        )}
      </section>

      <section className="border-t border-ink-100 bg-white">
        <div className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
          <SectionTitle title="Learn from broker publishers" description="Educational content and announcements from broker publishers. Information is public and never a binding quote." action={<Link to="/marketplace/brokers" className="text-sm font-bold text-brand-700 hover:underline">Broker directory</Link>} />
          <div className="mt-8 grid gap-4 sm:grid-cols-3">
            <Link to="/marketplace/brokers" className="rounded-3xl border border-ink-100 bg-ink-50/50 p-5 transition hover:border-brand-200 hover:bg-white"><p className="text-sm font-bold text-ink-900">Broker directory</p><p className="mt-2 text-xs leading-relaxed text-ink-500">Find broker publishers and view their public content profiles.</p></Link>
            <Link to="/marketplace/learn" className="rounded-3xl border border-ink-100 bg-ink-50/50 p-5 transition hover:border-brand-200 hover:bg-white"><p className="text-sm font-bold text-ink-900">Educational content</p><p className="mt-2 text-xs leading-relaxed text-ink-500">Read guides and educational posts published by brokers.</p></Link>
            <Link to="/marketplace/announcements" className="rounded-3xl border border-ink-100 bg-ink-50/50 p-5 transition hover:border-brand-200 hover:bg-white"><p className="text-sm font-bold text-ink-900">Announcements</p><p className="mt-2 text-xs leading-relaxed text-ink-500">See public announcements and updates from broker publishers.</p></Link>
          </div>
        </div>
      </section>

      {insurers.length > 0 && (
        <section className="border-t border-ink-100 bg-sand-50">
          <div className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
            <SectionTitle title="Verified insurers" description="Organisations with verified regulatory evidence, active licences and approved insurance classes." />
            <div className="mt-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {insurers.map((insurer) => (
                <Link key={insurer.id} to={`/marketplace/insurer/${insurer.slug}`} className="rounded-2xl border border-ink-100 bg-white p-4 transition hover:border-brand-200">
                  <div className="flex items-center gap-3">
                    <span className="grid h-10 w-10 place-items-center rounded-xl bg-ink-50 text-brand-700 shadow-sm"><Building2 className="h-5 w-5" /></span>
                    <div className="min-w-0"><p className="truncate text-sm font-bold text-ink-900">{insurer.display_name}</p><p className="text-[11px] text-ink-400">{insurer.product_count} products</p></div>
                  </div>
                </Link>
              ))}
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
