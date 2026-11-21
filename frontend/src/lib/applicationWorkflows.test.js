import { describe, expect, it } from "vitest";
import {
  applicationBasePath,
  canEditApplicationDetails,
  canWithdrawApplication,
  initialFormData,
  normaliseFormData,
  roleForApplicationPath,
} from "./applicationWorkflows";

const schema = {
  sections: [
    {
      key: "applicant",
      fields: [
        { key: "full_name", type: "text", required: true },
        { key: "active", type: "boolean", required: true },
        { key: "age", type: "integer" },
      ],
    },
  ],
  repeatable_groups: [
    {
      key: "drivers",
      min_items: 1,
      max_items: 3,
      fields: [{ key: "full_name", type: "text", required: true }],
    },
  ],
};

describe("application workflow helpers", () => {
  it("maps roles to application workspace paths", () => {
    expect(applicationBasePath("customer")).toBe("/app/application-workflows");
    expect(applicationBasePath("provider_staff")).toBe("/provider/application-workflows");
    expect(applicationBasePath("broker")).toBe("/broker/application-workflows");
    expect(applicationBasePath("super_admin")).toBe("/admin/application-workflows");
    expect(roleForApplicationPath("/broker/application-workflows/wf-1")).toBe("broker");
  });

  it("builds initial schema data with required repeatable entries", () => {
    const initial = initialFormData(schema, { full_name: "Jane" });
    expect(initial.full_name).toBe("Jane");
    expect(initial.active).toBe("");
    expect(initial.drivers).toEqual([{ full_name: "" }]);
  });

  it("normalises boolean and numeric answers before saving", () => {
    const value = initialFormData(schema);
    value.full_name = "Jane Doe";
    value.active = "true";
    value.age = "34";
    value.drivers[0].full_name = "John Doe";
    expect(normaliseFormData(schema, value)).toEqual({
      full_name: "Jane Doe",
      active: true,
      age: 34,
      drivers: [{ full_name: "John Doe" }],
    });
  });

  it("only allows customers to edit details at permitted stages", () => {
    expect(canEditApplicationDetails("customer", "draft")).toBe(true);
    expect(canEditApplicationDetails("customer", "approved")).toBe(false);
    expect(canEditApplicationDetails("provider_staff", "draft")).toBe(false);
  });

  it("only offers customer withdrawal where backend authorization permits it", () => {
    for (const status of ["draft", "submitted", "validation_pending", "documents_required", "information_required"]) {
      expect(canWithdrawApplication("customer", status)).toBe(true);
    }
    for (const status of [
      "documents_submitted",
      "documents_under_review",
      "underwriting_review",
      "pending_insurer_decision",
      "approved",
      "withdrawn",
    ]) {
      expect(canWithdrawApplication("customer", status)).toBe(false);
    }
    expect(canWithdrawApplication("provider_staff", "draft")).toBe(false);
    expect(canWithdrawApplication("broker", "draft")).toBe(false);
  });
});
