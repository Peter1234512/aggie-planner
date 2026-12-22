// The shared type-ahead (app/Combobox.tsx) gets its matches and highlights
// from app/search.ts. These tests run that logic on the real catalog, with
// fictional names where the request needs professors we don't have.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import {
  ChoiceIndex,
  CourseIndex,
  highlight,
  majorOption,
  professorOption,
  termOption,
} from "../app/search.ts";

const root = new URL("../../", import.meta.url);
const gz = (path) => JSON.parse(gunzipSync(readFileSync(new URL(path, root))).toString("utf8"));
const catalog = gz("data/ucdavis.index.v2.json.gz");
const courses = catalog.courses;
const index = new CourseIndex(courses);
const marked = (query, text) =>
  highlight(query, text)
    .map((p) => (p.hit ? "[" + p.text + "]" : p.text))
    .join("");

test("v finds VEN classes from the first letter", () => {
  const found = index.search("v", undefined, 8);
  assert.equal(found[0].split(" ")[0], "VEN");
  assert.ok(found.slice(0, 4).every((c) => c.startsWith("VEN ")), found.join(", "));
  assert.ok(found.every((c) => c.startsWith("V")));
  assert.equal(marked("v", "VEN 003"), "[V]EN 003");
});

test("wine finds VEN 003 and marks the match", () => {
  assert.ok(index.search("wine", undefined, 5).includes("VEN 003"));
  assert.equal(courses["VEN 003"].title, "Introduction to Winemaking");
  assert.equal(marked("wine", "Introduction to Winemaking"), "Introduction to [Wine]making");
  assert.equal(marked("making", "Introduction to Winemaking"), "Introduction to Wine[making]");
});

test("cal finds calculus", () => {
  const top = index.search("cal", undefined, 10);
  const calculus = top.filter((c) => /calculus/i.test(courses[c].title));
  assert.ok(calculus.length >= 8, top.join(", "));
  assert.ok(top.includes("MAT 021A"));
  assert.equal(marked("cal", "Calculus"), "[Cal]culus");
});

test("smi finds professors, name matches before department matches", () => {
  // Fictional names: our section data has no one named Smith.
  const people = new ChoiceIndex([
    professorOption("Lee Park", "Smithsonian Studies", ["HIS 010"]),
    professorOption("Bo Osmith", "History", ["HIS 017A"]),
    professorOption("Jordan Smith", "Statistics", ["STA 013"]),
    professorOption("Ana Smithers", "Mathematics", ["MAT 021A", "MAT 021B", "MAT 022A", "MAT 067"]),
    professorOption("Kim Chu", "Chemistry", ["CHE 002A"]),
  ]);
  const ranked = people.ranked("smi").map((m) => `${m.option.label}:${m.tier}`);
  assert.deepEqual(ranked, ["Jordan Smith:2", "Ana Smithers:2", "Bo Osmith:3", "Lee Park:4"]);
  assert.equal(people.search("jordan smith")[0].label, "Jordan Smith");
  assert.equal(people.search("sta 13")[0].label, "Jordan Smith", "courses they teach are searchable");
  const ana = people.search("ana")[0];
  assert.equal(ana.detail, "Mathematics", "department shows under the name");
  assert.deepEqual(ana.extra, ["MAT 021A, MAT 021B, MAT 022A +1"]);
  assert.equal(marked("smi", "Jordan Smith"), "Jordan [Smi]th");
});

test("professors from the real section list", () => {
  const sections = JSON.parse(readFileSync(new URL("data/sections.v2.json", root), "utf8"));
  const names = new Set();
  for (const term of Object.values(sections.terms))
    for (const rows of Object.values(term))
      for (const row of rows) if (row.instructor && row.instructor !== "TBA") names.add(row.instructor);
  const people = new ChoiceIndex([...names].sort().map((n) => professorOption(n, "")));
  assert.equal(people.search("morr")[0].label, "Benjamin Morris");
  assert.equal(people.search("benjamin m")[0].label, "Benjamin Morris");
  assert.deepEqual(people.search("zzzz"), []);
});

