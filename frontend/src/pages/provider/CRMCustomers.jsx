import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { UserRound } from "lucide-react";
import api, { listData } from "../../api/client";
import { formatDateTime } from "../../lib/format";
import { Alert, Input, PageLoader, StatusBadge } from "../../components/ui";

export default function CRMCustomers() {
  const [search, setSearch] = useState("");
  const customers = useQuery({
    queryKey: ["insurer-crm", "customers", search],
    queryFn: async () => (await api.get(`/insurer-crm/customers/?search=${encodeURIComponent(search)}`)).data,
  });

  if (customers.isLoading) return <PageLoader />;
  if (customers.isError) return <Alert title="Customers are unavailable">Please retry in a moment.</Alert>;
  const rows = listData(customers.data);

  return (
    <div>
      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow">Customer management</p>
          <h1 className="mt-2 font-display text-2xl font-bold text-ink-950">Customers</h1>
          <p className="mt-1 text-sm text-ink-500">Customers with real applications in your insurer workspace.</p>
        </div>
        <div className="w-full sm:w-72">
          <Input placeholder="Search by name, email or phone" value={search} onChange={(event) => setSearch(event.target.value)} />
        </div>
      </div>

      <div className="surface overflow-hidden">
        {rows.length ? (
          <div className="divide-y divide-ink-100">
            {rows.map((customer) => (
              <Link key={customer.id} to={`/provider/crm/work-queue?customer=${customer.id}`} className="flex flex-col gap-3 p-4 transition hover:bg-ink-50/60 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex items-center gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><UserRound className="h-5 w-5" /></span>
                  <div>
                    <p className="text-sm font-bold text-ink-900">{customer.full_name}</p>
                    <p className="text-xs text-ink-500">{customer.email}{customer.phone ? ` · ${customer.phone}` : ""}</p>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-4">
                  <p className="text-xs text-ink-500">{customer.applications} application{customer.applications === 1 ? "" : "s"}</p>
                  {customer.latest_application ? (
                    <div className="text-right">
                      <p className="text-xs font-bold text-ink-800">{customer.latest_application.application_number}</p>
                      <p className="text-[10px] text-ink-400">{formatDateTime(customer.latest_application.submitted_at)}</p>
                    </div>
                  ) : null}
                  {customer.latest_application && <StatusBadge status={customer.latest_application.status} />}
                </div>
              </Link>
            ))}
          </div>
        ) : (
          <div className="p-10 text-center">
            <UserRound className="mx-auto h-7 w-7 text-ink-300" />
            <p className="mt-3 text-sm font-semibold text-ink-800">No customers found.</p>
            <p className="mt-1 text-xs text-ink-500">Customer records appear here once an application reaches your insurer.</p>
          </div>
        )}
      </div>
    </div>
  );
}
