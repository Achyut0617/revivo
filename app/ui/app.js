// Revivo desktop UI. Every engine call goes through a Tauri command; this page never sees the
// engine's port or token. All text from the engine is inserted with textContent (no innerHTML).

import {
  KIND_LABEL, buildFixBody, cleanPaths, cleanTotal, fixConfirmText, fixSummary, phoneLine, phoneState, reportRows, scoreClass, versionText, reportLabel, newestFirst, scoreChange, plural, shortcutFor, wifiInputError, scoreLine, shortWhen, phoneHelp,
  sizeText, sortFindings, stepSummary, topApps, topSuggestions, verb,
} from "./logic.js";

const { invoke } = window.__TAURI__.core;
const { listen } = window.__TAURI__.event;

const $ = (id) => document.getElementById(id);
const view = $("view");

/** Tiny element builder: el("p", { class: "x", onclick: fn }, "text", child). */
export function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) {
    if (kid === null || kid === undefined || kid === false) continue;
    e.append(kid instanceof Node ? kid : String(kid));
  }
  return e;
}

export function show(...nodes) {
  view.replaceChildren(...nodes);
  view.scrollTop = 0;
}

/** Copy text to the clipboard; falls back to a hidden textarea where the Clipboard API is missing. */
export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const t = el("textarea", { readonly: true, style: "position:fixed;opacity:0" });
    t.value = text;
    document.body.append(t);
    t.select();
    const ok = document.execCommand("copy");
    t.remove();
    return ok;
  }
}

/** A "Copy report" button that says "Copied" for a moment. */
export function copyButton(text) {
  const b = el("button", { class: "small" }, "Copy report");
  b.addEventListener("click", async () => {
    b.textContent = (await copyText(text)) ? "Copied ✓" : "Copy failed";
    setTimeout(() => (b.textContent = "Copy report"), 1800);
  });
  return b;
}

export function errorCard(title, err) {
  return el("section", { class: "card error" }, el("h2", {}, title), el("p", {}, String(err)));
}

// ---- busy state -------------------------------------------------------------------------------

let busy = false;
let engineReady = false;

export function setBusy(label) {
  busy = Boolean(label);
  $("busy").hidden = !busy;
  $("busy").textContent = label || "";
  document.querySelectorAll(".actions button").forEach((b) => (b.disabled = busy || !engineReady));
}

export const isBusy = () => busy;

// ---- engine + phone line ----------------------------------------------------------------------

function applyEngine(s) {
  engineReady = s.ready;
  const e = $("engine");
  e.className = "engine " + (s.ready ? "ready" : s.error ? "failed" : "starting");
  e.textContent = s.ready
    ? `Engine ready${s.spawned ? "" : " (using the one already running)"}`
    : s.error || "Starting the Revivo engine…";
  $("btn-restart").hidden = !s.error;
  setBusy(busy ? $("busy").textContent : "");
  if (s.ready) {
    refreshPhone();
    invoke("versions").then((v) => {
      const t = versionText(v);
      $("version").textContent = t.text;
      $("version").classList.toggle("warn", t.mismatch);
    }).catch(() => {});
  }
}

async function refreshPhone() {
  if (!engineReady || busy) return;
  try {
    const d = await invoke("devices");
    const p = phoneState(d);
    renderHelp(phoneHelp(d));
    $("phone").textContent = p.text;
    $("phone").classList.toggle("connected", p.connected);
    $("btn-adb").hidden = !p.needsAdb;
    renderPicker(p);
  } catch (err) {
    $("phone").textContent = String(err);
    $("phone").classList.remove("connected");
  }
}

// ---- CHECK + Advice -----------------------------------------------------------------------------

function feedbackButtons(action) {
  const note = el("span", { class: "thanks" });
  const send = async (accepted, me, other) => {
    me.disabled = other.disabled = true;
    try {
      await invoke("feedback", { action, accepted });
      note.textContent = accepted ? "Thanks — ranked higher next time." : "Thanks — ranked lower next time.";
    } catch (err) {
      note.textContent = String(err);
      me.disabled = other.disabled = false;
    }
  };
  const up = el("button", { class: "small", title: "Useful suggestion" }, "👍");
  const down = el("button", { class: "small", title: "Not useful" }, "👎");
  up.addEventListener("click", () => send(true, up, down));
  down.addEventListener("click", () => send(false, down, up));
  return [up, down, note];
}

