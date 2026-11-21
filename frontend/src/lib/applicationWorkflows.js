export const APPLICATION_EDITABLE_STATUSES = [
  "draft",
  "submitted",
  "validation_pending",
  "documents_required",
  "information_required",
];

export const APPLICATION_DECISION_STATUSES = ["underwriting_review", "pending_insurer_decision"];
export const APPLICATION_ISSUANCE_STATUSES = ["approved", "approved_with_conditions"];
export const APPLICATION_WITHDRAWABLE_STATUSES = APPLICATION_EDITABLE_STATUSES;

export function applicationBasePath(role) {
  if (["admin", "super_admin"].includes(role)) return "/admin/application-workflows";
  if (role === "broker") return "/broker/application-workflows";
  if (["provider_admin", "provider_staff"].includes(role)) return "/provider/application-workflows";
  return "/app/application-workflows";
}

export function roleForApplicationPath(pathname = "") {
  if (pathname.startsWith("/admin/")) return "admin";
  if (pathname.startsWith("/broker/")) return "broker";
  if (pathname.startsWith("/provider/")) return "provider_admin";
  return "customer";
}

export function canEditApplicationDetails(role, status) {
  return role === "customer" && APPLICATION_EDITABLE_STATUSES.includes(status);
}

export function canWithdrawApplication(role, status) {
  return role === "customer" && APPLICATION_WITHDRAWABLE_STATUSES.includes(status);
}

export function groupTemplate(group) {
  return Object.fromEntries(
    (group?.fields || []).map((definition) => [definition.key, definition.type === "boolean" ? "" : ""]),
  );
}

export function initialFormData(schema, existing = {}) {
  if (!schema) return {};
  const data = {};
  for (const section of schema.sections || []) {
    for (const definition of section.fields || []) {
      data[definition.key] = Object.prototype.hasOwnProperty.call(existing, definition.key) ? existing[definition.key] : "";
    }
  }
  for (const group of schema.repeatable_groups || []) {
    const existingItems = Array.isArray(existing[group.key]) ? existing[group.key] : [];
    const minimum = Math.max(0, Number(group.min_items) || 0);
    data[group.key] = existingItems.length
      ? existingItems.map((item) => ({
          ...groupTemplate(group),
          ...(item && typeof item === "object" ? item : {}),
        }))
      : Array.from({ length: minimum }, () => groupTemplate(group));
  }
  return data;
}

function normaliseFieldValue(definition, value) {
  if (definition?.type === "boolean") {
    if (value === "" || value === null || value === undefined) return "";
    return value === true || value === "true";
  }
  if (["integer", "number"].includes(definition?.type) && value !== "" && value !== null && value !== undefined) {
    const number = Number(value);
    return Number.isNaN(number) ? value : number;
  }
  return value;
}

export function normaliseFormData(schema, values) {
  const output = {};
  for (const section of schema?.sections || []) {
    for (const definition of section.fields || []) {
      output[definition.key] = normaliseFieldValue(definition, values[definition.key]);
    }
  }
  for (const group of schema?.repeatable_groups || []) {
    output[group.key] = (values[group.key] || []).map((item) => {
      const row = {};
      for (const definition of group.fields || []) {
        row[definition.key] = normaliseFieldValue(definition, item[definition.key]);
      }
      return row;
    });
  }
  return output;
}

export function selectValue(value) {
  if (value === true) return "true";
  if (value === false) return "false";
  return value ?? "";
}

export function applicationFieldOptions(definition) {
  return (definition?.options || []).map((option) => ({
    value: option,
    label: typeof option === "string" ? option.replaceAll("_", " ") : String(option),
  }));
}
