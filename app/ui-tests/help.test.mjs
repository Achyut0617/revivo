import { test } from "node:test";
import assert from "node:assert/strict";

import { phoneHelp } from "../ui/logic.js";

const dev = (state) => ({ serial: null, message: "", adb: true, devices: [{ serial: "A", state }] });

test("help matches what adb sees", () => {
  assert.match(phoneHelp(dev("unauthorized")).title, /waiting for you/);
  assert.match(phoneHelp(dev("no permissions")).steps[0], /android-sdk-platform-tools-common/);
  assert.match(phoneHelp(dev("offline")).title, /not answering/);
  assert.match(phoneHelp({ serial: null, adb: true, devices: [] }).steps.join(" "), /data cable/);
});

test("no help when a phone is connected, ADB is missing (Get ADB shows instead) or unknown", () => {
  assert.equal(phoneHelp({ serial: "A", devices: [{ serial: "A", state: "device" }] }), null);
  assert.equal(phoneHelp({ serial: null, adb: false, devices: [] }), null);
  assert.equal(phoneHelp(null), null);
  assert.equal(phoneHelp({ serial: null, adb: true, devices: [{ serial: "A", state: "device" }, { serial: "B", state: "device" }] }), null);
});
