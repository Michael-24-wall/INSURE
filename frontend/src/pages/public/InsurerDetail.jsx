import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, BadgeCheck, Building2, ExternalLink, MapPin, ShieldCheck } from "lucide-react";
import api from "../../api/client";
import { formatDate } from "../../lib/format";
import { Alert, Badge, PageLoader } from "../../components/ui";
import { PublicProductCard } from "./Marketplace";

export default function PublicInsurerDetail() {
  const { slug } = useParams();
  const query = useQuery({
    queryKey: ["public-insurer", slug],
    queryFn: async () => (await api.get(`/public/insurers/${slug}/`)).data,
  });

  if (query.isLoading) return <PageLoader label="Loading insurer profile…" />;
  if (query.isError) return <div className="mx-auto max-w-3xl px-4 py-20"><Alert title="Insurer not found">This insurer may be suspended, expired or no longer published.</Alert></div>;

  const insurer = query.data;
  const products = insurer.products || [];
  const deals = insurer.deals || [];

  return (
    <div>
      <section className="border-b border-ink-100 bg-white">
        <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
          <Link to="/marketplace/insurers" className="inline-flex items-center gap-1.5 text-xs font-bold text-ink-500 hover:text-ink-900"><ArrowLeft className="h-3.5 w-3.5" /> Verified insurers</Link>
          <div className="mt-6 flex flex-col gap-6 sm:flex-row sm:items-start sm:justify-between">
            <div className="flex items-start gap-4">
              <span className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-brand-50 text-brand-700"><Building2 className="h-7 w-7" /></span>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="font-display text-3xl font-bold tracking-tight text-ink-950">{insurer.display_name}</h1>
                  <Badge tone="green"><BadgeCheck className="mr-1 h-3 w-3" /> Verified provider</Badge>
                </div>
                <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-500">{insurer.description || "Licensed insurance provider on INSURECONNECT."}</p>
                <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-xs text-ink-400">
                  {insurer.county && <span className="flex items-center gap-1.5"><MapPin className="h-3.5 w-3.5" /> {insurer.county}{insurer.country ? `, ${insurer.country}` : ""}</span>}
                  {insurer.website && <a href={insurer.website} target="_blank" rel="noreferrer" className="flex items-center gap-1.5 font-semibold text-brand-700 hover:underline">Website <ExternalLink className="h-3 w-3" /></a>}
                  {insurer.verified_at && <span>Verified {formatDate(insurer.verified_at)}</span>}
                </div>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3 sm:min-w-64">
              <div className="rounded-2xl border border-ink-100 bg-ink-50/60 p-4"><p className="font-display text-2xl font-bold text-ink-950">{products.length}</p><p className="mt-1 text-[10px] uppercase tracking-wide text-ink-400">Published products</p></div>
              <div className="rounded-2xl border border-ink-100 bg-ink-50/60 p-4"><p className="font-display text-2xl font-bold text-ink-950">{Number(insurer.rating).toFixed(1)}</p><p className="mt-1 text-[10px] uppercase tracking-wide text-ink-400">Platform rating</p></div>
            </div>
          </div>
        </div>
      </section>

      <div className="mx-auto grid max-w-7xl gap-8 px-4 py-10 sm:px-6 lg:grid-cols-[1fr_300px] lg:px-8">
        <div>
          <div className="flex items-end justify-between gap-4"><div><p className="eyebrow">Product catalogue</p><h2 className="mt-2 font-display text-2xl font-bold text-ink-950">Published cover</h2></div></div>
          {products.length ? <div className="mt-6 grid gap-4 sm:grid-cols-2">{products.map((product) => <PublicProductCard key={product.id} product={product} />)}</div> : <div className="surface mt-6 p-10 text-center"><ShieldCheck className="mx-auto h-8 w-8 text-ink-300" /><p className="mt-3 text-sm font-bold text-ink-800">No published products</p><p className="mt-1 text-xs text-ink-400">This insurer has no products available for public discovery right now.</p></div>}
          {deals.length > 0 && <div className="mt-8"><h2 className="font-display text-xl font-bold text-ink-950">Active offers</h2><div className="mt-4 space-y-3">{deals.map((deal) => <div key={deal.id} className="rounded-2xl border border-accent-200 bg-accent-50/60 p-4"><p className="text-sm font-bold text-ink-900">{deal.title}</p><p className="mt-1 text-xs text-ink-500">{deal.product_name} · ends {formatDate(deal.ends_at)}</p></div>)}</div></div>}
        </div>
        <aside className="space-y-4">
          <div className="surface p-5">
            <div className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-emerald-600" /><p className="text-sm font-bold text-ink-900">Licensed classes</p></div>
            <div className="mt-4 space-y-2">
              {(insurer.categories || []).length ? insurer.categories.map((category) => <div key={category.slug} className="flex items-center justify-between rounded-xl bg-ink-50 px-3 py-2.5"><span className="text-xs font-semibold text-ink-700">{category.name}</span><Badge tone="green">Authorised</Badge></div>) : <p className="text-xs text-ink-400">No approved classes are currently public.</p>}
            </div>
          </div>
          <div className="surface p-5">
            <p className="text-sm font-bold text-ink-900">Verification</p>
            <p className="mt-3 text-xs leading-relaxed text-ink-500">The insurer&apos;s company registration, regulatory licence, representative identity and selected insurance classes were reviewed by platform administrators.</p>
            <p className="mt-3 rounded-xl bg-ink-50 p-3 text-[10px] leading-relaxed text-ink-400">Platform verification is not a government endorsement. Confirm licence details with the relevant regulator.</p>
          </div>
        </aside>
      </div>
    </div>
  );
}
