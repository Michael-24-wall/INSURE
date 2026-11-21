import { beforeEach, describe, expect, it } from "vitest";
import { readCompareIds, toggleCompareId, writeCompareIds } from "./catalogStore";

describe("catalog compare storage", () => {
  beforeEach(() => localStorage.removeItem("autoinssure.catalog.compare"));

  it("adds and removes up to four unique product ids", () => {
    writeCompareIds(["a", "b", "c", "d", "e"]);
    expect(readCompareIds()).toEqual(["a", "b", "c", "d"]);
    toggleCompareId("a");
    expect(readCompareIds()).toEqual(["b", "c", "d"]);
  });

  it("ignores malformed stored data", () => {
    localStorage.setItem("autoinssure.catalog.compare", "not-json");
    expect(readCompareIds()).toEqual([]);
  });
});
