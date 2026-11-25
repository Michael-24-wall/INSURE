import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  Bell,
  CheckCircle2,
  ClipboardList,
  Compass,
  FileSearch,
  Gauge,
  LockKeyhole,
  ShieldCheck,
  Store,
  Zap,
} from "lucide-react";
import api, { getErrorMessage, listData } from "../../api/client";
import { formatCurrency, formatDate } from "../../lib/format";
import { CATEGORY_AVAILABILITY_LABEL, PRODUCT_CATEGORIES } from "../../lib/constants";
import {
  catalogCategoryCode,
  catalogCategoryHref,
  categoryMeta,
  categoryStatusMeta,
  formatWorkflowLabel,
  hasLifecycleWorkflow,
  lifecycleWorkflow,
  quotationCategoryHref,
} from "../../lib/insurance";
import { SplashBanner } from "../../components/Hero";
import { Alert, Badge, Button, cn, Input, PageLoader, SectionTitle, Select, Textarea } from "../../components/ui";

function inDays(days) {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return date.toISOString().slice(0, 10);
}

function WorkflowSummary({ workflow }) {
  if (!hasLifecycleWorkflow(workflow)) return null;
  return (
    <div className="surface p-5" aria-label="Category workflow information">
      <div className="flex items-center gap-2"><ClipboardList className="h-4 w-4 text-brand-600" /><p className="text-sm font-bold text-ink-900">How this line works</p></div>
      <dl className="mt-3 space-y-2.5 text-xs text-ink-600">
        {workflow.renewalModes.length > 0 && <div><dt className="font-bold text-ink-800">Renewal mode</dt><dd className="mt-0.5">{workflow.renewalModes.map(formatWorkflowLabel).join(", ")}</dd></div>}
        {workflow.claimTypes.length > 0 && <div><dt className="font-bold text-ink-800">Claim types</dt><dd className="mt-0.5">{workflow.claimTypes.map(formatWorkflowLabel).join(", ")}</dd></div>}
        {workflow.requiredDocuments.length > 0 && <div><dt className="font-bold text-ink-800">Required documents</dt><dd className="mt-0.5">{workflow.requiredDocuments.map(formatWorkflowLabel).join(", ")}</dd></div>}
        <div><dt className="font-bold text-ink-800">Sensitive data</dt><dd className="mt-0.5">{workflow.sensitiveData ? "Explicit consent and restricted handling apply" : "Not indicated for this line"}</dd></div>
        {workflow.underwritingFocus && <div><dt className="font-bold text-ink-800">Underwriting focus</dt><dd className="mt-0.5">{workflow.underwritingFocus}</dd></div>}
      </dl>
      {workflow.sensitiveData && <p className="mt-3 flex items-start gap-2 rounded-xl bg-violet-50 p-3 text-[11px] leading-relaxed text-violet-800"><LockKeyhole className="mt-0.5 h-3.5 w-3.5 shrink-0" /> Sensitive information is submitted only with explicit consent in the insurer questionnaire.</p>}
    </div>
  );
}

