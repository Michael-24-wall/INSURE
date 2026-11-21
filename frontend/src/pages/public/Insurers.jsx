import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowRight, BadgeCheck, Building2, ShieldCheck } from "lucide-react";
import api, { listData } from "../../api/client";
import { Alert, Badge, PageLoader } from "../../components/ui";

export default function PublicInsurers() {
  const query = useQuery({
    queryKey: ["public-insurers"],
    queryFn: async () => (await api.get("/public/insurers/?page_size=100")).data,
  });

  if (query.isLoading) return <PageLoader label="Loading verified insurers…" />;
  if (query.isError) return <div className="mx-auto max-w-3xl px-4 py-20"><Alert title="Insurer directory unavailable">Please check your connection and try again.</Alert></div>;

  const rows = listData(query.data);
  return (
    <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
      <div className="max-w-3xl">
        <p className="eyebrow">Verified provider directory</p>
        <h1 className="mt-3 font-display text-3xl font-bold tracking-tight text-ink-950 sm:text-4xl">Insurers with verified regulatory evidence.</h1>
        <p className="mt-4 text-sm leading-relaxed text-ink-500">Every insurer listed here has an active organisation, verified company documents, a valid regulatory licence and at least one approved insurance class. Platform verification is not a government endorsement.</p>
      </div>

      {rows.length ? (
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {rows.map((insurer) => (
            <Link key={insurer.id} to={`/marketplace/insurer/${insurer.slug}`} className="surface flex flex-col p-5 transition hover:-translate-y-0.5 hover:shadow-soft">
              <div className="flex items-start justify-between gap-3">
                <span className="grid h-11 w-11 place-items-center rounded-2xl bg-brand-50 text-brand-700"><Building2 className="h-5 w-5" /></span>
                <Badge tone="green"><BadgeCheck className="mr-1 h-3 w-3" /> Verified</Badge>
              </div>
              <p className="mt-4 font-display text-base font-bold text-ink-950">{insurer.display_name}</p>
              <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-ink-500">{insurer.description || "Licensed insurance provider."}</p>
              <div className="mt-4 flex flex-wrap gap-1.5">
                {(insurer.categories || []).slice(0, 3).map((category) => <span key={category.slug} className="rounded-full bg-ink-100 px-2 py-1 text-[10px] font-semibold text-ink-600">{category.name}</span>)}
              </div>
              <div className="mt-auto flex items-center justify-between pt-5 text-xs text-ink-400">
                <span>{insurer.product_count} published products</span>
                <span className="flex items-center gap-1 font-bold text-brand-700">Profile <ArrowRight className="h-3.5 w-3.5" /></span>
              </div>
            </Link>
          ))}
        </div>
      ) : (
        <div className="surface mt-10 p-12 text-center"><ShieldCheck className="mx-auto h-9 w-9 text-ink-300" /><p className="mt-3 text-sm font-bold text-ink-800">No verified insurers yet</p><p className="mt-1 text-xs text-ink-400">Insurers appear after regulatory evidence and company documents are verified.</p></div>
      )}
    </div>
  );
}
