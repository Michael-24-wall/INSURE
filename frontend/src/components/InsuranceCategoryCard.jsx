import { ArrowRight, ArrowUpRight } from "lucide-react";
import { Link } from "react-router-dom";
import { categoryMeta, categoryStatusMeta } from "../lib/insurance";
import { Badge, cn } from "./ui";

export default function InsuranceCategoryCard({ category, selected = false, onClick, to, compact = false }) {
  const meta = categoryMeta(category.slug);
  const status = categoryStatusMeta(category.status);
  const Icon = meta.icon;
  const content = (
    <>
      <div className="flex items-start justify-between gap-3">
        <span className={cn("grid h-10 w-10 shrink-0 place-items-center rounded-xl", meta.tone)}>
          <Icon className="h-5 w-5" />
        </span>
        <Badge tone={status.tone}>{status.label}</Badge>
      </div>
      <div className="mt-4">
        <p className="text-sm font-bold text-ink-950">{category.name}</p>
        <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-ink-500">{category.tagline}</p>
      </div>
      <div className="mt-4 flex items-center justify-between gap-3 border-t border-ink-100 pt-3">
        <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-ink-400">
          {category.is_live
            ? `${category.insurer_count || 0} ${category.insurer_count === 1 ? "provider" : "providers"} · ${category.product_count || 0} ${category.product_count === 1 ? "product" : "products"}`
            : "Register your interest"}
        </span>
        {onClick ? (
          <ArrowRight className="h-3.5 w-3.5 text-brand-700" />
        ) : (
          <ArrowUpRight className="h-3.5 w-3.5 text-brand-700" />
        )}
      </div>
    </>
  );

  const classes = cn(
    "group block w-full rounded-2xl border bg-white p-4 text-left shadow-sm transition",
    selected
      ? "border-brand-400 ring-2 ring-brand-500/10"
      : "border-ink-100 hover:-translate-y-0.5 hover:border-brand-200 hover:shadow-soft",
    compact ? "p-3.5" : ""
  );

  if (onClick) {
    return (
      <button type="button" onClick={onClick} aria-pressed={selected} className={classes}>
        {content}
      </button>
    );
  }

  return (
    <Link to={to || `/app/marketplace?line=${category.slug}`} className={classes}>
      {content}
    </Link>
  );
}
