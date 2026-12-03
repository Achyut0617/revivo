import { test } from "node:test";
import assert from "node:assert/strict";

import { shortcutFor } from "../ui/logic.js";

const key = (code, mods = {}) => ({ code, key: code.slice(3).toLowerCase(), altKey: true, ...mods });

test("Alt+letter maps to the main buttons", () => {
  assert.equal(shortcutFor(key("KeyH")), "btn-history");
  assert.equal(shortcutFor(key("KeyC")), "btn-check");
  assert.equal(shortcutFor(key("KeyF")), "btn-fix");
  assert.equal(shortcutFor(key("KeyU")), "btn-undo");
  assert.equal(shortcutFor(key("KeyD")), "btn-clean");
  assert.equal(shortcutFor(key("KeyR")), "btn-reports");
});

test("layout-independent: uses the physical key, not the typed character", () => {
  assert.equal(shortcutFor({ code: "KeyC", key: "ç", altKey: true }), "btn-check");
});

test("no shortcut without Alt, with other modifiers, on repeat or for other keys", () => {
  assert.equal(shortcutFor(key("KeyC", { altKey: false })), null);
  assert.equal(shortcutFor(key("KeyC", { ctrlKey: true })), null);
  assert.equal(shortcutFor(key("KeyC", { metaKey: true })), null);
  assert.equal(shortcutFor(key("KeyC", { shiftKey: true })), null);
  assert.equal(shortcutFor(key("KeyC", { repeat: true })), null);
  assert.equal(shortcutFor(key("KeyX")), null);
});
