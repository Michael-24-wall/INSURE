import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { FileSearch } from "lucide-react";
import { Link } from "react-router-dom";
import api, { getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { formatDate, titleize } from "../../lib/format";
import { Alert, Button, EmptyState, Input, PageHeader, StatusBadge, Tabs } from "../../components/ui";
import { DataTable } from "../../components/DataTable";

const STATUS_TABS = [
  { value: "", label: "All" },
  { value: "not_started", label: "Not started" },
  { value: "submitted", label: "Submitted" },
  { value: "initial_review", label: "Initial review" },
  { value: "underwriting_review", label: "Underwriting review" },
  { value: "referred", label: "Referred" },
  { value: "additional_information_required", label: "More information" },
  { value: "approved", label: "Approved" },
  { value: "approved_with_conditions", label: "Conditional" },
  { value: "declined", label: "Declined" },
];

function basePathFor(role) {
  if (role === "customer") return "/app/underwriting";
  if (role === "broker") return "/broker/underwriting";
  if (["admin", "super_admin"].includes(role)) return "/admin/underwriting";
  return "/provider/underwriting";
}

export default function UnderwritingQueue() {
  const { user } = useAuth();
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const basePath = basePathFor(user?.role);
  const isCustomer = user?.role === "customer";
  const isBroker = user?.role === "broker";
  const isAdmin = ["admin", "super_admin"].includes(user?.role);
  const isInsurer = !isCustomer && !isBroker;

  const query = useQuery({
    queryKey: ["underwriting-assessments", status],
    queryFn: async () => (await api.get(`/underwriting/assessments/?page_size=100${status ? `&status=${status}` : ""}`)).data,
  });

  const rows = useMemo(() => {
    const term = search.toLowerCase();
    return listData(query.data).filter((row) => !term || [
      row.reference,
      row.application_reference,
      row.product_name,
      row.insurer_name,
      row.category_code,
      row.status,
      row.decision,
    ].join(" ").toLowerCase().includes(term));
  }, [query.data, search]);

  return (
    <div>
      <PageHeader
        eyebrow={isCustomer ? "Your cover applications" : isBroker ? "Referred applications" : isAdmin ? "Platform oversight" : "Insurer workspace"}
        title={isCustomer ? "My underwriting" : isBroker ? "Broker underwriting" : isAdmin ? "Underwriting oversight" : "Underwriting queue"}
        description={isCustomer
          ? "Track the recorded underwriting review, respond to document requests and read safe decision summaries."
          : isBroker
            ? "Follow permitted referrals, supply requested documents and keep clients informed of safe outcomes."
            : isAdmin
              ? "Review underwriting activity across insurers with recorded recommendations, authority and decision history."
              : "Review category-specific underwriting cases with recorded recommendations, authority and decision history."}
      />

      {query.isError && <div className="mb-5"><Alert title="Underwriting cases unavailable">{getErrorMessage(query.error)}</Alert></div>}

      <div className="mb-5 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <Tabs active={status} onChange={setStatus} tabs={STATUS_TABS} />
        <Input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search reference, product or insurer" className="w-full lg:w-72" aria-label="Search underwriting cases" />
      </div>

      <DataTable
        loading={query.isLoading}
        error={query.isError}
        onRetry={query.refetch}
        rows={rows}
        columns={[
          {
            header: "Case",
            cell: (row) => (
              <div>
                <p className="text-xs font-bold text-ink-900">{row.reference}</p>
                <p className="mt-0.5 text-[10px] text-ink-400">Application {row.application_reference || "—"} · {formatDate(row.created_at)}</p>
              </div>
            ),
          },
          {
            header: "Cover",
            cell: (row) => (
              <div>
                <p className="text-xs font-semibold text-ink-800">{row.product_name}</p>
                <p className="mt-0.5 text-[10px] text-ink-400">{row.insurer_name} · {titleize(row.category_code)}</p>
              </div>
            ),
          },
          { header: "Status", cell: (row) => <StatusBadge status={row.status} /> },
          { header: "Decision", cell: (row) => <span className="text-xs text-ink-600">{row.decision ? titleize(row.decision) : "Pending"}</span> },
          {
            header: "Updated",
            cell: (row) => <span className="text-xs text-ink-500">{formatDate(row.updated_at)}</span>,
          },
          {
            header: "",
            className: "text-right",
            cell: (row) => (
              <div className="flex flex-wrap justify-end gap-2">
                <Link to={`${basePath}/${row.id}`} className="text-xs font-bold text-brand-600 hover:underline">Open case</Link>
                {isInsurer && row.status === "additional_information_required" && (
                  <Link to={`${basePath}/${row.id}`}><Button size="sm" variant="secondary">Review request</Button></Link>
                )}
              </div>
            ),
          },
        ]}
        empty={
          <EmptyState
            icon={FileSearch}
            title={isCustomer ? "No underwriting cases yet" : "Nothing in this queue"}
            description={isCustomer
              ? "Underwriting cases appear here after an insurer starts reviewing your application."
              : "Submitted applications will appear here when underwriting begins."}
          />
        }
        caption="Underwriting assessments"
      />
    </div>
  );
}
