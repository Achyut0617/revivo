import { test } from "node:test";
import assert from "node:assert/strict";

import { newestFirst, reportLabel } from "../ui/logic.js";

test("report labels read like dates", () => {
  assert.equal(reportLabel("20261202-101500-check.txt"), "2 Dec 2026, 10:15 · CHECK");
  assert.equal(reportLabel("20260105-090102-deepclean.txt"), "5 Jan 2026, 09:01 · DEEP CLEAN");
  assert.equal(reportLabel("20260105-090102-other.txt"), "5 Jan 2026, 09:01 · OTHER");
  assert.equal(reportLabel("notes.txt"), "notes.txt");
  assert.equal(reportLabel("20261302-101500-check.txt"), "20261302-101500-check.txt");
});

test("newest report first, input untouched", () => {
  const names = ["20261201-080000-fix.txt", "20261202-101500-check.txt", "20261130-235959-check.txt"];
  assert.deepEqual(newestFirst(names), ["20261202-101500-check.txt", "20261201-080000-fix.txt", "20261130-235959-check.txt"]);
  assert.equal(names[0], "20261201-080000-fix.txt");
});