function adviceCard(advice, err) {
  const card = el("section", { class: "card" }, el("h2", {}, "Advice (worked out on this computer)"));
  if (err) {
    card.append(el("p", { class: "warn" }, String(err)));
    return card;
  }
  const findings = sortFindings(advice.findings);
  if (!findings.length) {
    card.append(el("p", {}, "No problems found."));
    return card;
  }
  card.append(
    el("ul", { class: "plain" },
      findings.map((f) =>
        el("li", {}, el("span", { class: `sev ${f.severity}` }, f.severity), el("span", { class: "grow" }, f.title), el("span", { class: "why" }, f.evidence)),
      ),
    ),
  );
  const sugg = topSuggestions(advice);
  if (sugg.length) {
    card.append(
      el("h2", { style: "margin-top:14px" }, "Best fixes first"),
      el("p", { class: "muted" }, "FIX asks before changing anything. Tell the advisor which suggestions help:"),
      el("ol", { class: "plain" },
        sugg.map((s) =>
          el("li", {},
            el("span", { class: "grow" }, el("b", {}, s.title), el("br"), el("span", { class: "why" }, s.why)),
            el("span", { class: "tag" }, s.risk),
            s.reversible ? null : el("span", { class: "tag" }, "can't undo"),
            ...feedbackButtons(s.action),
          ),
        ),
      ),
    );
  }
  for (const h of advice.hints || []) card.append(el("p", { class: "muted" }, `Tip: ${h}`));
  return card;
}

export function renderCheck(r, advice, adviceErr, saved, text, previous) {
  const cls = scoreClass(r.score);
  const change = scoreChange(r.score, previous);
  const head = el("section", { class: "card grid" },
    el("div", { class: "score" }, el("div", { class: `n ${cls}` }, r.score ?? "?"), el("div", { class: "muted" }, "score / 100"),
      change ? el("div", { class: `change ${change.cls}` }, change.text) : null),
    el("div", {},
      el("h2", {}, phoneLine(r.device)),
      r.device && r.device.brand_status ? el("p", { class: "muted" }, `Support: ${r.device.brand_status}`) : null,
      el("table", { class: "rows" },
        reportRows(r).map(([k, v, warn]) => el("tr", {}, el("td", {}, k), el("td", { class: warn ? "warn" : null }, v))),
      ),
    ),
  );
  const quirks = (r.quirks || []).map((q) => el("p", { class: "muted" }, `Note for this brand: ${q}`));
  const apps = topApps(r);
  const big = el("section", { class: "card" }, el("h2", {}, "Biggest apps"),
    apps.length
      ? el("table", { class: "rows" }, apps.map(([p, s]) => el("tr", {}, el("td", {}, s), el("td", {}, p))))
      : el("p", { class: "muted" }, "unavailable"));
  const note = saved
    ? el("div", { class: "saved-row" }, el("p", { class: "muted saved", id: "saved-note" }, `Report saved: ${saved}`),
        text ? copyButton(text) : null)
    : null;
  show(head, ...quirks, adviceCard(advice, adviceErr), big, note);
}

async function doCheck() {
  setBusy("Checking the phone…");
  try {
    const res = await invoke("checkup"); // one read of the phone gives CHECK and Advice
    const r = res.report;
    $("phone").textContent = phoneLine(r.device) || $("phone").textContent;
    renderCheck(r, res.advice, res.advice ? null : "Advice unavailable for this check.", res.saved, res.text, res.previous);
    invoke("data_folder").then((dir) => {
      const n = document.getElementById("saved-note");
      if (dir && n) n.textContent = `Report saved: ${dir}/reports/${res.saved}`;
    }).catch(() => {});
  } catch (err) {
    show(errorCard("CHECK failed", err));
  } finally {
    setBusy("");
  }
}

// ---- confirm dialog -----------------------------------------------------------------------------

/** Modal yes/no. Resolves true only if the user presses the OK button. */
export function ask(title, text, okLabel = "OK", danger = false, notice = false) {
  const d = $("ask");
  $("ask-no").hidden = notice;
  $("ask-title").textContent = title;
  $("ask-text").textContent = text;
  $("ask-yes").textContent = okLabel;
  $("ask-yes").classList.toggle("danger", danger);
  d.returnValue = "no";
  return new Promise((resolve) => {
    d.addEventListener("close", () => resolve(d.returnValue === "yes"), { once: true });
    d.showModal();
    (notice ? $("ask-yes") : $("ask-no")).focus();
  });
}