export default function Marketplace() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [vehicleId, setVehicleId] = useState(params.get("vehicle") || "");
  const [line, setLine] = useState(params.get("line") || "motor");
  const [coverageType, setCoverageType] = useState("comprehensive");
  const [sumInsured, setSumInsured] = useState("");
  const [startDate, setStartDate] = useState(inDays(1));
  const [notes, setNotes] = useState("");
  const [interestDetail, setInterestDetail] = useState("");
  const [interestMessage, setInterestMessage] = useState("");
  const [error, setError] = useState("");

  const categories = useQuery({
    queryKey: ["insurance-categories"],
    queryFn: async () => (await api.get("/insurance-categories/?page_size=50")).data,
  });
  const interests = useQuery({
    queryKey: ["category-interests"],
    queryFn: async () => (await api.get("/category-interests/?page_size=100")).data,
  });
  const vehicles = useQuery({
    queryKey: ["vehicles", "marketplace"],
    queryFn: async () => (await api.get("/vehicles/?page_size=100")).data,
  });
  const products = useQuery({
    queryKey: ["products", "marketplace"],
    queryFn: async () => (await api.get("/products/?page_size=100&is_active=true")).data,
  });
  const catalogCategories = useQuery({
    queryKey: ["public-catalog-categories"],
    queryFn: async () => (await api.get("/catalog/public/categories/?page_size=100")).data,
  });
  const catalogProducts = useQuery({
    queryKey: ["public-catalog-products", "line", line],
    queryFn: async () => (await api.get(`/catalog/public/products/?page_size=6&category_profile__stable_code=${encodeURIComponent(catalogCategoryCode(line))}`)).data,
    enabled: Boolean(line),
  });

  const categoryRows = useMemo(() => listData(categories.data), [categories.data]);
  const interestRows = useMemo(() => listData(interests.data), [interests.data]);
  const vehicleRows = listData(vehicles.data);
  const productRows = listData(products.data);
  const catalogCategoryRows = useMemo(() => listData(catalogCategories.data), [catalogCategories.data]);
  const catalogProfile = catalogCategoryRows.find((item) => item.stable_code === catalogCategoryCode(line));
  const workflow = lifecycleWorkflow(catalogProfile);
  const catalogProductRows = catalogProducts.isLoading || catalogProducts.isError ? [] : listData(catalogProducts.data).slice(0, 3);

  const selectedCategory = categoryRows.find((item) => item.slug === line) || categoryRows[0];
  const selectedMeta = categoryMeta(selectedCategory?.slug);
  const selectedStatus = categoryStatusMeta(selectedCategory?.status);
  const isLive = Boolean(selectedCategory?.is_live);
  const SelectedIcon = selectedMeta.icon;
  const selectedVehicle = vehicleRows.find((vehicle) => String(vehicle.id) === String(vehicleId));
  const existingInterest = interestRows.find((item) => item.category_slug === selectedCategory?.slug);

  useEffect(() => {
    if (selectedVehicle && !sumInsured) setSumInsured(selectedVehicle.estimated_value);
  }, [selectedVehicle, sumInsured]);

  useEffect(() => {
    setInterestDetail("");
    setInterestMessage("");
    setError("");
  }, [line]);

  function chooseLine(slug) {
    setLine(slug);
    setParams((current) => {
      const next = new URLSearchParams(current);
      next.set("line", slug);
      return next;
    });
  }

  const createRequest = useMutation({
    mutationFn: async () => (await api.post("/quotation-requests/", {
      vehicle: vehicleId,
      coverage_type: coverageType,
      sum_insured: Number(sumInsured),
      desired_start_date: startDate,
      notes,
    })).data,
    onSuccess: (data) => navigate(`/app/quotes/${data.id}`),
    onError: (err) => setError(getErrorMessage(err)),
  });

  const createInterest = useMutation({
    mutationFn: async () => (await api.post("/category-interests/", {
      category: selectedCategory.id,
      details: interestDetail ? { [selectedMeta.promptKey]: interestDetail } : {},
      message: interestMessage,
    })).data,
    onSuccess: () => {
      setInterestDetail("");
      setInterestMessage("");
      queryClient.invalidateQueries({ queryKey: ["category-interests"] });
    },
    onError: (err) => setError(getErrorMessage(err)),
  });

  function submitQuote(event) {
    event.preventDefault();
    setError("");
    if (!vehicleId) {
      setError("Choose a vehicle first.");
      return;
    }
    createRequest.mutate();
  }

  function submitInterest(event) {
    event.preventDefault();
    setError("");
    if (!interestDetail && !interestMessage.trim()) {
      setError("Tell us a little about the cover you need.");
      return;
    }
    createInterest.mutate();
  }

  if (categories.isLoading) return <PageLoader label="Loading the insurance marketplace…" />;
  if (categories.isError || !selectedCategory) {
    return (
      <div className="surface p-5">
        <Alert title="We couldn't load the insurance marketplace.">
          Please check your connection and try again. No quote or policy records were changed.
        </Alert>
      </div>
    );
  }

  const matchingProducts = productRows.filter((product) => product.category === coverageType);
  const liveInsurerCount = new Set(matchingProducts.map((product) => product.insurer)).size;

  return (
    <div>
      <SplashBanner
        image="/images/hero-marketplace.svg"
        alt="Connected insurance marketplace"
        eyebrow="Insurance marketplace"
        title="One marketplace. Every kind of protection."
        text="Explore published products and insurer-configured quotations across all ten lines. Motor also keeps its existing vehicle quote journey."
        className="mb-6 rounded-3xl"
      />

      <div className="surface mb-6 p-5 sm:p-6">
        <SectionTitle
          title="Browse insurance lines"
          description="Choose a line to view published products, start a dynamic quotation or register optional interest where available."
          action={<span className="text-xs font-semibold text-ink-400">{categoryRows.length} categories</span>}
        />
        <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5" aria-label="Insurance lines">
          {categoryRows.map((category) => {
            const meta = categoryMeta(category.slug);
            const Icon = meta.icon;
            const status = categoryStatusMeta(category.status);
            const selected = category.slug === selectedCategory.slug;
            return (
              <div key={category.id} className={cn("flex flex-col overflow-hidden rounded-2xl border bg-white shadow-sm transition", selected ? "border-brand-400 ring-2 ring-brand-500/10" : "border-ink-100 hover:-translate-y-0.5 hover:border-brand-200 hover:shadow-soft")}>
                <button type="button" onClick={() => chooseLine(category.slug)} aria-pressed={selected} className="flex flex-1 flex-col p-4 text-left focus:outline-none focus-visible:ring-4 focus-visible:ring-brand-500/20">
                  <div className="flex items-start justify-between gap-2">
                    <span className={cn("grid h-10 w-10 shrink-0 place-items-center rounded-xl", meta.tone)}><Icon className="h-5 w-5" /></span>
                    <Badge tone={status.tone}>{status.label}</Badge>
                  </div>
                  <p className="mt-4 text-sm font-bold text-ink-950">{category.name}</p>
                  <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-ink-500">{category.tagline}</p>
                </button>
                <div className="border-t border-ink-100 bg-ink-50/40 px-4 py-3">
                  <Link to={catalogCategoryHref(category.slug)} className="inline-flex items-center gap-1 text-xs font-bold text-brand-700 hover:underline">Browse {category.name} products <ArrowRight className="h-3.5 w-3.5" /></Link>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      <div className="grid gap-6 xl:grid-cols-[1.15fr_0.85fr]">
        <div className="surface p-6 sm:p-7">
          <div className="flex flex-col gap-3 border-b border-ink-100 pb-5 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-3">
              <span className={`grid h-11 w-11 place-items-center rounded-2xl ${selectedMeta.tone}`}>
                <SelectedIcon className="h-5 w-5" />
              </span>
              <div>
                <h2 className="font-display text-lg font-bold text-ink-950">{selectedCategory.name}</h2>
                <p className="text-xs text-ink-400">{selectedCategory.tagline}</p>
              </div>
            </div>
            <span className={`inline-flex items-center gap-1.5 self-start rounded-full border px-3 py-1 text-[11px] font-bold ${
              isLive ? "border-emerald-200 bg-emerald-50 text-emerald-700" : "border-sky-200 bg-sky-50 text-sky-700"
            }`}>
              {isLive ? <CheckCircle2 className="h-3.5 w-3.5" /> : <Compass className="h-3.5 w-3.5" />}
              {selectedStatus.label}
            </span>
          </div>

          <div className="mt-6 flex flex-wrap gap-3">
            <Link to={catalogCategoryHref(line)}><Button variant="brand">Browse {selectedCategory.name} products <ArrowRight className="h-4 w-4" /></Button></Link>
            <Link to={quotationCategoryHref(line)}><Button variant="secondary">Start a generic quotation <ArrowRight className="h-4 w-4" /></Button></Link>
          </div>

          <div className="mt-8 rounded-2xl border border-ink-100 bg-ink-50/40 p-5">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div><p className="eyebrow">Generic catalogue</p><h3 className="mt-2 font-display text-base font-bold text-ink-950">Published {selectedCategory.name} products</h3></div>
              <Link to={catalogCategoryHref(line)} className="inline-flex items-center gap-1 text-xs font-bold text-brand-700 hover:underline">View all <ArrowRight className="h-3.5 w-3.5" /></Link>
            </div>
            {catalogProductRows.length ? (
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                {catalogProductRows.map((product) => (
                  <div key={product.id} className="rounded-xl border border-ink-100 bg-white p-4">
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
              <p className="mt-3 flex items-start gap-2 text-xs leading-relaxed text-ink-500"><FileSearch className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" /> No published generic products in this line yet. Browse the catalogue to see definitions as insurers publish them.</p>
            )}
          </div>

          <div className="mt-8 border-t border-ink-100 pt-6">
            {isLive ? (
              <form onSubmit={submitQuote} className="mt-2">
                <div className="flex items-center gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><Store className="h-5 w-5" /></span>
                  <div>
                    <h3 className="font-display text-base font-bold text-ink-950">Request live motor quotations</h3>
                    <p className="text-xs text-ink-400">Products from verified insurers. No obligation to buy.</p>
                  </div>
                </div>

                <div className="mt-6 space-y-5">
                  {error && <Alert>{error}</Alert>}
                  {!vehicleRows.length && !vehicles.isLoading && (
                    <Alert tone="warning">
                      Add a vehicle to your garage before requesting a motor quotation. <Link to="/app/vehicles" className="font-bold underline">Add a vehicle</Link>
                    </Alert>
                  )}
                  <Select
                    label="Vehicle"
                    required
                    placeholder="Select your vehicle"
                    value={vehicleId}
                    onChange={(event) => { setVehicleId(event.target.value); setSumInsured(""); }}
                    options={vehicleRows.map((vehicle) => ({ value: vehicle.id, label: `${vehicle.registration_number} · ${vehicle.make} ${vehicle.model} (${vehicle.manufacturing_year})` }))}
                  />
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Select
                      label="Cover type"
                      required
                      value={coverageType}
                      onChange={(event) => setCoverageType(event.target.value)}
                      options={PRODUCT_CATEGORIES}
                    />
                    <Input label="Sum insured (KES)" type="number" min="1" required value={sumInsured} onChange={(event) => setSumInsured(event.target.value)} hint={selectedVehicle ? `Vehicle estimate: ${formatCurrency(selectedVehicle.estimated_value)}` : "Usually the vehicle's market value"} />
                    <Input label="Cover start date" type="date" required min={inDays(0)} value={startDate} onChange={(event) => setStartDate(event.target.value)} />
                    <div className="flex items-end">
                      <div className="flex w-full items-center gap-2 rounded-xl border border-ink-100 bg-ink-50/60 px-3.5 py-3 text-xs text-ink-500">
                        <Zap className="h-4 w-4 text-amber-500" /> Quotes typically arrive within minutes
                      </div>
                    </div>
                  </div>
                  <Textarea label="Anything else?" value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Optional: preferred excess, specific benefits or questions for insurers." />
                  <Button type="submit" size="lg" className="w-full" loading={createRequest.isPending} disabled={!vehicleRows.length}>Request quotations <ArrowRight className="h-4 w-4" /></Button>
                </div>
              </form>
            ) : (
              <div>
                <div className="flex items-center gap-3">
                  <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-50 text-brand-700"><Bell className="h-5 w-5" /></span>
                  <div>
                    <h3 className="font-display text-base font-bold text-ink-950">Register interest in {selectedCategory.name}</h3>
                    <p className="text-xs text-ink-400">Optional: tell us what you need in addition to browsing products and starting a quotation.</p>
                  </div>
                </div>

                <div className="mt-5 space-y-4">
                  {error && <Alert>{error}</Alert>}
                  {existingInterest ? (
                    <Alert tone="success" title="Your interest is registered">
                      We received your request on {formatDate(existingInterest.created_at)}. No cover has been purchased and no premium is due.
                    </Alert>
                  ) : (
                    <>
                      <Alert tone="info">
                        Interest registration is optional and never creates a quote or policy. Use the product and quotation links above to proceed with an insurer-configured request.
                      </Alert>
                      <form onSubmit={submitInterest} className="space-y-4">
                        <Input
                          label={selectedMeta.promptLabel}
                          value={interestDetail}
                          onChange={(event) => setInterestDetail(event.target.value)}
                          placeholder={selectedMeta.promptPlaceholder}
                        />
                        <Textarea
                          label="Anything else we should know?"
                          value={interestMessage}
                          onChange={(event) => setInterestMessage(event.target.value)}
                          placeholder="Optional: timing, budget guidance, current cover or provider preferences."
                        />
                        <Button type="submit" variant="brand" size="lg" className="w-full" loading={createInterest.isPending}>
                          Register my interest <ArrowRight className="h-4 w-4" />
                        </Button>
                      </form>
                    </>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>

        <div className="space-y-4">
          <div className="rounded-3xl bg-gradient-to-br from-ink-950 via-ink-900 to-brand-900 p-6 text-white">
            <p className="eyebrow !text-lime-300">{isLive ? "Live marketplace" : CATEGORY_AVAILABILITY_LABEL}</p>
            <div className="mt-4 grid grid-cols-2 gap-3">
              <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                <p className="font-display text-3xl font-bold">{isLive ? liveInsurerCount || "—" : catalogProfile?.publication_available ? catalogProductRows.length || "—" : "—"}</p>
                <p className="mt-1 text-[11px] text-white/50">{isLive ? "matching insurers" : "generic products shown"}</p>
              </div>
              <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                <p className="font-display text-3xl font-bold">{isLive ? matchingProducts.length || "—" : selectedCategory.product_count || "—"}</p>
                <p className="mt-1 text-[11px] text-white/50">{isLive ? "matching products" : "published products"}</p>
              </div>
            </div>
            <div className="mt-5 space-y-3 text-xs text-white/60">
              <p className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-lime-300" /> Verified providers only</p>
              <p className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-lime-300" /> No simulated products or purchases</p>
              <p className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-lime-300" /> Your existing cover stays unchanged</p>
            </div>
          </div>

          <div className="surface p-5">
            <div className="flex items-center gap-2">
              <Gauge className="h-4 w-4 text-brand-600" />
              <p className="text-sm font-bold text-ink-900">About {selectedCategory.name}</p>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-ink-500">{selectedCategory.description || selectedCategory.tagline}</p>
            {isLive ? (
              <p className="mt-3 text-xs leading-relaxed text-ink-500">
                {coverageType === "comprehensive"
                  ? "Comprehensive cover protects your own vehicle plus third-party liability, subject to the policy terms."
                  : coverageType === "third_party"
                    ? "Third-party cover protects other people and their property. It is the legal minimum for many vehicles."
                    : "This cover balances protection for your vehicle with third-party liability, subject to the selected product."}
              </p>
            ) : (
              <p className="mt-3 flex items-start gap-2 rounded-xl bg-ink-50 p-3 text-xs leading-relaxed text-ink-500">
                <Compass className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
                <span>Products and questionnaires are configured by verified insurers. Review a published definition, then start a dynamic quotation; pricing and acceptance remain with the insurer.</span>
              </p>
            )}
          </div>

          <WorkflowSummary workflow={workflow} />

          <div className="surface p-5">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-brand-600" />
              <p className="text-sm font-bold text-ink-900">What happens next</p>
            </div>
            <ol className="mt-3 space-y-2.5 text-xs text-ink-500">
              <li className="flex gap-2"><span className="font-bold text-brand-700">1.</span> Browse published products in this category.</li>
              <li className="flex gap-2"><span className="font-bold text-brand-700">2.</span> Start a dynamic quotation from an insurer-configured product.</li>
              <li className="flex gap-2"><span className="font-bold text-brand-700">3.</span> Register interest if you would like the team to follow up.</li>
            </ol>
          </div>
        </div>
      </div>
    </div>
  );
}
