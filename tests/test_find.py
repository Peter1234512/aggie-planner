"""Every GE course can be found and added from every course search.

The owner searched for their winemaking class (VEN 003) and couldn't find it:
the GE page only searched inside the area that was picked, and code searches
like "ven3" didn't match. These tests walk the whole GE dataset through the
same search functions the pickers call.
"""
import json
import unittest
from pathlib import Path

from backend import breadth, find, ge_picker, routes
from backend.seed import CATALOG, TERMS
from planner_app import engine

DS = "data-science-bs"
TERM = "Winter 2027"
CASES = json.loads((Path(__file__).parent / "fixtures" / "search_cases.json").read_text())["cases"]
GE_CODES = sorted(code for code, entry in breadth.COURSES.items()
                  if any(v.get("ge") for v in entry["versions"]))


def record(history=(), quarters=None):
    return dict(history=list(history), quarters=quarters or {}, exams=[], external=[], approvals=[],
                currentMajor=DS)


def ge(area, query="", plan=None, term=TERM, limit=40):
    plan = plan or record()
    evaluation = routes.evaluate_selected(CATALOG, plan, DS)
    return ge_picker.options(CATALOG, plan, evaluation, area, term, query, limit=limit)


class Normalizing(unittest.TestCase):
    def test_codes_match_with_or_without_zeros_and_spaces(self):
        for text in ("VEN 003", "VEN 3", "ven 003", "ven3", "VEN003", "Ven 03", " ven-3 "):
            self.assertEqual(find.code_key(text), "VEN3", text)
        self.assertEqual(find.code_key("STA 035A"), find.code_key("sta35a"))
        self.assertEqual(find.code_key("ECS 010"), "ECS10")
        self.assertEqual(find.code_key("STA 100"), "STA100")

    def test_words_fold_accents_and_zeros(self):
        self.assertEqual(find.words("Calderón, 003"), ["calderon", "3"])


class SharedCases(unittest.TestCase):
    """The same cases run in web/tests/search.test.mjs against web/app/search.ts."""

    def test_fixture(self):
        index = find.Index(CATALOG["courses"])
        for case in CASES:
            with self.subTest(query=case["query"]):
                ranked = index.ranked(case["query"])
                self.assertEqual([c for _, c in ranked[:len(case["top"])]], case["top"])
                self.assertEqual([t for t, _ in ranked[:len(case["tiers"])]], case["tiers"])
                self.assertEqual(len(ranked), case["count"])


class Winemaking(unittest.TestCase):
    def test_course_pickers_find_ven_003(self):
        # ui.course_picker (Look up, Grades, Plan add and swap) calls engine.search_courses.
        for query in ("winemaking", "Introduction to Winemaking", "intro wine", "VEN 3", "ven 003", "ven3"):
            with self.subTest(query=query):
                self.assertEqual(engine.search_courses(query)[0], "VEN 003")
        self.assertIn("VEN 003", engine.search_courses("wine")[:5])

    def test_ge_page_finds_ven_003_in_any_area(self):
        for query in ("winemaking", "wine", "VEN 3", "ven 003", "ven3"):
            with self.subTest(query=query):
                result = ge(ge_picker.ANY, query)
                self.assertIn("VEN 003", [o["course"] for o in result["options"]][:5])
        first = ge(ge_picker.ANY, "winemaking")["options"][0]
        self.assertEqual(first["course"], "VEN 003")
        self.assertEqual({g["code"] for g in first["ge"]}, {"SE", "SS"})
        self.assertTrue(first["addable"])

    def test_ge_page_finds_ven_003_in_its_own_areas(self):
        for area in ("SE", "SS"):
            with self.subTest(area=area):
                self.assertEqual(ge(area, "ven3")["options"][0]["course"], "VEN 003")

    def test_wrong_area_says_where_it_counts(self):
        result = ge("AH", "winemaking")
        self.assertEqual(result["options"], [])
        self.assertEqual(result["elsewhere"][0]["course"], "VEN 003")
        self.assertEqual({g["code"] for g in result["elsewhere"][0]["ge"]}, {"SE", "SS"})

    def test_a_search_shows_planned_courses_marked(self):
        plan = record(quarters={"Spring 2027": ["VEN 003"]})
        row = ge(ge_picker.ANY, "winemaking", plan)["options"][0]
        self.assertEqual(row["course"], "VEN 003")
        self.assertEqual(row["status"], "In your plan for Spring 2027")
        self.assertFalse(row["addable"])
        self.assertNotIn("VEN 003", [o["course"] for o in ge("SE", plan=plan, limit=None)["options"]])

    def test_ge_areas_shown_in_search_labels(self):
        self.assertEqual(engine.ge_areas("VEN 003"), ["SE", "SS"])


class WholeDataset(unittest.TestCase):
    def test_every_ge_course_found_first_by_its_code(self):
        self.assertGreater(len(GE_CODES), 4000)
        missed = []
        for code in GE_CODES:
            subject, number = code.split(" ", 1)
            short = number.lstrip("0") or "0"
            for query in (code, f"{subject} {short}", f"{subject.lower()}{short.lower()}"):
                found = engine.search_courses(query, limit=1)
                if found != [code]:
                    missed.append((query, found))
        self.assertEqual(missed, [])

    def test_every_ge_course_found_by_its_title(self):
        missed = [code for code in GE_CODES
                  if code not in engine.COURSE_INDEX.search(CATALOG["courses"][code]["title"])]
        self.assertEqual(missed, [])

    def test_every_ge_course_can_be_added_to_its_ge_slot(self):
        evaluation = routes.evaluate_selected(CATALOG, record(), DS)
        for term in (TERMS[0], TERM, "Fall 2027"):
            for area in ge_picker.AREAS:
                with self.subTest(term=term, area=area):
                    shown = {o["course"] for o in ge_picker.options(
                        CATALOG, record(), evaluation, area, term, limit=None)["options"] if o["addable"]}
                    expected = set()
                    for code in GE_CODES:
                        course = CATALOG["courses"][code]
                        gone = course.get("unavailableFrom")
                        if (area in breadth.designations(code, term) and course.get("undergraduate") is not False
                                and not (gone and breadth._rank(term) >= breadth._rank(gone))):
                            expected.add(code)
                    self.assertEqual(expected - shown, set())

    def test_special_study_and_small_classes_come_last_with_a_note(self):
        rows = ge("SS", limit=None)["options"]
        special = [i for i, r in enumerate(rows) if r["special"]]
        self.assertTrue(special)
        self.assertEqual(special, list(range(special[0], len(rows))))
        for i in special:
            self.assertTrue(rows[i]["note"], rows[i]["course"])

    def test_discontinued_only_after_its_date(self):
        # STA 012 is discontinued from Spring 2027 in the catalog import.
        self.assertEqual(CATALOG["courses"]["STA 012"]["unavailableFrom"], "Spring 2027")
        self.assertIn("STA 012", [o["course"] for o in ge("QL", "sta 12", term="Winter 2027")["options"]])
        self.assertNotIn("STA 012", [o["course"] for o in ge("QL", "sta 12", term="Spring 2027")["options"]])


if __name__ == "__main__":
    unittest.main()