// ---- jobs with live log -------------------------------------------------------------------------

let logSink = null;
listen("job-log", (e) => {
  if (logSink) {
    logSink.textContent += e.payload.line + "\n";
    logSink.scrollTop = logSink.scrollHeight;
  }
});

/** Run a FIX / UNDO / clean command, showing its log live, then its step results. */
let progressSink = null;

async function runJob(title, label, cmd, args) {
  const log = el("pre", { class: "log" });
  const bar = el("progress", { class: "job-bar", max: 1, value: 0, hidden: true, "aria-label": `${title} progress` });
  const count = el("span", { class: "muted job-count" });
  const card = el("section", { class: "card" }, el("div", { class: "card-head" }, el("h2", {}, title), count), bar, log);
  show(card);
  logSink = log;
  progressSink = { bar, count };
  setBusy(label);
  try {
    const job = await invoke(cmd, args);
    const results = job.results || [];
    const head = job.status === "error" ? "Stopped with an error — see the log above." : `Done: ${stepSummary(results) || "nothing to do"}.`;
    card.append(
      el("h2", { style: "margin-top:14px" }, head),
      results.length
        ? el("ul", { class: "plain result" },
            results.map((r) =>
              el("li", {}, el("span", { class: `st ${r.status}` }, r.status), el("span", { class: "grow" }, r.name),
                r.status === "ok" ? null : el("span", { class: "why" }, r.detail)),
            ),
          )
        : null,
      cmd === "setup_adb" ? null : el("p", { class: "muted" }, "Run CHECK again to see what changed; the advisor learns from it."),
    );
  } catch (err) {
    card.append(el("p", { class: "warn" }, String(err)));
  } finally {
    logSink = null;
    progressSink = null;
    setBusy("");
  }
}

listen("job-progress", (e) => {
  if (!progressSink) return;
  const { done, total } = e.payload;
  progressSink.bar.hidden = false;
  progressSink.bar.max = total;
  progressSink.bar.value = done;
  progressSink.count.textContent = `Step ${Math.min(done + 1, total)} of ${total}`;
  if (done >= total) progressSink.count.textContent = `${total} of ${total} done`;
});

// ---- FIX ----------------------------------------------------------------------------------------

function pickRow(checked, onchange, ...kids) {
  const box = el("input", { type: "checkbox", checked });
  box.addEventListener("change", () => onchange(box));
  return el("label", { class: "pick" }, box, el("span", { class: "grow" }, ...kids));
}

/** "All" and "None" buttons that tick or untick every row in `rows` (labels made by pickRow). */
function allNone(rows) {
  const set = (on) => () => {
    for (const r of rows) {
      const box = r.querySelector("input");
      if (box.checked !== on) {
        box.checked = on;
        box.dispatchEvent(new Event("change"));
      }
    }
  };
  return el("span", { class: "all-none" },
    el("button", { class: "small", onclick: set(true) }, "All"),
    el("button", { class: "small", onclick: set(false) }, "None"));
}

