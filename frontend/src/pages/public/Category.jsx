import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ArrowRight, BadgeCheck, CheckCircle2, Clock3, FileSearch, ShieldCheck } from "lucide-react";
import api from "../../api/client";
import { categoryMeta } from "../../lib/insurance";
import { Alert, Badge, Button, PageLoader } from "../../components/ui";
import { PublicProductCard } from "./Marketplace";

export default function PublicCategory() {
  const { slug } = useParams();
  const category = useQuery({
    queryKey: ["public-category", slug],
    queryFn: async () => (await api.get(`/public/categories/${slug}/`)).data,
  });

  if (category.isLoading) return <PageLoader label="Loading insurance line…" />;
  if (category.isError) return <div className="mx-auto max-w-3xl px-4 py-20"><Alert title="Insurance line not found">The requested category may have been renamed or is not published.</Alert></div>;

  const data = category.data;
  const meta = categoryMeta(data.slug);
  const Icon = meta.icon;
  const products = data.products || [];
  const insurers = data.insurers || [];
  const live = Boolean(data.is_live);

  return (
    <div>
      <section className="border-b border-ink-100 bg-white">
        <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
          <Link to="/marketplace" className="inline-flex items-center gap-1.5 text-xs font-bold text-ink-500 hover:text-ink-900"><ArrowLeft className="h-3.5 w-3.5" /> All insurance lines</Link>
          <div className="mt-6 flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between">
            <div className="flex items-start gap-4">
              <span className={`grid h-14 w-14 shrink-0 place-items-center rounded-2xl ${meta.tone}`}><Icon className="h-7 w-7" /></span>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="font-display text-3xl font-bold tracking-tight text-ink-950 sm:text-4xl">{data.name}</h1>
                  <Badge tone={live ? "green" : "amber"}>{live ? "Live" : data.status === "coming_soon" ? "Coming soon" : "Expanding"}</Badge>
                </div>
                <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-500">{data.tagline || data.description}</p>
              </div>
            </div>
            <div className="flex flex-wrap gap-3">
              {live && products.length > 0 && <Link to="/app/marketplace"><Button>Request a quotation <ArrowRight className="h-4 w-4" /></Button></Link>}
              {!live && <Link to="/register"><Button variant="secondary">Register interest <ArrowRight className="h-4 w-4" /></Button></Link>}
            </div>
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        {!live && (
          <Alert tone="info" title="This line is still expanding" className="mb-8">
            <span className="flex items-start gap-2"><Clock3 className="mt-0.5 h-4 w-4 shrink-0" /> We do not show simulated {data.name.toLowerCase()} products or prices. Register your interest and we will contact you when verified providers are publishing cover.</span>
          </Alert>
        )}

        <div className="grid gap-8 xl:grid-cols-[1fr_320px]">
          <div>
            <div className="flex items-end justify-between gap-4">
              <div><p className="eyebrow">Published cover</p><h2 className="mt-2 font-display text-2xl font-bold text-ink-950">{products.length} product{products.length === 1 ? "" : "s"}</h2></div>
              <p className="text-xs text-ink-400">Verified providers only</p>
            </div>
            {products.length ? (
              <div className="mt-6 grid gap-4 sm:grid-cols-2">{products.map((product) => <PublicProductCard key={product.id} product={product} />)}</div>
            ) : (
              <div className="surface mt-6 p-10 text-center">
                <FileSearch className="mx-auto h-9 w-9 text-ink-300" />
                <p className="mt-3 text-sm font-bold text-ink-800">No published products yet</p>
                <p className="mt-1 text-xs text-ink-400">Products appear only after a verified insurer completes platform review and publication.</p>
              </div>
            )}
          </div>

          <aside className="space-y-4">
            <div className="surface p-5">
              <div className="flex items-center gap-2"><BadgeCheck className="h-4 w-4 text-emerald-600" /><p className="text-sm font-bold text-ink-900">Verified insurers</p></div>
              <div className="mt-4 space-y-3">
                {insurers.length ? insurers.map((insurer) => (
                  <Link key={insurer.id} to={`/marketplace/insurer/${insurer.slug}`} className="block rounded-xl border border-ink-100 p-3 hover:border-brand-200">
                    <p className="text-xs font-bold text-ink-900">{insurer.display_name}</p>
                    <p className="mt-1 text-[10px] text-ink-400">{insurer.category_slug || data.slug} · Verified provider</p>
                  </Link>
                )) : <p className="text-xs text-ink-400">No insurers are currently published for this line.</p>}
              </div>
            </div>
            <div className="surface p-5">
              <div className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-brand-600" /><p className="text-sm font-bold text-ink-900">How verification works</p></div>
              <div className="mt-3 space-y-2.5 text-xs leading-relaxed text-ink-500">
                <p className="flex gap-2"><CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" /> Company and regulatory documents are reviewed.</p>
                <p className="flex gap-2"><CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" /> Each insurance class is separately authorised.</p>
                <p className="flex gap-2"><CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" /> Products need approval before publication.</p>
              </div>
            </div>
            <div className="rounded-2xl bg-ink-950 p-5 text-white">
              <p className="text-sm font-bold">Need help choosing?</p>
              <p className="mt-2 text-xs leading-relaxed text-white/55">Create an account to keep your policies, quotes and claims in one place.</p>
              <Link to="/register" className="mt-4 inline-flex"><Button size="sm" variant="accent">Create account</Button></Link>
            </div>
          </aside>
        </div>
      </div>
    </div>
  );
}
