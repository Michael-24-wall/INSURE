import {
  Bandage,
  Building2,
  Car,
  HeartPulse,
  Home,
  Plane,
  Scale,
  Ship,
  Sprout,
  Trees,
} from "lucide-react";
import { CATEGORY_AVAILABILITY_LABEL, CATEGORY_CATALOG_CODES } from "./constants";

export const CATEGORY_META = {
  motor: {
    icon: Car,
    tone: "bg-brand-50 text-brand-700",
    promptKey: "vehicle_use",
    promptLabel: "What will the vehicle be used for?",
    promptPlaceholder: "Private use, commercial use, PSV or fleet cover",
  },
  health: {
    icon: HeartPulse,
    tone: "bg-rose-50 text-rose-700",
    promptKey: "cover_for",
    promptLabel: "Who needs cover?",
    promptPlaceholder: "Individual, couple, family or employer group",
  },
  life: {
    icon: Trees,
    tone: "bg-emerald-50 text-emerald-700",
    promptKey: "cover_for",
    promptLabel: "Who are you protecting?",
    promptPlaceholder: "Family, dependants, mortgage or business continuity",
  },
  business: {
    icon: Building2,
    tone: "bg-sky-50 text-sky-700",
    promptKey: "business_type",
    promptLabel: "What kind of business do you run?",
    promptPlaceholder: "Retail, professional services, manufacturing, hospitality",
  },
  property: {
    icon: Home,
    tone: "bg-amber-50 text-amber-700",
    promptKey: "property_type",
    promptLabel: "What would you like to protect?",
    promptPlaceholder: "Home, building, contents, rental property or commercial premises",
  },
  travel: {
    icon: Plane,
    tone: "bg-violet-50 text-violet-700",
    promptKey: "travel_scope",
    promptLabel: "What kind of travel cover do you need?",
    promptPlaceholder: "Single trip, annual multi-trip, family or group travel",
  },
  marine: {
    icon: Ship,
    tone: "bg-cyan-50 text-cyan-700",
    promptKey: "cargo_type",
    promptLabel: "What is being transported?",
    promptPlaceholder: "Cargo, transit, imports, exports or marine equipment",
  },
  agriculture: {
    icon: Sprout,
    tone: "bg-lime-50 text-lime-700",
    promptKey: "agriculture_focus",
    promptLabel: "What would you like to protect?",
    promptPlaceholder: "Crops, livestock, farm equipment or agricultural buildings",
  },
  accident: {
    icon: Bandage,
    tone: "bg-orange-50 text-orange-700",
    promptKey: "cover_for",
    promptLabel: "Who needs personal accident cover?",
    promptPlaceholder: "Individual, family, employees or a sports group",
  },
  liability: {
    icon: Scale,
    tone: "bg-slate-100 text-slate-700",
    promptKey: "liability_type",
    promptLabel: "What liability risk are you managing?",
    promptPlaceholder: "Public liability, professional indemnity, product liability or employers' liability",
  },
};

export const CATEGORY_STATUS_META = {
  live: { label: "Live", tone: "green" },
  expanding: { label: CATEGORY_AVAILABILITY_LABEL, tone: "blue" },
  catalog: { label: CATEGORY_AVAILABILITY_LABEL, tone: "blue" },
  planned: { label: CATEGORY_AVAILABILITY_LABEL, tone: "blue" },
  coming_soon: { label: CATEGORY_AVAILABILITY_LABEL, tone: "blue" },
};

export function categoryMeta(slug) {
  return CATEGORY_META[slug] || {
    icon: Scale,
    tone: "bg-ink-100 text-ink-600",
    promptKey: "requirements",
    promptLabel: "What cover do you need?",
    promptPlaceholder: "Tell us what you would like to protect",
  };
}

export function categoryStatusMeta(status) {
  return CATEGORY_STATUS_META[status] || { label: CATEGORY_AVAILABILITY_LABEL, tone: "blue" };
}

export function catalogCategoryCode(slug) {
  return CATEGORY_CATALOG_CODES[slug] || slug || "";
}

export function catalogCategoryHref(slug) {
  return `/marketplace/catalog/category/${encodeURIComponent(catalogCategoryCode(slug))}`;
}

export function quotationCategoryHref(slug) {
  return `/marketplace/quotations?category=${encodeURIComponent(catalogCategoryCode(slug))}`;
}

export function formatWorkflowLabel(value) {
  return String(value ?? "")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function workflowList(value) {
  if (Array.isArray(value)) {
    return value
      .filter((item) => item !== null && item !== undefined && item !== "")
      .map((item) => String(item));
  }
  if (typeof value === "string" && value.trim()) return [value.trim()];
  return [];
}

export function lifecycleWorkflow(source) {
  const workflow =
    source?.supported_configuration?.lifecycle_workflow ||
    source?.category_profile?.supported_configuration?.lifecycle_workflow ||
    source?.category?.supported_configuration?.lifecycle_workflow ||
    source?.lifecycle_workflow ||
    {};
  return {
    available: Object.keys(workflow).length > 0,
    renewalModes: workflowList(workflow.renewal_modes || workflow.default_renewal_mode),
    claimTypes: workflowList(workflow.claim_types),
    requiredDocuments: workflowList(workflow.required_documents),
    sensitiveData: Boolean(workflow.sensitive_data),
    underwritingFocus: typeof workflow.underwriting_focus === "string" ? workflow.underwriting_focus.trim() : "",
  };
}

export function hasLifecycleWorkflow(workflow) {
  return Boolean(workflow?.available);
}