export function renderFix(plan) {
  const pkgs = new Set(plan.ticked.map((c) => c.package));
  const acts = new Set((plan.actions || []).map((a) => a.id));
  const sum = el("span", { class: "sum" });
  const apply = el("button", { class: "primary" }, "Apply FIX…");
  const refresh = () => {
    const body = buildFixBody(plan, pkgs, acts);
    sum.textContent = `${fixSummary(body)} · ${plural(body.actions.length, "speed-up")}`;
    apply.disabled = isBusy() || (!body.remove.length && !body.restrict.length && !body.actions.length);
  };
  const appRow = (c) =>
    pickRow(pkgs.has(c.package), (box) => {
      box.checked ? pkgs.add(c.package) : pkgs.delete(c.package);
      refresh();
    },
    el("b", {}, `${verb(c.action)}: `), el("span", { class: "pkg" }, c.package),
    c.description ? el("span", { class: "why" }, ` — ${c.description.slice(0, 110)}`) : null,
    c.warning ? el("div", { class: "w" }, `⚠ ${c.warning}`) : null);
  const section = (title, list) => {
    const rows = list.map(appRow);
    return el("section", { class: "card" },
      el("div", { class: "card-head" }, el("h2", {}, `${title} (${list.length})`), rows.length > 1 ? allNone(rows) : null),
      rows.length ? rows : el("p", { class: "muted" }, "(none)"));
  };

  apply.addEventListener("click", async () => {
    const body = buildFixBody(plan, pkgs, acts);
    if (await ask("Apply fixes?", fixConfirmText(body, plan), "Apply")) {
      await runJob("FIX", "Fixing… keep the phone connected", "fix", { body });
    }
  });

  show(
    el("p", { class: "muted" },
      "Ticked = recommended for this phone. Optional apps: tick only if you are sure you don't use them. " +
      "Every app and setting change can be undone with UNDO."),
    section("Recommended", plan.ticked),
    section("Optional", plan.unticked),
    el("section", { class: "card" }, el("h2", {}, "Speed-ups"),
      (plan.actions || []).length
        ? plan.actions.map((a) =>
            pickRow(true, (box) => {
              box.checked ? acts.add(a.id) : acts.delete(a.id);
              refresh();
            }, el("b", {}, a.title), " ", el("span", { class: "tag" }, a.risk)))
        : el("p", { class: "muted" }, "This engine version doesn't list speed-ups; update Revivo.")),
    el("div", { class: "bar" }, sum, apply),
  );
  refresh();
}

async function doFix() {
  setBusy("Reading the app list…");
  try {
    const plan = await invoke("plan");
    setBusy("");
    renderFix(plan);
  } catch (err) {
    setBusy("");
    show(errorCard("FIX", err));
  }
}

// ---- UNDO ---------------------------------------------------------------------------------------

async function doUndo() {
  if (await ask("Undo?", "Restore every app and setting Revivo changed?", "Undo")) {
    await runJob("UNDO", "Restoring…", "undo", {});
  }
}

// ---- DEEP CLEAN ---------------------------------------------------------------------------------

export function renderClean(items) {
  const picked = new Set(items.map((i) => i.path));
  const sum = el("span", { class: "sum" });
  const del = el("button", { class: "primary" }, "Delete selected…");
  const refresh = () => {
    const n = cleanPaths(items, picked).length;
    sum.textContent = `${n} of ${items.length} selected · ${sizeText(cleanTotal(items, picked))}`;
    del.disabled = isBusy() || n === 0;
  };
  del.addEventListener("click", async () => {
    const paths = cleanPaths(items, picked);
    const total = sizeText(cleanTotal(items, picked));
    const msg = `Delete ${plural(paths.length, "item")} (${total})?\n\nDeleted files can't be restored (UNDO does not cover deep clean).`;
    if (await ask("Delete?", msg, "Delete", true)) {
      await runJob("DEEP CLEAN", "Deleting…", "deepclean_clean", { paths });
    }
  });
  show(
    el("p", { class: "muted" },
      "These are caches, thumbnails, logs and leftovers of removed apps. Your photos, videos, WhatsApp media, " +
      "downloads, documents and music are never included."),
    (() => {
      const rows = items.map((i) =>
        pickRow(true, (box) => {
          box.checked ? picked.add(i.path) : picked.delete(i.path);
          refresh();
        }, el("span", { class: "size" }, sizeText(i.kb)), "  ", el("span", { class: "tag" }, KIND_LABEL[i.kind] || i.kind), " ",
        el("span", { class: "pkg" }, i.path)));
      return el("section", { class: "card" },
        el("div", { class: "card-head" }, el("h2", {}, "Found"), rows.length > 1 ? allNone(rows) : null), rows);
    })(),
    el("div", { class: "bar" }, sum, del),
  );
  refresh();
}

async function doClean() {
  setBusy("Scanning for junk…");
  try {
    const items = await invoke("deepclean_scan");
    setBusy("");
    if (!items.length) show(el("section", { class: "card" }, el("h2", {}, "Deep clean"), el("p", {}, "Nothing to clean.")));
    else renderClean(items);
  } catch (err) {
    setBusy("");
    show(errorCard("DEEP CLEAN", err));
  }
}

// ---- REPORTS ----------------------------------------------------------------------------------

export function renderReport(name, text) {
  show(
    el("div", { class: "bar top-bar" },
      el("button", { class: "small", onclick: doReports }, "← All reports"),
      el("span", { class: "sum" }, reportLabel(name)), copyButton(text)),
    el("section", { class: "card" }, el("pre", { class: "log report" }, text)),
  );
}

