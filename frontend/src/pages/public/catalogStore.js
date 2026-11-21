const KEY = "autoinssure.catalog.compare";

export function readCompareIds() {
  try {
    const value = JSON.parse(localStorage.getItem(KEY) || "[]");
    return Array.isArray(value) ? value.slice(0, 4) : [];
  } catch {
    return [];
  }
}

export function writeCompareIds(ids) {
  localStorage.setItem(KEY, JSON.stringify(ids.slice(0, 4)));
  window.dispatchEvent(new CustomEvent("autoinssure:catalog-compare", { detail: ids.slice(0, 4) }));
}

export function toggleCompareId(id) {
  const ids = readCompareIds();
  if (ids.includes(id)) {
    writeCompareIds(ids.filter((entry) => entry !== id));
    return;
  }
  if (ids.length >= 4) return;
  writeCompareIds([...ids, id]);
}
