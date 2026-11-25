import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  Building2,
  CheckCircle2,
  ClipboardList,
  FileSearch,
  FileText,
  LockKeyhole,
  RefreshCw,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import api, { listData } from "../../api/client";
import { CATEGORY_AVAILABILITY_LABEL } from "../../lib/constants";
import { formatCurrency } from "../../lib/format";
import {
  catalogCategoryCode,
  catalogCategoryHref,
  categoryMeta,
  formatWorkflowLabel,
  hasLifecycleWorkflow,
  lifecycleWorkflow,
  quotationCategoryHref,
} from "../../lib/insurance";
import { Alert, Badge, Button, PageLoader } from "../../components/ui";

function list(value) {
  return Array.isArray(value) ? value : [];
}

function WorkflowPanel({ workflow }) {
  if (!hasLifecycleWorkflow(workflow)) return null;
  return (
    <section className="surface p-6" aria-label="Category workflow information">
      <div className="flex items-center gap-2"><ClipboardList className="h-4 w-4 text-brand-700" /><h2 className="font-display text-base font-bold text-ink-950">How this line works</h2></div>
      <dl className="mt-4 grid gap-4 text-xs text-ink-600 sm:grid-cols-2">
        {workflow.renewalModes.length > 0 && <div><dt className="font-bold text-ink-800">Renewal mode</dt><dd className="mt-1">{workflow.renewalModes.map(formatWorkflowLabel).join(", ")}</dd></div>}
        {workflow.claimTypes.length > 0 && <div><dt className="font-bold text-ink-800">Claim types</dt><dd className="mt-1">{workflow.claimTypes.map(formatWorkflowLabel).join(", ")}</dd></div>}
        {workflow.requiredDocuments.length > 0 && <div><dt className="font-bold text-ink-800">Required documents</dt><dd className="mt-1">{workflow.requiredDocuments.map(formatWorkflowLabel).join(", ")}</dd></div>}
        <div><dt className="font-bold text-ink-800">Sensitive data</dt><dd className="mt-1">{workflow.sensitiveData ? "Explicit consent and restricted handling apply" : "Not indicated for this line"}</dd></div>
        {workflow.underwritingFocus && <div className="sm:col-span-2"><dt className="font-bold text-ink-800">Underwriting focus</dt><dd className="mt-1">{workflow.underwritingFocus}</dd></div>}
      </dl>
      {workflow.sensitiveData && <p className="mt-4 flex items-start gap-2 rounded-xl bg-violet-50 p-3 text-xs leading-relaxed text-violet-800"><LockKeyhole className="mt-0.5 h-4 w-4 shrink-0" /> Sensitive information is only submitted with the explicit consent captured in the insurer questionnaire.</p>}
    </section>
  );
}