async function openReport(name) {
  try {
    const r = await invoke("report_text", { name });
    renderReport(r.name, r.text);
  } catch (err) {
    show(errorCard("Report", err));
  }
}

async function doReports() {
  try {
    const names = newestFirst(await invoke("reports"));
    const dir = await invoke("data_folder").catch(() => null);
    show(
      el("section", { class: "card" },
        el("h2", {}, `Saved reports (${names.length})`),
        dir ? el("div", { class: "saved-row" }, el("p", { class: "muted saved" }, `Folder: ${dir}/reports`),
          el("button", { class: "small", onclick: () => invoke("open_data_folder", { sub: "reports" })
            .catch((err) => ask("Open folder", String(err), "OK", false, true)) }, "Open folder")) : null,
        names.length
          ? el("ul", { class: "plain reports" },
              names.map((n) => el("li", {}, el("button", { class: "link", onclick: () => openReport(n) }, reportLabel(n)))))
          : el("p", { class: "muted" }, "No reports yet. Every CHECK, FIX, UNDO and DEEP CLEAN saves one.")),
    );
  } catch (err) {
    show(errorCard("Reports", err));
  }
}

// ---- HISTORY ----------------------------------------------------------------------------------

/** An SVG element (el() makes HTML ones). */
function svg(tag, attrs = {}, ...kids) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  for (const kid of kids.flat(Infinity)) if (kid) e.append(kid);
  return e;
}

function scoreChart(points) {
  const W = 640, H = 200, PAD = 22;
  const line = scoreLine(points, W, H, PAD);
  const grid = [100, 50, 0].map((v) => {
    const y = PAD + ((100 - v) * (H - 2 * PAD)) / 100;
    return [svg("line", { x1: PAD, x2: W - PAD, y1: y, y2: y, class: "grid" }),
      svg("text", { x: 2, y: y + 4, class: "axis" }, String(v))];
  });
  const dots = line.map(([x, y, p]) =>
    svg("circle", { cx: x, cy: y, r: 4, class: `dot ${scoreClass(p.score)}` },
      svg("title", {}, `${shortWhen(p.at)} · score ${p.score}`)));
  return svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img",
    "aria-label": `Score over ${line.length} checks` },
    grid,
    line.length > 1 ? svg("polyline", { points: line.map(([x, y]) => `${x},${y}`).join(" "), class: "line" }) : null,
    dots);
}

const pct = (v) => (typeof v === "number" ? `${Math.round(v)}%` : "–");

async function doHistory() {
  try {
    const h = await invoke("history");
    if (!h.points.length) {
      return show(el("section", { class: "card" }, el("h2", {}, "History"),
        el("p", { class: "muted" }, "Run CHECK on a phone first. Every CHECK adds a point here, so you can see FIX helping over time.")));
    }
    const rows = [...h.points].reverse().map((p) =>
      el("tr", {}, el("td", {}, shortWhen(p.at)), el("td", { class: `num ${scoreClass(p.score)}` }, p.score ?? "–"),
        el("td", { class: "num" }, pct(p.storage_pct)), el("td", { class: "num" }, pct(p.ram_free_pct)),
        el("td", { class: "num" }, pct(p.battery_capacity_pct)), el("td", { class: "num" }, p.bloat)));
    show(
      el("section", { class: "card" },
        el("h2", {}, `Score over time (${plural(h.points.length, "check")})`), scoreChart(h.points)),
      el("section", { class: "card" },
        el("table", { class: "history" },
          el("thead", {}, el("tr", {}, ...["When", "Score", "Storage used", "RAM free", "Battery capacity", "Removable apps"]
            .map((t) => el("th", {}, t)))),
          el("tbody", {}, rows))),
    );
  } catch (err) {
    show(errorCard("History", err));
  }
}

/** Fill the start screen's help card (it is gone once another screen is shown). */
function renderHelp(h) {
  const box = document.getElementById("phone-help");
  if (!box) return;
  box.hidden = !h;
  if (h) box.replaceChildren(el("h2", {}, h.title), el("ul", {}, h.steps.map((s) => el("li", {}, s))));
}

// ---- choosing a phone -------------------------------------------------------------------------

