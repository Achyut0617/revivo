// Pure helpers for the Revivo desktop UI. No DOM, no Tauri: tested with `node --test desktop/ui`.
// Wording follows the Tkinter app and revivo/engine/report.py so both apps say the same things.

export const U = "unavailable";

const v = (x, suffix = "") => (x === null || x === undefined ? U : `${x}${suffix}`);
export const gb = (kb) => (kb === null || kb === undefined ? U : (kb / 1024 / 1024).toFixed(1));

/** Same as size_text() in the Tkinter app. */
export function sizeText(kb) {
  if (kb >= 1024 * 1024) return `${(kb / 1024 / 1024).toFixed(2)} GB`;
  if (kb >= 1024) return `${(kb / 1024).toFixed(1)} MB`;
  return `${kb} KB`;
}

function brandLabel(d) {
  const m = (d.manufacturer || "").trim();
  if (!m) return d.brand_name || "unknown";
  return m !== m.toLowerCase() ? m : m.replace(/\b\w/g, (c) => c.toUpperCase());
}

/** "21091116AI · Xiaomi · HyperOS OS1.0 · Android 13" */
export function phoneLine(device) {
  if (!device) return "";
  const parts = [device.model || "unknown model", brandLabel(device)];
  if (device.skin && device.skin !== "unknown") parts.push(`${device.skin} ${device.skin_version || ""}`.trim());
  if (device.android) parts.push(`Android ${device.android}`);
  return parts.join(" · ");
}

/** "good" (≥ 80), "ok" (≥ 50) or "bad"; null score → "unknown". */
export function scoreClass(score) {
  if (typeof score !== "number") return "unknown";
  return score >= 80 ? "good" : score >= 50 ? "ok" : "bad";
}

/** Rows for the CHECK card: [label, value, warn]. */
export function reportRows(r) {
  const rows = [];
  const sp = r.storage_pct;
  rows.push(["Storage", `${gb(r.storage_used_kb)} / ${gb(r.storage_total_kb)} GB (${v(sp, "%")})`, sp != null && sp >= 85]);
  rows.push(["RAM free", `${gb(r.ram_avail_kb)} / ${gb(r.ram_total_kb)} GB`, false]);
  const b = r.battery || {};
  const cap = r.battery_capacity_pct;
  rows.push(["Battery", `${v(b.level, "%")} · ${v(b.temp_c, "°C")} · ${b.health || "unknown"}`, false]);
  rows.push(["Battery capacity", v(cap, "%"), cap != null && cap < 80]);
  const heat = r.thermal_status;
  rows.push(["Heat status", `${v(heat)} (0 = normal, 2+ = slowing down from heat)`, heat != null && heat >= 2]);
  const anim = Object.values(r.anim || {});
  rows.push(["Animations", anim.length ? anim.map((x) => `${x}x`).join(" / ") : U, anim.some((x) => x > 0.5)]);
  const bloat = r.bloat_present;
  rows.push(["Removable apps", bloat == null ? U : `${bloat.length}`, (bloat || []).length > 0]);
  return rows;
}

/** Biggest apps as [package, "1234 MB"], largest first, at most `n`. */
export function topApps(r, n = 8) {
  return (r.top_apps || [])
    .slice()
    .sort((a, b) => b[1] - a[1])
    .slice(0, n)
    .map(([pkg, bytes]) => [pkg, `${Math.floor(bytes / 1024 / 1024)} MB`]);
}

const SEVERITY = { high: 0, medium: 1, low: 2 };

/** Findings sorted high → low, stable within a severity. */
export function sortFindings(findings) {
  return (findings || [])
    .map((f, i) => [f, i])
    .sort((a, b) => (SEVERITY[a[0].severity] ?? 3) - (SEVERITY[b[0].severity] ?? 3) || a[1] - b[1])
    .map(([f]) => f);
}

/** Top suggestions as the advisor ranked them (engine order), at most `limit` — like format_advice. */
export function topSuggestions(advice, limit = 6) {
  return ((advice && advice.suggestions) || []).slice(0, limit);
}