test("majors show their degree and find with or without it", () => {
  const majors = new ChoiceIndex(Object.values(catalog.majors).map((m) => majorOption(m, "Modeled routes")));
  const ds = majors.search("data sci")[0];
  assert.equal(ds.value, "data-science-bs");
  assert.deepEqual(ds.extra, ["B.S.", "Modeled routes"]);
  assert.equal(ds.detail, catalog.majors["data-science-bs"].college);
  assert.equal(majors.search("Data Science B.S.")[0].value, "data-science-bs");
  assert.equal(majors.ranked("Data Science B.S.")[0].tier, 0);
  assert.ok(majors.search("aero").some((o) => o.value === "aerospace-science-engineering-bs"));
});

test("quarters by season, short year or both", () => {
  const terms = ["Fall 2026", "Winter 2027", "Spring 2027", "Summer 2027", "Fall 2027", "Winter 2028"];
  const quarters = new ChoiceIndex(terms.map((t) => termOption(t)));
  const find = (q) => quarters.search(q).map((o) => o.label);
  assert.deepEqual(find("win"), ["Winter 2027", "Winter 2028"]);
  assert.deepEqual(find("win 27"), ["Winter 2027"]);
  assert.deepEqual(find("w27"), ["Winter 2027"]);
  assert.deepEqual(find("2027"), ["Winter 2027", "Spring 2027", "Summer 2027", "Fall 2027"]);
  assert.deepEqual(find("autumn"), []);
});

test("AP exams through the same index", () => {
  const credits = JSON.parse(readFileSync(new URL("data/credits.v3.json", root), "utf8"));
  const exams = new ChoiceIndex(Object.keys(credits.exams).map((n) => ({ value: n, label: n })));
  assert.deepEqual(
    exams.search("calc").map((o) => o.label).slice(0, 2).sort(),
    ["Calculus AB", "Calculus BC"],
  );
  assert.equal(exams.search("calc bc")[0].label, "Calculus BC");
});

test("ranking order: exact, prefix, word start, inside, then other fields", () => {
  const list = new ChoiceIndex([
    { value: "e", label: "Applied Statistics", detail: "Statistics department" },
    { value: "d", label: "Biostatistics" },
    { value: "c", label: "Data and Statistics" },
    { value: "b", label: "Statistics for Biology" },
    { value: "a", label: "Statistics" },
    { value: "f", label: "Economics", detail: "Statistical methods" },
  ]);
  assert.deepEqual(
    list.ranked("statistics").map((m) => [m.option.value, m.tier]),
    [["a", 0], ["b", 1], ["e", 2], ["c", 2], ["d", 3]],
  );
  assert.deepEqual(list.ranked("statistical").map((m) => [m.option.value, m.tier]), [["f", 4]]);
  // Courses: exact code, then codes that start with it, then title words, then inside a word.
  const tiers = index.ranked("sta 13").map((h) => h.tier);
  assert.equal(index.ranked("sta 13")[0].code, "STA 013");
  assert.equal(tiers[0], 0);
  assert.deepEqual(tiers, [...tiers].sort((a, b) => a - b), "tiers never go back down");
  const making = index.ranked("making");
  assert.ok(making.some((h) => h.code === "VEN 003" && h.tier === 3), "inside a word ranks last");
});

test("highlighting keeps accents, zeros and codes typed without spaces", () => {
  assert.equal(marked("calde", "Calderón, Racine"), "[Calde]rón, Racine");
  assert.equal(marked("calderon", "Calderón"), "[Calderón]");
  assert.equal(marked("ven 3", "VEN 003"), "[VEN] [003]");
  assert.equal(marked("ven3", "VEN 003"), "[VEN 003]");
  assert.equal(marked("sta35", "STA 035A"), "[STA 035]A");
  assert.equal(marked("xyz", "VEN 003"), "VEN 003");
  assert.equal(marked("", "VEN 003"), "VEN 003");
});

test("no matches gives an empty list, so the box can say so", () => {
  assert.deepEqual(index.search("xyzzy"), []);
  assert.deepEqual(new ChoiceIndex([{ value: "a", label: "Biology" }]).search("xyz"), []);
});
