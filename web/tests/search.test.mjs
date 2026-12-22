// Course search in the web app (app/search.ts). Run with: npm test
// The shared cases in tests/fixtures/search_cases.json also run against
// backend/find.py, so both apps rank the same way.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { CourseIndex, codeKey, words } from "../app/search.ts";

const root = new URL("../../", import.meta.url);
const gz = (path) => JSON.parse(gunzipSync(readFileSync(new URL(path, root))).toString("utf8"));
const courses = gz("data/ucdavis.index.v2.json.gz").courses;
const geCourses = gz("data/ge.v3.json.gz").courses;
const cases = JSON.parse(readFileSync(new URL("tests/fixtures/search_cases.json", root), "utf8")).cases;
const index = new CourseIndex(courses);
const geCodes = Object.keys(geCourses)
  .filter((code) => geCourses[code].versions.some((v) => v.ge?.length))
  .sort();

test("codes match with or without zeros and spaces", () => {
  for (const text of ["VEN 003", "VEN 3", "ven 003", "ven3", "VEN003", "Ven 03", " ven-3 "]) {
    assert.equal(codeKey(text), "VEN3", text);
  }
  assert.equal(codeKey("STA 035A"), codeKey("sta35a"));
  assert.equal(codeKey("ECS 010"), "ECS10");
  assert.equal(codeKey("STA 100"), "STA100");
  assert.deepEqual(words("Calderón, 003"), ["calderon", "3"]);
});

test("same answers as the Python search for the shared cases", () => {
  for (const c of cases) {
    const ranked = index.ranked(c.query);
    assert.deepEqual(
      ranked.slice(0, c.top.length).map((h) => h.code),
      c.top,
      c.query,
    );
    assert.deepEqual(
      ranked.slice(0, c.tiers.length).map((h) => h.tier),
      c.tiers,
      c.query,
    );
    assert.equal(ranked.length, c.count, c.query);
  }
});

test("winemaking and VEN 3 find VEN 003", () => {
  for (const query of ["winemaking", "Introduction to Winemaking", "intro wine", "VEN 3", "ven 003", "ven3", "VEN003"]) {
    assert.equal(index.search(query)[0], "VEN 003", query);
  }
  assert.ok(index.search("wine").slice(0, 5).includes("VEN 003"));
  assert.equal(index.lookup("ven 3"), "VEN 003");
});

test("every GE course is found first by its code, in any format", () => {
  assert.ok(geCodes.length > 4000);
  const missed = [];
  for (const code of geCodes) {
    const [subject, number] = code.split(" ");
    const short = number.replace(/^0+/, "") || "0";
    for (const query of [code, `${subject} ${short}`, `${subject}${short}`.toLowerCase()]) {
      const first = index.search(query, undefined, 1)[0];
      if (first !== code) missed.push([query, first]);
    }
  }
  assert.deepEqual(missed, []);
});

test("every GE course is found by its title", () => {
  const missed = geCodes.filter((code) => !index.search(courses[code].title).includes(code));
  assert.deepEqual(missed, []);
});
