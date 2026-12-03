// Pure helpers for the Revivo desktop UI. No DOM, no Tauri: tested with `node --test app/ui-tests/*.test.mjs`.
// Wording follows the Tkinter app and revivo/engine/report.py so both apps say the same things.

export const U = "unavailable";

/** "1 app", "2 apps", "0 items". */
export const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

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

// ---- FIX ----------------------------------------------------------------------------------------

/** Same text as fix_summary() in the Tkinter app. */
export function fixSummary(body) {
  const n = (body.remove || []).length;
  return `${plural(n, "app")} will be removed, ${(body.restrict || []).length} restricted`;
}

export const verb = (action) => (action === "restrict" ? "Stop in background" : "Remove");

/**
 * The FIX body for what the user ticked. Only packages and actions the engine offered in `plan`
 * can come out of here; each package keeps the action the engine chose for it.
 */
export function buildFixBody(plan, pickedPackages, pickedActions) {
  const offered = [...(plan.ticked || []), ...(plan.unticked || [])];
  const remove = [];
  const restrict = [];
  for (const c of offered) {
    if (!pickedPackages.has(c.package)) continue;
    if (c.action === "remove") remove.push(c.package);
    else if (c.action === "restrict") restrict.push(c.package);
  }
  const actions = (plan.actions || []).map((a) => a.id).filter((id) => pickedActions.has(id));
  return { remove: [...new Set(remove)].sort(), restrict: [...new Set(restrict)].sort(), actions };
}

/** Confirm text: summary, up to 25 app lines, the actions, and the undo promise. */
export function fixConfirmText(body, plan) {
  const lines = [...body.remove.map((p) => `Remove: ${p}`), ...body.restrict.map((p) => `Stop in background: ${p}`)];
  const titles = Object.fromEntries((plan.actions || []).map((a) => [a.id, a.title]));
  const acts = body.actions.map((a) => titles[a] || a);
  return [
    `${fixSummary(body)}.`,
    "",
    ...(lines.length ? lines.slice(0, 25) : ["(no apps)"]),
    ...(lines.length > 25 ? [`… and ${lines.length - 25} more`] : []),
    "",
    acts.length ? `Also: ${acts.join(", ")}.` : "No other changes.",
    "All app and setting changes can be undone with UNDO.",
  ].join("\n");
}

// ---- jobs ---------------------------------------------------------------------------------------

/** "4 ok, 1 failed" like format_steps(); "" for no results. */
export function stepSummary(results) {
  const counts = {};
  for (const r of results || []) counts[r.status] = (counts[r.status] || 0) + 1;
  return ["ok", "failed", "blocked", "skipped"].filter((s) => counts[s]).map((s) => `${counts[s]} ${s}`).join(", ");
}

// ---- DEEP CLEAN ---------------------------------------------------------------------------------

export const KIND_LABEL = { cache: "App cache", thumbnails: "Thumbnails", leftover: "Leftover of a removed app", brand: "Brand junk" };

/** Total KB of the picked scan items. */
export function cleanTotal(items, picked) {
  return (items || []).filter((i) => picked.has(i.path)).reduce((s, i) => s + i.kb, 0);
}

/** Paths to delete: only ones the scan returned, in scan order. */
export function cleanPaths(items, picked) {
  return (items || []).map((i) => i.path).filter((p) => picked.has(p));
}

/** What the header shows for `GET /devices`: text, whether a phone is connected, and whether
 *  ADB still has to be downloaded (older engines send no `adb` field: assume it is there). */
export function phoneState(d) {
  const choices = (d.devices || []).filter((x) => x.state === "device")
    .map((x) => ({ serial: x.serial, label: x.model ? `${x.model} (${x.serial})` : x.serial }));
  return {
    text: d.message,
    connected: Boolean(d.serial),
    needsAdb: d.adb === false,
    /** Phones that can be picked; the header shows a picker only when there is more than one. */
    choices: choices.length > 1 ? choices : [],
    chosen: d.serial || "",
  };
}

/** Footer text for {app, engine} versions; `mismatch` when both are known and differ. */
export function versionText(v) {
  if (!v || !v.app) return { text: "", mismatch: false };
  if (!v.engine) return { text: `Revivo ${v.app}`, mismatch: false };
  const mismatch = v.engine !== v.app;
  return {
    text: mismatch ? `Revivo ${v.app} · engine ${v.engine} (versions differ: reinstall Revivo)` : `Revivo ${v.app}`,
    mismatch,
  };
}

