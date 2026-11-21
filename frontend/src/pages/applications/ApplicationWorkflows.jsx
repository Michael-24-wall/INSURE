import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ClipboardList, Plus } from "lucide-react";
import { Link } from "react-router-dom";
import api, { listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { formatDate, titleize } from "../../lib/format";
import { applicationBasePath } from "../../lib/applicationWorkflows";
import { Alert, Badge, Button, EmptyState, PageHeader, SearchInput, StatusBadge, Tabs } from "../../components/ui";
import { DataTable } from "../../components/DataTable";

function matchesSearch(row, term) {
  if (!term) return true;
  return [row.reference, row.category_code, row.category_profile_name, row.application?.product_name, row.application?.insurer_name, row.status]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()
    .includes(term);
}

export default function ApplicationWorkflows() {
  const { user } = useAuth();
  const [view, setView] = useState("workflows");
  const [status, setStatus] = useState("");
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");
  const basePath = applicationBasePath(user?.role);

  const statuses = useQuery({
    queryKey: ["application-workflow-statuses"],
    queryFn: async () => (await api.get("/applications/statuses/")).data,
  });
  const categories = useQuery({
    queryKey: ["application-workflow-categories"],
    queryFn: async () => (await api.get("/applications/categories/")).data,
  });

  const workflows = useQuery({
    queryKey: ["application-workflows", status, category],
    queryFn: async () => {
      const params = new URLSearchParams({ page_size: "100" });
      if (status) params.set("status", status);
      if (category) params.set("category_code", category);
      return (await api.get(`/applications/workflows/?${params.toString()}`)).data;
    },
    enabled: view === "workflows",
  });

  const legacy = useQuery({
    queryKey: ["legacy-motor-applications"],
    queryFn: async () => (await api.get("/applications/motor/?page_size=100")).data,
    enabled: view === "legacy",
  });

  const rows = listData(workflows.data).filter((row) => matchesSearch(row, search.toLowerCase()));
  const legacyRows = listData(legacy.data).filter((row) => {
    if (!search) return true;
    return [row.application_number, row.customer_email, row.insurer_name, row.product_name, row.vehicle_registration, row.status]
      .filter(Boolean)
      .join(" ")
      .toLowerCase()
      .includes(search.toLowerCase());
  });

  return (
    <div>
      <PageHeader
        eyebrow="Shared application portal"
        title="Insurance applications"
        description="Follow category-specific applications, secure documents, underwriting and issuance readiness across insurers."
        actions={
          user?.role === "customer" ? (
            <Link to={`${basePath}/new`}>
              <Button icon={Plus}>Start application</Button>
            </Link>
          ) : null
        }
      />

      <div className="mb-5 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <Tabs
          active={view}
          onChange={setView}
          tabs={[
            { value: "workflows", label: "Application workflows" },
            { value: "legacy", label: "Legacy motor applications" },
          ]}
        />
        <SearchInput
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search reference, insurer, product or category"
          className="w-full lg:w-80"
        />
      </div>

      {view === "workflows" ? (
        <>
          <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center">
            <Tabs
              active={status}
              onChange={setStatus}
              tabs={[
                { value: "", label: "All statuses" },
                ...(statuses.data?.statuses || []).map((value) => ({ value, label: titleize(value) })),
              ]}
            />
            <select
              aria-label="Filter by category"
              className="control lg:w-64"
              value={category}
              onChange={(event) => setCategory(event.target.value)}
            >
              <option value="">All categories</option>
              {(categories.data || []).map((item) => (
                <option key={item.code} value={item.code}>
                  {item.label}
                </option>
              ))}
            </select>
          </div>

          <DataTable
            loading={workflows.isLoading}
            error={workflows.isError}
            onRetry={workflows.refetch}
            rows={rows}
            caption="Shared insurance application workflows"
            columns={[
              {
                header: "Application",
                cell: (row) => (
                  <div>
                    <p className="text-xs font-bold text-ink-900">{row.reference}</p>
                    <p className="mt-0.5 text-[10px] text-ink-400">Created {formatDate(row.created_at)}</p>
                  </div>
                ),
              },
              {
                header: "Cover",
                cell: (row) => (
                  <div>
                    <p className="text-xs font-semibold text-ink-800">{row.application?.product_name || "Insurance product"}</p>
                    <p className="mt-0.5 text-[10px] text-ink-400">{row.category_profile_name || titleize(row.category_code)}</p>
                  </div>
                ),
              },
              {
                header: "Insurer",
                cell: (row) => <span className="text-xs font-semibold text-ink-800">{row.application?.insurer_name || "—"}</span>,
              },
              {
                header: "Status",
                cell: (row) => <StatusBadge status={row.status} />,
              },
              {
                header: "Issuance",
                cell: (row) => (
                  <span className={`text-xs font-semibold ${row.readiness?.ready ? "text-emerald-700" : "text-amber-700"}`}>
                    {row.readiness?.ready ? "Ready" : `${(row.readiness?.blockers || []).length} blockers`}
                  </span>
                ),
              },
              {
                header: "",
                className: "text-right",
                cell: (row) => (
                  <Link to={`${basePath}/${row.id}`} className="inline-flex items-center gap-1 text-xs font-bold text-brand-700 hover:underline">
                    Open <ArrowRight className="h-3 w-3" />
                  </Link>
                ),
              },
            ]}
            empty={
              <EmptyState
                icon={ClipboardList}
                title="No application workflows"
                description="Select a quoted request to start a shared application, or adjust the current filters."
              />
            }
          />
        </>
      ) : (
        <>
          {legacy.isError ? <div className="mb-4"><Alert>Could not load legacy motor applications.</Alert></div> : null}
          <DataTable
            loading={legacy.isLoading}
            error={legacy.isError}
            onRetry={legacy.refetch}
            rows={legacyRows}
            caption="Legacy motor applications"
            columns={[
              {
                header: "Application",
                cell: (row) => (
                  <div>
                    <p className="text-xs font-bold text-ink-900">{row.application_number}</p>
                    <p className="mt-0.5 text-[10px] text-ink-400">{formatDate(row.submitted_at)}</p>
                  </div>
                ),
              },
              { header: "Customer", cell: (row) => <span className="text-xs text-ink-700">{row.customer_email}</span> },
              { header: "Insurer", cell: (row) => <span className="text-xs font-semibold text-ink-800">{row.insurer_name}</span> },
              { header: "Vehicle", cell: (row) => <span className="text-xs text-ink-700">{row.vehicle_registration || "—"}</span> },
              { header: "Status", cell: (row) => <StatusBadge status={row.status} /> },
              { header: "Source", cell: () => <Badge>Legacy</Badge> },
            ]}
            empty={<EmptyState icon={ClipboardList} title="No legacy motor applications" description="Existing motor flows remain available here as read-only records." />}
          />
        </>
      )}
    </div>
  );
}
