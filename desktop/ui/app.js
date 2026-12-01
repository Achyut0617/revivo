// Revivo desktop UI. Every engine call goes through a Tauri command; this page never sees the
// engine's port or token. All text from the engine is inserted with textContent (no innerHTML).

import { phoneLine, reportRows, scoreClass, sortFindings, topApps, topSuggestions } from "./logic.js";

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
  if (s.ready) refreshPhone();
}

async function refreshPhone() {
  if (!engineReady || busy) return;
  try {
    const d = await invoke("devices");
    $("phone").textContent = d.message;
    $("phone").classList.toggle("connected", Boolean(d.serial));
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

export function renderCheck(r, advice, adviceErr) {
  const cls = scoreClass(r.score);
  const head = el("section", { class: "card grid" },
    el("div", { class: "score" }, el("div", { class: `n ${cls}` }, r.score ?? "?"), el("div", { class: "muted" }, "score / 100")),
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
  show(head, ...quirks, adviceCard(advice, adviceErr), big);
}

async function doCheck() {
  setBusy("Checking the phone…");
  try {
    const r = await invoke("check");
    $("phone").textContent = phoneLine(r.device) || $("phone").textContent;
    let advice = null;
    let adviceErr = null;
    setBusy("Working out advice…");
    try {
      advice = await invoke("advice");
    } catch (err) {
      adviceErr = err;
    }
    renderCheck(r, advice, adviceErr);
  } catch (err) {
    show(errorCard("CHECK failed", err));
  } finally {
    setBusy("");
  }
}

// ---- wiring -----------------------------------------------------------------------------------

$("btn-check").addEventListener("click", doCheck);
$("btn-restart").addEventListener("click", async () => {
  $("btn-restart").hidden = true;
  applyEngine({ ready: false, error: null });
  try {
    applyEngine(await invoke("restart_engine"));
  } catch (err) {
    applyEngine({ ready: false, error: String(err) });
  }
});

listen("engine", (e) => applyEngine(e.payload));
invoke("engine_status").then(applyEngine);
setInterval(refreshPhone, 5000);
setBusy("");
