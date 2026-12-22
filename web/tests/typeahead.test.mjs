// Ranking for short lists (AP exams, majors): exact, then starts with, then word starts, then anywhere.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { rankText } from "../app/search.ts";

const credits = JSON.parse(readFileSync(new URL("../../data/credits.v3.json", import.meta.url)));
const exams = Object.keys(credits.exams);

function suggest(query, labels) {
  return labels
    .map((label, i) => ({ label, i, tier: rankText(query, label) }))
    .filter((m) => m.tier >= 0)
    .sort((a, b) => a.tier - b.tier || a.i - b.i)
    .map((m) => m.label);
}

test("AP exam type-ahead finds exams from a few letters", () => {
  assert.ok(exams.includes("Calculus AB"), "exam names load");
  assert.deepEqual(suggest("calc", exams).slice(0, 2).sort(), ["Calculus AB", "Calculus BC"]);
  assert.equal(suggest("calc ab", exams)[0], "Calculus AB");
  assert.equal(suggest("chem", exams)[0], "Chemistry");
  assert.ok(suggest("phys", exams).every((n) => n.startsWith("Physics")));
  assert.ok(suggest("mech", exams).includes("Physics C: Mechanics"));
  assert.deepEqual(suggest("zzz", exams), []);
});

test("rankText orders exact, prefix, word start, then anywhere", () => {
  assert.equal(rankText("biology", "Biology"), 0);
  assert.equal(rankText("bio", "Biology"), 1);
  assert.equal(rankText("hist states", "United States History"), 2);
  assert.equal(rankText("story", "United States History"), 3);
  assert.equal(rankText("", "Biology"), -1);
  assert.equal(rankText("Español", "Spanish Language and Culture"), -1);
});
