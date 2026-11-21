import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { GitCompareArrows, ShieldCheck } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import api, { listData } from "../../api/client";
import { Badge, Button, EmptyState, PageHeader, PageLoader, StatusBadge } from "../../components/ui";
import { formatCurrency, formatDate, titleize } from "../../lib/format";

const COMPARE_KEY = "autoinssure.dynamic-quotation.compare";

export function readQuoteCompareIds() {
  try {
    const value = JSON.parse(localStorage.getItem(COMPARE_KEY) || "[]");
    return Array.isArray(value) ? value.slice(0, 6) : [];
  } catch {
    return [];
  }
}

export function writeQuoteCompareIds(ids) {
  const next = ids.slice(0, 6);
  localStorage.setItem(COMPARE_KEY, JSON.stringify(next));
  window.dispatchEvent(new CustomEvent("autoinssure:dynamic-quotation-compare", { detail: next }));
}

export function toggleQuoteCompareId(id) {
  const ids = readQuoteCompareIds();
  writeQuoteCompareIds(ids.includes(id) ? ids.filter((entry) => entry !== id) : [...ids, id].slice(-6));
}

export default function DynamicQuotationCompare() {
  const [searchParams, setSearchParams] = useSearchParams();
  const queryIds = (searchParams.get("ids") || "").split(",").filter(Boolean);
  const [ids, setIds] = useState(queryIds.length ? queryIds : readQuoteCompareIds());
  const query = useQuery({
    queryKey: ["dynamic-quotation-compare", ids.join(",")],
    enabled: ids.length > 0,
    queryFn: async () => (await api.post("/dynamic-quotation/quotations/compare/", { quotation_ids: ids.slice(0, 6) })).data,
  });
  const rows = listData(query.data);

  function remove(id) {
    const next = ids.filter((entry) => entry !== id);
    setIds(next);
    writeQuoteCompareIds(next);
    setSearchParams(next.length ? { ids: next.join(",") } : {});
  }

  function clear() {
    setIds([]);
    writeQuoteCompareIds([]);
    setSearchParams({});
  }

  return (
    <div>
      <PageHeader
        eyebrow="Dynamic quotations"
        title="Compare quotations"
        description="Compare insurer-issued outcomes for selected requests. Private configuration, answers and sensitive information are never included."
        actions={ids.length > 0 ? <Button variant="secondary" onClick={clear}>Clear selection</Button> : null}
      />

      {!ids.length ? (
        <EmptyState icon={GitCompareArrows} title="No quotations selected" description="Select quotations from your dynamic quotation list, then return here to compare them." action={<Link to="/app/quotations"><Button>Browse quotations</Button></Link>} />
      ) : query.isLoading ? (
        <PageLoader label="Loading comparison…" />
      ) : query.isError ? (
        <div className="surface p-6"><p className="text-sm font-semibold text-red-700">This comparison could not be loaded. The selected quotations may no longer be available.</p><Button className="mt-4" variant="secondary" onClick={clear}>Start again</Button></div>
      ) : rows.length ? (
        <div className="overflow-x-auto rounded-2xl border border-ink-100">
          <table className="w-full min-w-[820px] border-collapse text-sm">
            <caption className="sr-only">Dynamic quotation comparison</caption>
            <thead>
              <tr className="table-head">
                <th scope="col" className="px-4 py-3 text-left font-semibold">Insurer / product</th>
                <th scope="col" className="px-4 py-3 text-left font-semibold">Status</th>
                <th scope="col" className="px-4 py-3 text-left font-semibold">Final premium</th>
                <th scope="col" className="px-4 py-3 text-left font-semibold">Valid until</th>
                <th scope="col" className="px-4 py-3 text-left font-semibold">Outcome</th>
                <th scope="col" className="px-4 py-3 text-right font-semibold">Remove</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-100 bg-white">
              {rows.map((row) => (
                <tr key={row.id}>
                  <td className="px-4 py-3.5">
                    <p className="text-xs font-bold text-ink-900">{row.insurer_name}</p>
                    <p className="mt-0.5 text-[11px] text-ink-400">{row.product_name} · {row.reference}</p>
                  </td>
                  <td className="px-4 py-3.5"><StatusBadge status={row.status} /></td>
                  <td className="px-4 py-3.5">
                    {row.final_premium ? <span className="text-sm font-bold text-ink-900">{formatCurrency(row.final_premium, row.currency || "KES")}</span> : <span className="text-xs text-ink-400">Not issued</span>}
                  </td>
                  <td className="px-4 py-3.5 text-xs text-ink-500">{formatDate(row.expires_at)}</td>
                  <td className="px-4 py-3.5 text-xs text-ink-600">
                    <span className="flex items-center gap-1.5"><ShieldCheck className="h-3.5 w-3.5 text-brand-600" /> {row.message || titleize(row.status)}</span>
                  </td>
                  <td className="px-4 py-3.5 text-right"><button type="button" onClick={() => remove(row.id)} className="text-xs font-semibold text-red-600 hover:underline">Remove</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <EmptyState icon={GitCompareArrows} title="No quotations returned" description="The selected quotations may have been withdrawn or are no longer accessible." action={<Button variant="secondary" onClick={clear}>Clear selection</Button>} />
      )}

      {ids.length > 0 && <div className="mt-4 flex flex-wrap gap-2">{ids.map((id) => <Badge key={id} tone="blue">{id.slice(0, 8)}</Badge>)}</div>}
    </div>
  );
}
