import { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, LockKeyhole } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api, { getErrorMessage } from "../../api/client";
import { Alert, Badge, Button, Field, Input, PageLoader, Select, Textarea } from "../../components/ui";
import { titleize } from "../../lib/format";

const NUMBER_TYPES = new Set(["number", "decimal", "currency"]);
const TEXTAREA_TYPES = new Set(["long_text", "textarea", "json"]);

function isEmpty(value) {
  if (value === undefined || value === null) return true;
  if (typeof value === "string") return !value.trim();
  if (Array.isArray(value) || (typeof value === "object" && value !== null)) return Object.keys(value).length === 0;
  return false;
}

function questionApplies(question, customerType) {
  const allowed = question.customer_types;
  return !allowed?.length || allowed.includes(customerType) || allowed.includes("all");
}

function conditionMatches(condition, context) {
  const actual = context[condition.field];
  const expected = condition.value;
  switch (condition.operator) {
    case "equals":
      return actual === expected;
    case "not_equals":
      return actual !== expected;
    case "in":
      return Array.isArray(actual) ? actual.some((item) => expected.includes(item)) : expected.includes(actual);
    case "not_in":
      return Array.isArray(actual) ? !actual.some((item) => expected.includes(item)) : !expected.includes(actual);
    case "truthy":
      return Boolean(actual);
    case "falsy":
      return !actual;
    case "greater_than":
      return actual !== undefined && actual !== null && actual !== "" && Number(actual) > Number(expected);
    case "less_than":
      return actual !== undefined && actual !== null && actual !== "" && Number(actual) < Number(expected);
    default:
      return false;
  }
}

function isVisible(question, context) {
  return (question.visible_when || []).every((condition) => conditionMatches(condition, context));
}

function normaliseAnswer(question, raw, context = {}) {
  if (NUMBER_TYPES.has(question.type)) return raw === undefined || raw === null || raw === "" ? "" : String(raw);
  if (question.type === "json") {
    if (raw && typeof raw === "object") return raw;
    if (isEmpty(raw)) return {};
    return JSON.parse(raw);
  }
  if (question.type === "repeating_section") {
    return (Array.isArray(raw) ? raw : []).map((row) =>
      Object.fromEntries(
        (question.questions || [])
          .filter((nested) => !nested.sensitive && questionApplies(nested, context.__customer_type__) && isVisible(nested, { ...context, ...row }))
          .map((nested) => [nested.key, normaliseAnswer(nested, row[nested.key], { ...context, ...row })])
          .filter(([, value]) => !isEmpty(value))
      )
    );
  }
  return raw;
}

