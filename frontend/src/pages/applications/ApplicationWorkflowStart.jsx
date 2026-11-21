import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ClipboardList } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import api, { getErrorMessage, listData } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { useToast } from "../../context/ToastContext";
import { applicationBasePath } from "../../lib/applicationWorkflows";
import { formatCurrency, formatDate, titleize } from "../../lib/format";
import { Alert, Button, EmptyState, PageHeader, PageLoader, SectionTitle, Select, Textarea } from "../../components/ui";

export default function ApplicationWorkflowStart() {
  const { user } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [quotationId, setQuotationId] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");

  const quotations = useQuery({
    queryKey: ["dynamic-quotations", "quoted"],
    queryFn: async () => (await api.get("/dynamic-quotation/quotations/?status=quoted&page_size=100")).data,
  });
  const categories = useQuery({
    queryKey: ["application-workflow-categories"],
    queryFn: async () => (await api.get("/applications/categories/")).data,
  });

  const quotedRows = useMemo(() => listData(quotations.data).filter((row) => row.status === "quoted"), [quotations.data]);
  const options = quotedRows.map((row) => ({
    value: row.id,
    label: `${row.reference} · ${row.product_name || titleize(row.category_code)} · ${row.insurer_name || ""}`,
  }));
  const selected = quotedRows.find((row) => row.id === quotationId);
  const selectedSchema = (categories.data || []).find((item) => item.code === selected?.category_code);

  useEffect(() => {
    if (!quotationId && quotedRows.length) setQuotationId(quotedRows[0].id);
  }, [quotationId, quotedRows]);

  const create = useMutation({
    mutationFn: async ({ quotation, notes: applicantNotes }) =>
      (await api.post("/applications/create/", { quotation, notes: applicantNotes })).data,
    onSuccess: (workflow) => {
      queryClient.invalidateQueries({ queryKey: ["application-workflows"] });
      toast.push("Application created. Complete the category form to continue.", "success");
      navigate(`${applicationBasePath(user?.role)}/${workflow.id}`);
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  if (quotations.isLoading || categories.isLoading) return <PageLoader label="Loading quoted requests…" />;

  return (
    <div>
      <Link to={`${applicationBasePath(user?.role)}`} className="mb-4 inline-flex items-center gap-1.5 text-xs font-semibold text-ink-500 hover:text-ink-900">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to applications
      </Link>
      <PageHeader
        eyebrow="New shared application"
        title="Start an insurance application"
        description="Choose a quoted request, then complete the category-specific form and secure document workflow."
      />

      {error ? <div className="mb-5"><Alert>{error}</Alert></div> : null}
      {quotations.isError ? <div className="mb-5"><Alert>Could not load quoted requests.</Alert></div> : null}

      {quotedRows.length === 0 ? (
        <EmptyState
          icon={ClipboardList}
          title="No quoted requests available"
          description="Insurer quotes must be received before an application can be started."
          action={
            <Link to="/app/quotations">
              <Button variant="secondary">View dynamic quotations</Button>
            </Link>
          }
        />
      ) : (
        <form
          className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]"
          onSubmit={(event) => {
            event.preventDefault();
            setError("");
            if (!quotationId) {
              setError("Select a quoted request.");
              return;
            }
            create.mutate({ quotation: quotationId, notes });
          }}
        >
          <div className="surface space-y-6 p-6">
            <SectionTitle title="Quoted request" description="Only current quoted requests can become applications." />
            <Select
              label="Quotation"
              value={quotationId}
              onChange={(event) => setQuotationId(event.target.value)}
              options={options}
              placeholder="Select a quotation"
              required
            />
            {selected ? (
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-ink-400">Category</p>
                  <p className="mt-1 text-sm font-semibold text-ink-900">{titleize(selected.category_code)}</p>
                </div>
                <div>
                  <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-ink-400">Premium</p>
                  <p className="mt-1 text-sm font-semibold text-ink-900">
                    {formatCurrency(selected.premium?.final_premium, selected.premium?.currency || selected.currency)}
                  </p>
                </div>
                <div>
                  <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-ink-400">Insurer</p>
                  <p className="mt-1 text-sm font-semibold text-ink-900">{selected.insurer_name || "—"}</p>
                </div>
                <div>
                  <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-ink-400">Expires</p>
                  <p className="mt-1 text-sm font-semibold text-ink-900">{formatDate(selected.expires_at)}</p>
                </div>
              </div>
            ) : null}
            <Textarea
              label="Notes"
              hint="Optional context for the insurer. This does not issue a policy."
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              placeholder="Tell the insurer anything that will help review this application"
            />
            <div className="flex flex-wrap gap-2">
              <Button type="submit" variant="brand" loading={create.isPending}>
                Create application
              </Button>
              <Link to={`${applicationBasePath(user?.role)}`}>
                <Button type="button" variant="secondary">Cancel</Button>
              </Link>
            </div>
          </div>

          <aside className="surface h-fit p-6">
            <SectionTitle title="Category form" description={`Version ${selectedSchema?.version || "—"}`} />
            <p className="text-sm font-bold text-ink-900">{selectedSchema?.label || "Select a quotation"}</p>
            {(selectedSchema?.sections || []).map((section) => (
              <div key={section.key} className="mt-4 border-t border-ink-100 pt-4">
                <p className="text-xs font-bold text-ink-800">{section.label}</p>
                <p className="mt-1 text-[11px] text-ink-500">
                  {(section.fields || []).filter((field) => field.required).map((field) => field.label).join(", ") || "No required fields"}
                </p>
              </div>
            ))}
            <div className="mt-4 border-t border-ink-100 pt-4">
              <p className="text-xs font-bold text-ink-800">Secure documents</p>
              <p className="mt-1 text-[11px] leading-relaxed text-ink-500">
                Requirements are derived from the selected product, underwriting recommendations and the category structure. Documents stay behind authenticated endpoints.
              </p>
            </div>
          </aside>
        </form>
      )}
    </div>
  );
}