const KIND_NAMES = { check: "CHECK", fix: "FIX", deepclean: "DEEP CLEAN", undo: "UNDO" };
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "20261202-101500-check.txt" → "2 Dec 2026, 10:15 · CHECK"; unknown shapes come back as-is. */
export function reportLabel(name) {
  const m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})\d{2}-([a-z]+)\.txt$/.exec(name);
  if (!m || +m[2] < 1 || +m[2] > 12) return name;
  const [, y, mo, d, h, mi, kind] = m;
  return `${+d} ${MONTHS[+mo - 1]} ${y}, ${h}:${mi} · ${KIND_NAMES[kind] || kind.toUpperCase()}`;
}

/** Report names newest first (their names start with the date and time). */
export const newestFirst = (names) => [...names].sort().reverse();

/** "+11 since 29 Nov" (good), "-4 since 29 Nov" (bad), "same as 29 Nov"; null without a previous CHECK. */
export function scoreChange(score, previous) {
  if (!previous || typeof score !== "number" || typeof previous.score !== "number") return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(previous.at || "");
  const when = m ? `${+m[3]} ${MONTHS[+m[2] - 1] || m[2]}` : "last time";
  const d = score - previous.score;
  if (d === 0) return { text: `same as ${when}`, cls: "" };
  return { text: `${d > 0 ? "+" : "−"}${Math.abs(d)} since ${when}`, cls: d > 0 ? "good" : "bad" };
}

const SHORTCUTS = { c: "btn-check", f: "btn-fix", u: "btn-undo", d: "btn-clean", r: "btn-reports", h: "btn-history" };

/** Button id for an Alt+letter key press (no Ctrl/Meta/Shift), else null. */
export function shortcutFor(e) {
  if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.repeat) return null;
  const k = (e.code || "").startsWith("Key") ? e.code.slice(3).toLowerCase() : (e.key || "").toLowerCase();
  return SHORTCUTS[k] || null;
}

/** Checks typed Wi-Fi debugging input before it goes to the engine; returns an error text or "". */
export function wifiInputError(address, code) {
  const a = (address || "").trim();
  if (!/^[A-Za-z0-9][A-Za-z0-9.-]*:\d{1,5}$/.test(a)) return "Type the IP address and port, like 192.168.1.5:37011.";
  if (code !== undefined && !/^\d{6}$/.test((code || "").trim())) return "The pairing code has 6 digits.";
  return "";
}

/** Chart coordinates for the score line: one [x, y, point] per CHECK that has a score, spread evenly
 *  across `w`, with 100 at the top and 0 at the bottom inside `pad`. */
export function scoreLine(points, w, h, pad = 16) {
  const pts = (points || []).filter((p) => typeof p.score === "number");
  const span = Math.max(pts.length - 1, 1);
  return pts.map((p, i) => {
    const x = pts.length === 1 ? w / 2 : pad + (i * (w - 2 * pad)) / span;
    const y = pad + ((100 - Math.max(0, Math.min(100, p.score))) * (h - 2 * pad)) / 100;
    return [Math.round(x * 10) / 10, Math.round(y * 10) / 10, p];
  });
}

/** "3 Dec, 10:15" from "2026-12-03T10:15:00". */
export function shortWhen(at) {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(at || "");
  return m ? `${+m[3]} ${MONTHS[+m[2] - 1] || m[2]}, ${m[4]}:${m[5]}` : at || "";
}

/** Extra help for the start screen, from what `adb devices` shows: {title, steps} or null. */
export function phoneHelp(d) {
  if (!d || d.adb === false || d.serial) return null;
  const states = (d.devices || []).map((x) => x.state);
  if (states.includes("unauthorized")) {
    return { title: "Your phone is waiting for you", steps: [
      "Unlock the phone and look for “Allow USB debugging?”. Tick “Always allow from this computer”, then Allow.",
      "No prompt? Developer options → Revoke USB debugging authorisations, then unplug and plug in again.",
    ] };
  }
  if (states.includes("no permissions")) {
    return { title: "This computer isn't allowed to open the phone yet", steps: [
      "Ubuntu / Debian: run  sudo apt install android-sdk-platform-tools-common  then unplug and plug in again.",
      "Other Linux: add your user to the plugdev group and install Android udev rules, then plug in again.",
    ] };
  }
  if (states.includes("offline")) {
    return { title: "The phone is connected but not answering", steps: [
      "Unplug and plug in again, ideally straight into the computer (no hub).",
      "Still offline? Turn USB debugging off and on in Developer options.",
    ] };
  }
  if (!states.length) {
    return { title: "Still no phone?", steps: [
      "Use a data cable: many charging cables have no data wires. Try another cable or port.",
      "Pull down the notification shade on the phone and set USB to File transfer.",
      "No cable at hand? Press Wi-Fi (Android 11 or newer).",
    ] };
  }
  return null;
}
