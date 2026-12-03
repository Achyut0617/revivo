import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { gb, phoneLine, phoneState, plural, reportRows, versionText, scoreClass, sizeText, sortFindings, topApps, topSuggestions } from "../ui/logic.js";

const fixture = (n) => JSON.parse(readFileSync(new URL(`../core/tests/fixtures/${n}`, import.meta.url)));

test("sizeText matches the Tkinter app", () => {
  assert.equal(sizeText(100), "100 KB");
  assert.equal(sizeText(2048), "2.0 MB");
  assert.equal(sizeText(3 * 1024 * 1024), "3.00 GB");
});

test("phone line from a real CHECK report", () => {
  const r = fixture("check.json");
  assert.equal(phoneLine(r.device), "21091116AI · Xiaomi · HyperOS OS1.0.1.0.TGBINXM · Android 13");
  assert.equal(phoneLine(null), "");
  assert.equal(phoneLine({ manufacturer: "samsung", skin: "unknown" }), "unknown model · Samsung");
});

test("report rows say unavailable for missing values and warn on bad ones", () => {
  const rows = Object.fromEntries(reportRows(fixture("check.json")).map(([k, v, w]) => [k, { v, w }]));
  assert.equal(rows.Storage.v, "unavailable / unavailable GB (unavailable)");
  assert.equal(rows["Removable apps"].v, "1");
  assert.equal(rows["Removable apps"].w, true);
  assert.equal(rows.Animations.v, "1x / 1x / 1x");

  const bad = Object.fromEntries(
    reportRows({ storage_used_kb: 9 * 1048576, storage_total_kb: 10 * 1048576, storage_pct: 90, battery_capacity_pct: 46, thermal_status: 0, anim: { a: 0.5 }, bloat_present: [] })
      .map(([k, v, w]) => [k, { v, w }]),
  );
  assert.equal(bad.Storage.v, "9.0 / 10.0 GB (90%)");
  assert.equal(bad.Storage.w, true);
  assert.equal(bad["Battery capacity"].w, true);
  assert.equal(bad["Heat status"].w, false);
  assert.equal(bad.Animations.w, false);
  assert.equal(gb(null), "unavailable");
});

test("score classes", () => {
  assert.equal(scoreClass(99), "good");
  assert.equal(scoreClass(60), "ok");
  assert.equal(scoreClass(10), "bad");
  assert.equal(scoreClass(null), "unknown");
});

test("biggest apps largest first in MB", () => {
  const r = { top_apps: [["a", 5 * 1048576], ["b", 900 * 1048576]] };
  assert.deepEqual(topApps(r), [["b", "900 MB"], ["a", "5 MB"]]);
  assert.deepEqual(topApps({}), []);
});

test("findings high first, suggestions keep engine ranking", () => {
  const f = sortFindings([{ id: "a", severity: "low" }, { id: "b", severity: "high" }, { id: "c", severity: "low" }]);
  assert.deepEqual(f.map((x) => x.id), ["b", "a", "c"]);
  const a = fixture("advice.json");
  assert.deepEqual(topSuggestions(a).map((s) => s.action), ["anim_half", "remove"]);
  assert.deepEqual(topSuggestions(a, 1).length, 1);
  assert.deepEqual(topSuggestions(null), []);
});

test("phone state asks for ADB only when the engine says it is missing", () => {
  assert.deepEqual(phoneState({ serial: null, message: "ADB is not installed yet.", adb: false }),
    { text: "ADB is not installed yet.", connected: false, needsAdb: true, choices: [], chosen: "" });
  assert.deepEqual(phoneState({ serial: "abc", message: "Connected (abc)", adb: true }),
    { text: "Connected (abc)", connected: true, needsAdb: false, choices: [], chosen: "abc" });
  assert.equal(phoneState({ serial: null, message: "No phone" }).needsAdb, false); // older engine
});

test("version text warns only when app and engine differ", () => {
  assert.deepEqual(versionText({ app: "1.0.0", engine: "1.0.0" }), { text: "Revivo 1.0.0", mismatch: false });
  assert.equal(versionText({ app: "1.0.0", engine: "0.9.0" }).mismatch, true);
  assert.match(versionText({ app: "1.0.0", engine: "0.9.0" }).text, /reinstall/);
  assert.deepEqual(versionText({ app: "1.0.0", engine: null }), { text: "Revivo 1.0.0", mismatch: false });
  assert.equal(versionText(null).text, "");
});

test("plural counts read right", () => {
  assert.equal(plural(1, "item"), "1 item");
  assert.equal(plural(2, "speed-up"), "2 speed-ups");
  assert.equal(plural(0, "app"), "0 apps");
});

test("phone picker lists only ready phones, and only when there are two or more", () => {
  const two = { serial: null, message: "2 phones connected.", adb: true, devices: [
    { serial: "A", state: "device", model: "Redmi Note 11T" }, { serial: "B", state: "device" },
    { serial: "C", state: "unauthorized" }] };
  assert.deepEqual(phoneState(two).choices, [{ serial: "A", label: "Redmi Note 11T (A)" }, { serial: "B", label: "B" }]);
  assert.equal(phoneState(two).chosen, "");
  assert.equal(phoneState({ ...two, serial: "B" }).chosen, "B");
  const one = { serial: "A", message: "Connected (A)", devices: [{ serial: "A", state: "device" }, { serial: "C", state: "offline" }] };
  assert.deepEqual(phoneState(one).choices, []);
});