export default function DynamicQuotationStart() {
  const { productId } = useParams();
  const navigate = useNavigate();
  const [values, setValues] = useState({});
  const [customerTypeOverride, setCustomerTypeOverride] = useState("");
  const [consentGranted, setConsentGranted] = useState(false);
  const [error, setError] = useState("");

  const detail = useQuery({
    queryKey: ["dynamic-quotation-definition", productId],
    queryFn: async () => (await api.get(`/dynamic-quotation/public/products/${productId}/definition/`)).data,
  });

  const createQuotation = useMutation({
    mutationFn: async (payload) => (await api.post("/dynamic-quotation/quotations/", payload)).data,
    onSuccess: (quotation) => navigate(`/app/quotations/${quotation.id}`),
    onError: (err) => setError(getErrorMessage(err)),
  });

  const data = detail.data;
  const questionnaire = data?.questionnaire;
  const definition = questionnaire?.definition;
  const productCustomerType = data?.product?.target_customer_type;
  const customerType = customerTypeOverride || (productCustomerType === "business" ? "business" : "individual");
  const consent = definition?.consent;
  const context = useMemo(() => ({ ...values, __customer_type__: customerType }), [values, customerType]);

  function setValue(key, value) {
    setValues((current) => ({ ...current, [key]: value }));
  }

  function visibleQuestions() {
    if (!definition?.groups) return [];
    return definition.groups.flatMap((group) =>
      (group.questions || []).filter((question) => questionApplies(question, customerType) && isVisible(question, context))
    );
  }

  function buildPayload() {
    const payload = {
      product: productId,
      questionnaire_schema: questionnaire.id,
      answers: {},
      sensitive_answers: {},
      customer_type: customerType,
      consent: consent
        ? {
            granted: consentGranted,
            purpose: consent.purpose,
            text: consent.text,
            version: consent.version,
            method: "explicit_checkbox",
            data_categories: consent.data_categories || [],
          }
        : null,
    };
    visibleQuestions().forEach((question) => {
      const raw = values[question.key];
      if (question.required && isEmpty(raw)) throw new Error(`${question.label} is required.`);
      if (isEmpty(raw)) return;
      const answer = normaliseAnswer(question, raw, context);
      if (question.sensitive) payload.sensitive_answers[question.key] = answer;
      else payload.answers[question.key] = answer;
    });
    return payload;
  }

  function submit(event) {
    event.preventDefault();
    setError("");
    if (!questionnaire) return;
    if (consent && !consentGranted) {
      setError("You must give explicit consent before submitting this questionnaire.");
      return;
    }
    try {
      createQuotation.mutate(buildPayload());
    } catch (err) {
      setError(err.message || "Check your answers and try again.");
    }
  }

  function renderField(question, value, onChange, nested = false) {
    const fieldId = `dynamic-${question.key}${nested ? "-nested" : ""}`;
    const label = (
      <span className="inline-flex flex-wrap items-center gap-2">
        {question.label}
        {question.sensitive && <Badge tone="purple"><LockKeyhole className="mr-1 h-3 w-3" /> Sensitive</Badge>}
      </span>
    );
    const common = { id: fieldId, label, hint: question.description || question.help_text, required: question.required };

    if (question.type === "boolean") {
      return (
        <label key={fieldId} className="flex items-center gap-2 rounded-xl border border-ink-200 px-3 py-2.5 text-sm text-ink-700">
          <input id={fieldId} type="checkbox" checked={Boolean(value)} onChange={(event) => onChange(event.target.checked)} />
          {question.label}
          {question.required && <span className="text-red-500">*</span>}
        </label>
      );
    }

    if (question.type === "select") {
      return <Select key={fieldId} {...common} value={value ?? ""} onChange={(event) => onChange(event.target.value)} options={question.options || []} placeholder="Select an option" />;
    }

    if (question.type === "multiselect") {
      const selected = Array.isArray(value) ? value : [];
      return (
        <Field key={fieldId} {...common}>
          <div className="flex flex-wrap gap-2 rounded-xl border border-ink-200 bg-white p-3">
            {(question.options || []).map((option) => (
              <label key={String(option.value)} className="flex items-center gap-2 rounded-lg bg-ink-50 px-2.5 py-1.5 text-xs text-ink-700">
                <input
                  type="checkbox"
                  checked={selected.includes(option.value)}
                  onChange={(event) => onChange(event.target.checked ? [...selected, option.value] : selected.filter((item) => item !== option.value))}
                />
                {option.label}
              </label>
            ))}
          </div>
        </Field>
      );
    }

    if (TEXTAREA_TYPES.has(question.type)) {
      return <Textarea key={fieldId} {...common} value={typeof value === "string" ? value : JSON.stringify(value ?? {}, null, 2)} onChange={(event) => onChange(event.target.value)} placeholder={question.placeholder} />;
    }

    if (NUMBER_TYPES.has(question.type)) {
      return <Input key={fieldId} {...common} type="number" step="0.01" inputMode="decimal" value={value ?? ""} onChange={(event) => onChange(event.target.value)} placeholder={question.placeholder} />;
    }

    if (question.type === "date") {
      return <Input key={fieldId} {...common} type="date" value={value ?? ""} onChange={(event) => onChange(event.target.value)} />;
    }

    if (question.type === "date_range") {
      const dates = value && typeof value === "object" ? value : { start: "", end: "" };
      return (
        <Field key={fieldId} {...common}>
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label="Start date" type="date" value={dates.start || ""} onChange={(event) => onChange({ ...dates, start: event.target.value })} />
            <Input label="End date" type="date" value={dates.end || ""} onChange={(event) => onChange({ ...dates, end: event.target.value })} />
          </div>
        </Field>
      );
    }

    if (question.type === "address") {
      const address = value && typeof value === "object" ? value : {};
      return (
        <Field key={fieldId} {...common}>
          <div className="grid gap-3 sm:grid-cols-3">
            <Input label="Address line" value={address.line1 || ""} onChange={(event) => onChange({ ...address, line1: event.target.value })} />
            <Input label="City" value={address.city || ""} onChange={(event) => onChange({ ...address, city: event.target.value })} />
            <Input label="Country" value={address.country || ""} onChange={(event) => onChange({ ...address, country: event.target.value })} />
          </div>
        </Field>
      );
    }

    if (question.type === "file_upload") {
      return (
        <Field key={fieldId} {...common}>
          <input id={fieldId} type="file" onChange={(event) => onChange(event.target.files?.[0]?.name || "")} className="control" aria-label={question.label} />
          {value && <p className="mt-1.5 text-xs text-ink-500">Selected: {value}</p>}
        </Field>
      );
    }

    if (question.type === "country") {
      return <Input key={fieldId} {...common} value={value ?? ""} onChange={(event) => onChange(event.target.value)} placeholder="Country code or name" />;
    }

    return (
      <Input
        key={fieldId}
        {...common}
        type={question.type === "short_text" || question.type === "text" ? "text" : "text"}
        value={value ?? ""}
        onChange={(event) => onChange(event.target.value)}
        placeholder={question.placeholder}
      />
    );
  }

  function renderQuestion(question) {
    const value = values[question.key];
    if (question.type === "repeating_section") {
      const rows = Array.isArray(value) ? value : [];
      return (
        <section key={question.key} className="rounded-2xl border border-ink-200 p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm font-bold text-ink-900">{question.label} {question.required && <span className="text-red-500">*</span>}</p>
              {question.description && <p className="mt-1 text-xs text-ink-500">{question.description}</p>}
            </div>
            <Button size="sm" variant="secondary" onClick={() => setValue(question.key, [...rows, {}])}>Add entry</Button>
          </div>
          <div className="mt-4 space-y-3">
            {rows.map((row, index) => (
              <div key={index} className="rounded-xl bg-ink-50 p-4">
                <div className="grid gap-3 sm:grid-cols-2">
                  {(question.questions || []).filter((nested) => questionApplies(nested, customerType) && isVisible(nested, { ...context, ...row })).map((nested) =>
                    renderField(nested, row[nested.key], (nextValue) => {
                      const updated = rows.map((entry, rowIndex) => (rowIndex === index ? { ...entry, [nested.key]: nextValue } : entry));
                      setValue(question.key, updated);
                    }, true)
                  )}
                </div>
                <div className="mt-3 flex justify-end"><Button size="sm" variant="danger-soft" onClick={() => setValue(question.key, rows.filter((_, rowIndex) => rowIndex !== index))}>Remove entry</Button></div>
              </div>
            ))}
            {!rows.length && <p className="rounded-xl bg-ink-50 p-4 text-center text-xs text-ink-400">No entries added.</p>}
          </div>
        </section>
      );
    }
    return renderField(question, value, (nextValue) => setValue(question.key, nextValue));
  }

  if (detail.isLoading) return <PageLoader label="Loading product questionnaire…" />;

  if (detail.isError || !data) return <div className="mx-auto max-w-4xl px-4 py-16"><Alert title="Product unavailable">This product is not available for a dynamic quotation.</Alert></div>;

  return (
    <div className="min-h-screen bg-ink-50 py-10">
      <div className="mx-auto max-w-4xl px-4 sm:px-6 lg:px-8">
        <Link to="/marketplace/quotations" className="inline-flex items-center gap-1 text-xs font-semibold text-brand-600"><ArrowLeft className="h-3.5 w-3.5" /> Back to dynamic quotations</Link>

        <div className="surface mt-6 p-6 sm:p-8">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <p className="eyebrow">{titleize(data.product?.category)} · {data.product?.code}</p>
              <h1 className="mt-2 font-display text-2xl font-bold text-ink-950 sm:text-3xl">{data.product?.name}</h1>
              <p className="mt-1 text-xs text-ink-400">{data.product?.insurer} · questionnaire v{questionnaire?.version ?? "—"}</p>
            </div>
            <Badge tone="blue">Insurer questionnaire</Badge>
          </div>
          {data.product?.description && <p className="mt-5 text-sm leading-relaxed text-ink-600">{data.product.description}</p>}
          {data.quotation_availability?.message && <Alert tone="info" className="mt-5">{data.quotation_availability.message}</Alert>}
        </div>

        {!questionnaire ? (
          <div className="surface mt-6 p-8"><Alert tone="warning" title="Questionnaire unavailable">The insurer has not published an approved questionnaire for this product yet.</Alert></div>
        ) : (
          <form onSubmit={submit} className="mt-6 space-y-6">
            {(productCustomerType === "all" || productCustomerType === "both") && (
              <section className="surface p-6">
                <Select
                  label="Customer type"
                  value={customerType}
                  onChange={(event) => setCustomerTypeOverride(event.target.value)}
                  options={[{ value: "individual", label: "Individual" }, { value: "business", label: "Business" }]}
                />
              </section>
            )}

            {(definition.groups || []).map((group) => (
              <section key={group.key} className="surface p-6">
                <h2 className="font-display text-lg font-bold text-ink-950">{group.label}</h2>
                {group.description && <p className="mt-1 text-xs text-ink-500">{group.description}</p>}
                <div className="mt-5 grid gap-4 sm:grid-cols-2">
                  {(group.questions || [])
                    .filter((question) => questionApplies(question, customerType) && isVisible(question, context))
                    .map((question) => <div key={question.key} className={question.type === "repeating_section" || TEXTAREA_TYPES.has(question.type) || question.type === "address" || question.type === "date_range" || question.type === "multiselect" ? "sm:col-span-2" : ""}>{renderQuestion(question)}</div>)}
                </div>
              </section>
            ))}

            {consent && (
              <section className="surface p-6">
                <h2 className="font-display text-lg font-bold text-ink-950">Consent</h2>
                <p className="mt-1 text-xs text-ink-500">Required for sensitive information in this questionnaire.</p>
                <label className="mt-4 flex items-start gap-3 rounded-xl border border-ink-200 bg-ink-50 p-4 text-sm text-ink-700">
                  <input id="dynamic-consent" type="checkbox" checked={consentGranted} onChange={(event) => setConsentGranted(event.target.checked)} className="mt-0.5 h-4 w-4" />
                  <span>
                    <span className="font-semibold">I explicitly consent.</span> {consent.text}
                    <span className="mt-1 block text-[11px] text-ink-400">Purpose: {consent.purpose} · Version {consent.version} · {titleize(consent.method || "explicit_checkbox")}</span>
                  </span>
                </label>
              </section>
            )}

            {error && <Alert title="Check your request">{error}</Alert>}

            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-ink-200 bg-white p-4">
              <p className="max-w-xl text-xs leading-relaxed text-ink-500">Submission creates a quotation request. Pricing, eligibility and any insurer assessment are determined by the insurer, never in the browser.</p>
              <Button type="submit" loading={createQuotation.isPending}>Submit quotation request</Button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
