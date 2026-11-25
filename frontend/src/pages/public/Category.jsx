import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ArrowRight, BadgeCheck, CheckCircle2, ClipboardList, FileSearch, ShieldCheck } from "lucide-react";
import api, { listData } from "../../api/client";
import { CATEGORY_AVAILABILITY_LABEL } from "../../lib/constants";
import { catalogCategoryCode, catalogCategoryHref, categoryMeta, formatWorkflowLabel, lifecycleWorkflow, quotationCategoryHref } from "../../lib/insurance";
import { Alert, Badge, Button, PageLoader } from "../../components/ui";
import { PublicProductCard } from "./Marketplace";

export default function PublicCategory() {
  const { slug } = useParams();
  const code = catalogCategoryCode(slug);
  const catalog = useQuery({
    queryKey: ["public-catalog-categories"],
    queryFn: async () => (await api.get("/catalog/public/categories/?page_size=100")).data,
  });
  const profile = listData(catalog.data).find((entry) => entry.stable_code === code || entry.stable_code === slug || entry.category_slug === slug);
  const legacySlug = profile?.category_slug || slug;
  const category = useQuery({
    queryKey: ["public-category", legacySlug],
    queryFn: async () => (await api.get(`/public/categories/${legacySlug}/`)).data,
  });
  const genericProducts = useQuery({
    queryKey: ["public-catalog-products", code],
    queryFn: async () => (await api.get(`/catalog/public/products/?page_size=200&ordering=name&category_profile__stable_code=${encodeURIComponent(code)}`)).data,
    enabled: Boolean(code),
  });

  if (catalog.isLoading || category.isLoading || genericProducts.isLoading) return <PageLoader label="Loading insurance line…" />;
  if (category.isError && !profile) return <div className="mx-auto max-w-3xl px-4 py-20"><Alert title="Insurance line not found">The requested category may have been renamed or is not published.</Alert></div>;

  const data = category.data || { name: profile?.display_name || slug, description: profile?.description || "", products: [], insurers: [] };
  const meta = categoryMeta(legacySlug);
  const Icon = meta.icon;
  const products = data.products || [];
  const insurers = data.insurers || [];
  const catalogRows = listData(genericProducts.data);
  const workflow = profile ? lifecycleWorkflow(profile) : null;
  const publishable = profile ? profile.publication_available : true;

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
                  <Badge tone={publishable ? "green" : "blue"}>{publishable ? "Available" : CATEGORY_AVAILABILITY_LABEL}</Badge>
                </div>
                <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-500">{data.tagline || data.description}</p>
              </div>
            </div>
            <div className="flex flex-wrap gap-3">
              {publishable && <Link to={quotationCategoryHref(legacySlug)}><Button icon={ArrowRight}>Browse dynamic quotations</Button></Link>}
              {publishable && <Link to={catalogCategoryHref(legacySlug)}><Button variant="secondary">Browse catalog products</Button></Link>}
            </div>
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <Alert tone="info" title={CATEGORY_AVAILABILITY_LABEL} className="mb-8">
          Availability depends on verified insurers publishing products and platform review. Questions, eligibility and final pricing come from insurer configurations.
        </Alert>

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
                <p className="mt-3 text-sm font-bold text-ink-800">No legacy products published yet</p>
                <p className="mt-1 text-xs text-ink-400">Insurer-configured products for this line are listed below when published.</p>
              </div>
            )}

            <div className="mt-10">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div><p className="eyebrow">Generic catalogue</p><h2 className="mt-2 font-display text-xl font-bold text-ink-950">Insurer-configured products</h2></div>
                <Link to={catalogCategoryHref(legacySlug)} className="inline-flex items-center gap-1 text-xs font-bold text-brand-700 hover:underline">View all products <ArrowRight className="h-3.5 w-3.5" /></Link>
              </div>
              {catalogRows.length ? (
                <div className="mt-5 grid gap-4 sm:grid-cols-2">
                  {catalogRows.map((product) => (
                    <div key={product.id} className="surface p-5">
                      <p className="font-display text-sm font-bold text-ink-950">{product.name}</p>
                      <p className="mt-1 text-[11px] text-ink-400">{product.insurer?.display_name}</p>
                      <div className="mt-4 flex flex-wrap gap-3">
                        <Link to={`/marketplace/catalog/product/${product.id}`} className="inline-flex items-center gap-1 text-xs font-bold text-brand-700 hover:underline">View definition <ArrowRight className="h-3.5 w-3.5" /></Link>
                        <Link to={`/marketplace/quotations/${product.id}`} className="inline-flex items-center gap-1 text-xs font-bold text-brand-700 hover:underline">Start quote <ArrowRight className="h-3.5 w-3.5" /></Link>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="surface mt-5 p-6 text-xs leading-relaxed text-ink-500">No published generic products in this line yet. Availability depends on insurer publication and platform review.</div>
              )}
            </div>
          </div>

          <aside className="space-y-4">
            <div className="surface p-5">
              <div className="flex items-center gap-2"><BadgeCheck className="h-4 w-4 text-emerald-600" /><p className="text-sm font-bold text-ink-900">Verified insurers</p></div>
              <div className="mt-4 space-y-3">
                {insurers.length ? insurers.map((insurer) => (
                  <Link key={insurer.id} to={`/marketplace/insurer/${insurer.slug}`} className="block rounded-xl border border-ink-100 p-3 hover:border-brand-200">
                    <p className="text-xs font-bold text-ink-900">{insurer.display_name}</p>
                    <p className="mt-1 text-[10px] text-ink-400">{insurer.category_slug || legacySlug} · Verified provider</p>
                  </Link>
                )) : <p className="text-xs text-ink-400">No insurers are currently published for this line.</p>}
              </div>
            </div>
            {workflow?.available && (
              <div className="surface p-5">
                <div className="flex items-center gap-2"><ClipboardList className="h-4 w-4 text-brand-600" /><p className="text-sm font-bold text-ink-900">Category workflow</p></div>
                <div className="mt-3 space-y-2 text-xs leading-relaxed text-ink-500">
                  {workflow.renewalModes.length > 0 && <p><span className="font-bold text-ink-800">Renewal: </span>{workflow.renewalModes.map(formatWorkflowLabel).join(", ")}</p>}
                  {workflow.claimTypes.length > 0 && <p><span className="font-bold text-ink-800">Claims: </span>{workflow.claimTypes.map(formatWorkflowLabel).join(", ")}</p>}
                  {workflow.requiredDocuments.length > 0 && <p><span className="font-bold text-ink-800">Documents: </span>{workflow.requiredDocuments.map(formatWorkflowLabel).join(", ")}</p>}
                  {workflow.underwritingFocus && <p><span className="font-bold text-ink-800">Focus: </span>{workflow.underwritingFocus}</p>}
                </div>
              </div>
            )}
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
