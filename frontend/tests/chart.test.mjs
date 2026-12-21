import test from "node:test";
import assert from "node:assert/strict";
import { chartFor } from "../lib/chart.ts";

const chart = (columns, rows, extra = {}) =>
  chartFor({ rows: [], tables: [{ columns, rows, ...extra }] });

test("schedule odds use signed gaps, with season in the caption", () => {
  const result = chart(["Team", "Actual wins", "Expected wins", "10th pct wins", "90th pct wins", "Perfect season %", "Win gap"],
    [["A", 2, 3, 1, 4, 0, -1], ["B", 4, 3, 1, 4, 0, 1]], { title: "2026 · Random schedules" });
  assert.match(result.title, /2026/);
  assert.deepEqual(result.series, [{ name: "Win gap", values: [-1, 1] }]);
});

test("pair comparable scores, and order weekly observations", () => {
  const result = chart(["Week", "Actual points", "Adjusted points", "Wins"], [[2, 80, 90, 0], [1, 70, 75, 1]]);
  assert.deepEqual(result.labels, ["W1", "W2"]);
  assert.deepEqual(result.series.map(s => s.values), [[70, 80], [75, 90]]);
});

test("separate teams and preserve missing observations", () => {
  const result = chart(["Team", "Week", "Score"], [["A", 1, 5], ["B", 2, 6], ["A", 3, 7], ["B", 3, 8]]);
  assert.deepEqual(result.series.map(s => s.values), [[5, null, 7], [null, 6, 8]]);
});

test("avoid incomplete or ambiguous comparisons", () => {
  assert.equal(chart(["Team", "Points"], [["A", 1], ["B", 2]], { truncated: true }), undefined);
  assert.equal(chart(["Week", "Year", "Points"], [[1, 2025, 1], [2, 2026, 2]]), undefined);
  assert.equal(chart(["Team", "Points"], [["A", 1], ["A", 2]]), undefined);
  assert.equal(chart(["Team", "Points rank"], [["A", 1], ["B", 2]]), undefined);
});

