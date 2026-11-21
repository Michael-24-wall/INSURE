import "@testing-library/jest-dom/vitest";
import { vi } from "vitest";

if (!globalThis.localStorage || typeof globalThis.localStorage.getItem !== "function") {
  const store = new Map();
  vi.stubGlobal("localStorage", {
    getItem: (key) => (store.has(String(key)) ? store.get(String(key)) : null),
    setItem: (key, value) => store.set(String(key), String(value)),
    removeItem: (key) => store.delete(String(key)),
    clear: () => store.clear(),
    key: (index) => [...store.keys()][index] ?? null,
    get length() {
      return store.size;
    },
  });
}
