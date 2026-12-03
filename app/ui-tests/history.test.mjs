import { test } from "node:test";
import assert from "node:assert/strict";

import { scoreLine, shortWhen } from "../ui/logic.js";

test("score line spans the width, 100 at the top, 0 at the bottom", () => {
  const pts = [{ score: 100 }, { score: 50 }, { score: 0 }];
  assert.deepEqual(scoreLine(pts, 216, 116, 8).map(([x, y]) => [x, y]), [[8, 8], [108, 58], [208, 108]]);
});

test("missing scores are skipped and one point sits in the middle", () => {
  assert.equal(scoreLine([{ score: null }, { score: 40 }, {}], 200, 100).length, 1);
  const [[x]] = scoreLine([{ score: 40 }], 200, 100);
  assert.equal(x, 100);
  assert.deepEqual(scoreLine([], 200, 100), []);
  assert.equal(scoreLine([{ score: 140 }], 100, 100, 0)[0][1], 0); // clamped
});

test("short dates", () => {
  assert.equal(shortWhen("2026-12-03T10:15:00"), "3 Dec, 10:15");
  assert.equal(shortWhen("nonsense"), "nonsense");
  assert.equal(shortWhen(undefined), "");
});