function renderPicker(p) {
  const pick = $("phone-pick");
  pick.hidden = p.choices.length === 0;
  if (pick.hidden) return;
  pick.replaceChildren(
    ...(p.chosen ? [] : [el("option", { value: "" }, "Pick a phone…")]),
    ...p.choices.map((c) => el("option", { value: c.serial, selected: c.serial === p.chosen }, c.label)),
  );
}

async function doPick() {
  const serial = $("phone-pick").value;
  if (!serial) return;
  try {
    await invoke("select_phone", { serial });
    show(el("p", { class: "muted" }, `Working on ${serial}. Press CHECK.`));
  } catch (err) {
    show(errorCard("Pick a phone", err));
  }
  refreshPhone();
}

// ---- Wi-Fi debugging ---------------------------------------------------------------------------

function wifiSay(text, cls = "") {
  $("wifi-status").textContent = text;
  $("wifi-status").className = `wifi-status ${cls}`;
}

async function wifiPair() {
  const address = $("wifi-pair-addr").value.trim();
  const code = $("wifi-code").value.trim();
  const bad = wifiInputError(address, code);
  if (bad) return wifiSay(bad, "bad");
  wifiSay("Pairing…");
  try {
    await invoke("wireless_pair", { address, code });
    wifiSay("Paired ✓ Now step 2.", "good");
    // the connect port differs from the pairing port, but the IP is the same
    if (!$("wifi-addr").value) $("wifi-addr").value = address.replace(/:\d+$/, ":");
    $("wifi-addr").focus();
  } catch (err) {
    wifiSay(String(err), "bad");
  }
}

async function wifiConnect() {
  const address = $("wifi-addr").value.trim();
  const bad = wifiInputError(address);
  if (bad) return wifiSay(bad, "bad");
  wifiSay("Connecting…");
  try {
    const d = await invoke("wireless_connect", { address });
    wifiSay(`${d.message} ✓`, "good");
    refreshPhone();
    setTimeout(() => $("wifi").close(), 900);
  } catch (err) {
    wifiSay(String(err), "bad");
  }
}

function openWifi() {
  wifiSay("");
  $("wifi").showModal();
  $("wifi-pair-addr").focus();
}

// ---- ADB setup ----------------------------------------------------------------------------------

async function doGetAdb() {
  const msg = "Revivo talks to the phone through Google's ADB (Android platform-tools).\n\n" +
    "Download it now from dl.google.com (~7 MB)? It is saved in Revivo's own folder.";
  if (await ask("Get ADB?", msg, "Download")) {
    await runJob("Get ADB", "Downloading ADB…", "setup_adb", {});
    refreshPhone();
  }
}

// ---- wiring -----------------------------------------------------------------------------------

$("btn-check").addEventListener("click", doCheck);
$("btn-fix").addEventListener("click", doFix);
$("btn-undo").addEventListener("click", doUndo);
$("btn-clean").addEventListener("click", doClean);
$("btn-adb").addEventListener("click", doGetAdb);
$("btn-reports").addEventListener("click", doReports);
$("btn-history").addEventListener("click", doHistory);
$("phone-pick").addEventListener("change", doPick);
$("btn-wifi").addEventListener("click", openWifi);
$("wifi-pair").addEventListener("click", wifiPair);
$("wifi-connect").addEventListener("click", wifiConnect);
$("wifi-form").addEventListener("submit", (e) => {
  // Enter in a field "submits" with the first submit button (Close); run that field's step instead.
  const f = document.activeElement;
  if (!f || f.tagName !== "INPUT") return;
  e.preventDefault();
  if (f === $("wifi-addr")) wifiConnect();
  else wifiPair();
});
$("btn-restart").addEventListener("click", async () => {
  $("btn-restart").hidden = true;
  applyEngine({ ready: false, error: null });
  try {
    applyEngine(await invoke("restart_engine"));
  } catch (err) {
    applyEngine({ ready: false, error: String(err) });
  }
});

document.addEventListener("keydown", (e) => {
  const id = shortcutFor(e);
  if (!id || $("ask").open || $("wifi").open) return;
  e.preventDefault();
  const b = $(id);
  if (!b.disabled) b.click();
});

listen("engine", (e) => applyEngine(e.payload));
listen("close-blocked", () =>
  ask("Please wait", "Revivo is still changing the phone. Close it when this job has finished, " +
    "otherwise the phone may be left half-fixed.", "OK", false, true));
invoke("engine_status").then(applyEngine);
setInterval(refreshPhone, 5000);
setBusy("");