function GenericCatalogProducts({ lineSlug, lineName }) {
  const products = useQuery({
    queryKey: ["public-catalog-products", "line", lineSlug],
    queryFn: async () => (await api.get(`/catalog/public/products/?page_size=6&category_profile__stable_code=${encodeURIComponent(catalogCategoryCode(lineSlug))}`)).data,
    enabled: Boolean(lineSlug),
  });
  const rows = products.isLoading || products.isError ? [] : listData(products.data).slice(0, 4);

  return (
    <section className="surface p-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><p className="eyebrow">Generic catalogue</p><h2 className="mt-2 font-display text-lg font-bold text-ink-950">Published {lineName} products</h2></div>
        <Link to={catalogCategoryHref(lineSlug)} className="inline-flex items-center gap-1 text-xs font-bold text-brand-700 hover:underline">View all products <ArrowRight className="h-3.5 w-3.5" /></Link>
      </div>
      {rows.length ? (
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          {rows.map((product) => (
            <div key={product.id} className="rounded-xl border border-ink-100 p-4">
              <p className="text-sm font-bold text-ink-900">{product.name}</p>
              <p className="mt-1 text-[11px] text-ink-400">{product.insurer?.display_name}</p>
              <div className="mt-3 flex flex-wrap gap-3">
                <Link to={`/marketplace/catalog/product/${product.id}`} className="inline-flex items-center gap-1 text-xs font-bold text-brand-700 hover:underline">View definition <ArrowRight className="h-3.5 w-3.5" /></Link>
                <Link to={`/marketplace/quotations/${product.id}`} className="inline-flex items-center gap-1 text-xs font-bold text-brand-700 hover:underline">Start quote <ArrowRight className="h-3.5 w-3.5" /></Link>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="mt-4 flex items-start gap-2 rounded-xl bg-ink-50 p-4 text-xs leading-relaxed text-ink-500"><FileSearch className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" /><span>No published generic products in this category yet. Browse the catalogue for newly published insurer definitions.</span></div>
      )}
    </section>
  );
}

export default function PublicProductDetail() {
  const { id } = useParams();
  const query = useQuery({
    queryKey: ["public-product", id],
    queryFn: async () => (await api.get(`/public/products/${id}/`)).data,
  });

  if (query.isLoading) return <PageLoader label="Loading product details…" />;
  if (query.isError) return <div className="mx-auto max-w-3xl px-4 py-20"><Alert title="Product unavailable">This product may have been withdrawn, suspended or is no longer published.</Alert></div>;

  const product = query.data;
  const meta = categoryMeta(product.line_slug);
  const Icon = meta.icon;
  const isMotor = product.line_slug === "motor";
  const canQuote = Boolean(product.quote_available);
  const workflow = lifecycleWorkflow(product);

  return (
    <div>
      <section className="border-b border-ink-100 bg-white">
        <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
          <Link to={`/marketplace/${product.line_slug}`} className="inline-flex items-center gap-1.5 text-xs font-bold text-ink-500 hover:text-ink-900"><ArrowLeft className="h-3.5 w-3.5" /> Back to {product.line_name}</Link>
          <div className="mt-6 flex flex-col gap-6 lg:flex-row lg:items-start lg:justify-between">
            <div className="flex items-start gap-4">
              <span className={`grid h-14 w-14 shrink-0 place-items-center rounded-2xl ${meta.tone}`}><Icon className="h-7 w-7" /></span>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="font-display text-3xl font-bold tracking-tight text-ink-950">{product.name}</h1>
                  {product.is_featured && <Badge tone="purple">Featured</Badge>}
                  <Badge tone={product.line_status === "live" ? "green" : "blue"}>{product.line_status === "live" ? "Live" : CATEGORY_AVAILABILITY_LABEL}</Badge>
                </div>
                <p className="mt-2 text-sm text-ink-500">{product.insurer_name} · {product.line_name}</p>
                <Link to={`/marketplace/insurer/${product.insurer_slug}`} className="mt-2 inline-flex items-center gap-1.5 text-xs font-bold text-brand-700 hover:underline"><Building2 className="h-3.5 w-3.5" /> View insurer profile</Link>
              </div>
            </div>
            <div className="rounded-2xl border border-ink-100 bg-ink-50/60 p-5 sm:min-w-64">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-ink-400">Pricing</p>
              <p className="mt-1 font-display text-xl font-bold text-ink-950">{product.pricing_mode === "request_quote" ? "Quotation required" : `From ${formatCurrency(product.minimum_premium)}`}</p>
              {isMotor && canQuote ? (
                <>
                  <Link to={`/app/marketplace?line=${product.line_slug}`} className="mt-4 block"><Button className="w-full">Request a quotation <ArrowRight className="h-4 w-4" /></Button></Link>
                  <Link to={quotationCategoryHref(product.line_slug)} className="mt-2 block"><Button variant="secondary" className="w-full">Browse generic quotations <ArrowRight className="h-4 w-4" /></Button></Link>
                </>
              ) : (
                <>
                  <Link to={catalogCategoryHref(product.line_slug)} className="mt-4 block"><Button className="w-full">Browse {product.line_name} products <ArrowRight className="h-4 w-4" /></Button></Link>
                  <Link to={quotationCategoryHref(product.line_slug)} className="mt-2 block"><Button variant="secondary" className="w-full">Start a generic quotation <ArrowRight className="h-4 w-4" /></Button></Link>
                </>
              )}
              <p className="mt-3 text-[10px] leading-relaxed text-ink-400">Final premium and acceptance depend on underwriting. No cover is purchased until a policy is issued and payment is confirmed.</p>
            </div>
          </div>
        </div>
      </section>

      <div className="mx-auto grid max-w-7xl gap-6 px-4 py-10 sm:px-6 lg:grid-cols-[1fr_320px] lg:px-8">
        <div className="space-y-6">
          <Alert tone="info" title={CATEGORY_AVAILABILITY_LABEL}>
            {isMotor && canQuote
              ? "Request a live quotation through the motor marketplace, or explore insurer-configured products and dynamic quotations for other lines."
              : `Explore ${product.line_name.toLowerCase()} products configured by verified insurers, then start a dynamic quotation. Premiums and acceptance are determined by the insurer.`}
          </Alert>
          <div className="surface p-6">
            <h2 className="font-display text-lg font-bold text-ink-950">About this cover</h2>
            <p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-ink-600">{product.description || "The insurer has not provided a full description yet."}</p>
            {product.eligibility && <><p className="mt-5 text-xs font-bold uppercase tracking-wide text-ink-400">Eligibility</p><p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-ink-600">{product.eligibility}</p></>}
          </div>

          <div className="grid gap-6 sm:grid-cols-2">
            <div className="surface p-6">
              <div className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-emerald-600" /><h2 className="font-display text-base font-bold text-ink-950">What is covered</h2></div>
              {list(product.benefits).length ? <ul className="mt-4 space-y-2.5 text-sm text-ink-600">{list(product.benefits).map((item) => <li key={item} className="flex gap-2"><CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" /> {item}</li>)}</ul> : <p className="mt-3 text-xs text-ink-400">Benefits are confirmed in the policy schedule and wording.</p>}
            </div>
            <div className="surface p-6">
              <div className="flex items-center gap-2"><XCircle className="h-4 w-4 text-red-500" /><h2 className="font-display text-base font-bold text-ink-950">Not covered</h2></div>
              {list(product.exclusions).length ? <ul className="mt-4 space-y-2.5 text-sm text-ink-600">{list(product.exclusions).map((item) => <li key={item} className="flex gap-2"><XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-500" /> {item}</li>)}</ul> : <p className="mt-3 text-xs text-ink-400">Standard exclusions apply. Review the policy wording before purchase.</p>}
            </div>
          </div>

          {product.terms && <div className="surface p-6"><div className="flex items-center gap-2"><FileText className="h-4 w-4 text-brand-700" /><h2 className="font-display text-base font-bold text-ink-950">Terms</h2></div><p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-ink-600">{product.terms}</p></div>}

          <WorkflowPanel workflow={workflow} />
          <GenericCatalogProducts lineSlug={product.line_slug} lineName={product.line_name} />
        </div>

        <aside className="space-y-4">
          <div className="surface p-5">
            <div className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-brand-600" /><p className="text-sm font-bold text-ink-900">Provider verification</p></div>
            <div className="mt-4 space-y-3 text-xs text-ink-500">
              <p className="flex gap-2"><BadgeCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" /> Licence and company evidence reviewed by the platform.</p>
              <p className="flex gap-2"><BadgeCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" /> Authorised for {product.line_name}.</p>
              <p className="flex gap-2"><BadgeCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" /> Product approved before publication.</p>
            </div>
            <p className="mt-4 rounded-xl bg-ink-50 p-3 text-[10px] leading-relaxed text-ink-400">Platform verification is not a government endorsement. Insurance is issued by the licensed insurer named on the policy.</p>
          </div>
          {list(product.documents_required).length > 0 && <div className="surface p-5"><p className="text-sm font-bold text-ink-900">Documents you may need</p><ul className="mt-3 space-y-2 text-xs text-ink-500">{list(product.documents_required).map((item) => <li key={item}>• {item}</li>)}</ul></div>}
          <div className="surface p-5">
            <p className="flex items-center gap-2 text-sm font-bold text-ink-900"><RefreshCw className="h-4 w-4 text-brand-600" /> Renewals and claims</p>
            <p className="mt-2 text-xs leading-relaxed text-ink-500">Renewal handling, claim categories, supporting documents and sensitive-data requirements are shown in the workflow information when the insurer publishes them.</p>
          </div>
        </aside>
      </div>
    </div>
  );
}
