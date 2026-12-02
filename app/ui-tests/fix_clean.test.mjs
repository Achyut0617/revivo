import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { buildFixBody, cleanPaths, cleanTotal, fixConfirmText, fixSummary, sizeText, stepSummary, verb } from "../ui/logic.js";

const fixture = (n) => JSON.parse(readFileSync(new URL(`../core/tests/fixtures/${n}`, import.meta.url)));

const plan = {
  ticked: [{ package: "com.a", action: "remove" }, { package: "com.r", action: "restrict" }],
  unticked: [{ package: "com.opt", action: "remove", warning: "Needed by com.x" }],
  actions: [{ id: "anim_half", title: "Animations 0.5x" }, { id: "fstrim", title: "Trim storage" }],
};

test("fixSummary matches the Tkinter wording", () => {
  assert.equal(fixSummary({ remove: ["a"], restrict: [] }), "1 app will be removed, 0 restricted");
  assert.equal(fixSummary({ remove: ["a", "b"], restrict: ["c"] }), "2 apps will be removed, 1 restricted");
  assert.equal(verb("restrict"), "Stop in background");
});

test("fix body keeps the engine's action per package and drops anything not offered", () => {
  const body = buildFixBody(plan, new Set(["com.r", "com.a", "com.android.phone"]), new Set(["fstrim", "rm_rf_everything", "anim_half"]));
  assert.deepEqual(body, { remove: ["com.a"], restrict: ["com.r"], actions: ["anim_half", "fstrim"] });
  assert.deepEqual(buildFixBody(plan, new Set(), new Set()), { remove: [], restrict: [], actions: [] });
});

test("fix body from the real /plan fixture", () => {
  const p = fixture("plan.json");
  const body = buildFixBody(p, new Set(p.ticked.map((c) => c.package)), new Set(p.actions.map((a) => a.id)));
  assert.deepEqual(body.remove, ["com.miui.msa.global"]);
  assert.deepEqual(body.actions, ["anim_half", "trim_caches", "fstrim", "recompile"]);
});

test("confirm text lists apps, caps at 25, names actions, promises undo", () => {
  const t = fixConfirmText({ remove: ["com.a"], restrict: ["com.r"], actions: ["anim_half"] }, plan);
  assert.match(t, /^1 app will be removed, 1 restricted\./);
  assert.match(t, /Remove: com\.a\nStop in background: com\.r/);
  assert.match(t, /Also: Animations 0\.5x\./);
  assert.match(t, /undone with UNDO/);
  const many = { remove: Array.from({ length: 30 }, (_, i) => `p${i}`), restrict: [], actions: [] };
  const m = fixConfirmText(many, plan);
  assert.match(m, /… and 5 more/);
  assert.ok(!m.includes("p29"));
  assert.match(fixConfirmText({ remove: [], restrict: [], actions: [] }, plan), /\(no apps\)[\s\S]*No other changes\./);
});

test("step summary like format_steps", () => {
  assert.equal(stepSummary(fixture("job_done.json").results), "4 ok");
  assert.equal(stepSummary([{ status: "failed" }, { status: "ok" }, { status: "blocked" }]), "1 ok, 1 failed, 1 blocked");
  assert.equal(stepSummary(null), "");
});

test("deep clean sends only scanned, picked paths", () => {
  const items = fixture("scan.json").concat([{ path: "/sdcard/DCIM/.thumbnails", kb: 2048, kind: "thumbnails" }]);
  const picked = new Set(["/sdcard/DCIM/.thumbnails", "/sdcard/DCIM/Camera", "/sdcard/Android/data/com.x/cache"]);
  assert.deepEqual(cleanPaths(items, picked), ["/sdcard/Android/data/com.x/cache", "/sdcard/DCIM/.thumbnails"]);
  assert.equal(sizeText(cleanTotal(items, picked)), "2.1 MB");
  assert.equal(cleanTotal(items, new Set()), 0);
});
