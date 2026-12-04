export const fmt = (n) =>
  n === null || n === undefined ? "—" : n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function fmtBig(v) {
  if (v === null || v === undefined) return "—";
  const a = Math.abs(v);
  if (a >= 1e12) return `${(v / 1e12).toFixed(2)} T`;
  if (a >= 1e9) return `${(v / 1e9).toFixed(2)} B`;
  if (a >= 1e6) return `${(v / 1e6).toFixed(2)} M`;
  return v.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

export const pct = (v) => (v === null || v === undefined ? "—" : `${v.toFixed(1)}%`);
export const when = (iso) => (iso ? new Date(iso).toLocaleString() : "—");

// badge class for a rating word coming from the backend
export function ratingClass(r) {
  const x = String(r || "").toLowerCase();
  if (["good", "strong", "positive", "highly profitable", "highly_profitable", "growing", "improving", "falling", "info_good"].includes(x)) return "badge badge-good";
  if (["fair", "moderate", "moderately profitable", "moderately_profitable", "warning", "stable"].includes(x)) return "badge badge-fair";
  if (["weak", "negative", "not profitable", "not_profitable", "declining", "weakening", "rising", "error", "poor"].includes(x)) return "badge badge-weak";
  return "badge badge-neutral";
}
