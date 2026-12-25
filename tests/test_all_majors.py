"""Every major in the catalog: its rules name real classes, and each one gets a plan that ends on time."""
import os
import re
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from backend import breadth, credits, majors, minors, prereqs, routes
from backend.degree import _check
from backend.seed import CATALOG, empty_draft
from scripts import check_majors
from tests.test_next_class import done, route

COURSES = CATALOG["courses"]
# These have no list to plan from: the student designs the major, it's two degrees in one, or it takes no new students.
WITHOUT = {"biological-systems-engineering-bs-ms-integrated", "electrical-computer-engineering-bs-ms",
           "ecological-management-restoration-bs", "environmental-horticulture-urban-forestry-bs", "individual-aes-bs",
           "individual-biological-sciences-ab", "individual-biological-sciences-bs", "individual-ls-ab", "individual-ls-bs"}
NEW = [m for m in routes.PROGRAMS if m not in majors.REVIEWED]


def versions(major):
    """The major's rules, one for each track."""
    return [routes._program(major, {"tracks": {major: track}}) for track in routes.tracks().get(major) or [None]]


class RulesTest(unittest.TestCase):
    def test_every_major_but_the_ones_without_a_list(self):
        self.assertEqual(set(CATALOG["majors"]) - set(routes.PROGRAMS), WITHOUT)

    def test_every_class_is_in_the_catalog(self):
        for major in NEW:
            for p in versions(major):
                accept = p.get("accept", {})
                named = [c for _, *codes in p["groups"] for c in codes]
                named += [c for _, _, *codes in p["choices"] for c in codes]
                named += [c for spec in accept.values() for c in [*spec.get("classes", ()), *spec.get("except", ())]]
                named += [c for ways in p.get("instead", {}).values() for way in ways for c in way]
                named += [c for code, same in p.get("same", {}).items() for c in (code, *same)]
                with self.subTest(major=major, label=p["label"]):
                    self.assertEqual([c for c in named if c not in COURSES], [])

    def test_a_required_class_is_still_taught(self):
        for major in NEW:
            for p in versions(major):
                gone = [c for _, *codes in p["groups"] for c in codes if COURSES[c].get("unavailableFrom")]
                with self.subTest(major=major, label=p["label"]):
                    self.assertEqual(gone, [])

    def test_every_list_has_its_own_name_and_enough_classes(self):
        for major in NEW:
            for p in versions(major):
                names = [g[0] for g in p["groups"]] + [c[0] for c in p["choices"]]
                with self.subTest(major=major, label=p["label"]):
                    self.assertEqual(len(names), len(set(names)))
                    self.assertLessEqual(set(p.get("accept", {})), set(names))
                    self.assertLessEqual({*p.get("instead", {}), *p.get("confirm", {})}, set(names))
                    self.assertTrue(p["minimum"] >= 30 and p["groups"] or p["choices"])
                    self.assertTrue(all(len(c) - 2 >= c[1] for c in p["choices"]))

    def test_each_has_its_catalog_page_and_says_what_isnt_checked(self):
        for major in NEW:
            program = routes.PROGRAMS[major]
            with self.subTest(major):
                self.assertEqual(program["source"], CATALOG["majors"][major]["source"])
                self.assertRegex(program["checked"], r"^20\d\d-\d\d-\d\d$")
                self.assertEqual(majors.NAMES[program["college"]], CATALOG["majors"][major]["college"])
                self.assertEqual(program["change"]["status"], "needs review")  # The catalog has no change-of-major lists.
                self.assertIsNone(program["change"]["gpa"])

    def test_the_page_that_lists_them_is_up_to_date(self):
        page = Path(__file__).resolve().parents[1] / "docs" / "majors.md"
        self.assertEqual(page.read_text(), check_majors.listing(), "Run scripts/check_majors.py --list > docs/majors.md")


class PlansTest(unittest.TestCase):
    """A new student in each major and track: every list filled, every class after its prerequisites, no later than asked."""

    @classmethod
    def setUpClass(cls):
        with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
            cls.results = list(pool.map(check_majors.check, check_majors.pairs(NEW), chunksize=4))

    def test_every_track_has_a_plan(self):
        self.assertGreater(len(self.results), 200)
        for r in self.results:
            with self.subTest(major=r["major"], track=r["track"]):
                self.assertEqual(check_majors.wrong(r), [])
                self.assertTrue(r["prep"])  # What to take before a switch into it.

    def test_only_these_need_a_class_the_app_cant_suggest(self):
        """The catalog's unit total is more than its lists add up to, or it counts internships whose units vary."""
        short = {r["major"]: r["short"] for r in self.results if r["short"]}
        self.assertEqual(set(short), {
            "animal-science-management-bs", "community-regional-development-bs", "global-disease-biology-bs", "landscape-architecture-bs",
            "applied-physics-bs", "asian-american-studies-ab", "gender-sexuality-womens-studies-ab", "geology-bs",
            "medieval-early-modern-studies-ab", "political-science-public-service-ab", "theatre-dance-ab"})


class OldNamesTest(unittest.TestCase):
    """Classes the catalog renamed or replaced, whose old names are still in other classes' rules."""

    def state(self, code, *taken):
        return _check(prereqs.latest(code), dict.fromkeys(taken, "A"), {}, {}, set())[0]

    def test_a_renamed_class_counts(self):
        self.assertEqual(prereqs.RENAMED["GEL 050"], "EPS 050")
        self.assertEqual(prereqs.RENAMED["MIC 103L"], "MMG 103L")
        self.assertIn("EPS 050", set(prereqs.refs(prereqs.latest("EPS 102"))))
        for old, new in prereqs.RENAMED.items():
            with self.subTest(old):
                self.assertEqual(old.split()[1], new.split()[1])
                self.assertEqual(COURSES[old]["title"], COURSES[new]["title"])
                self.assertTrue(COURSES[old].get("unavailableFrom"))
                self.assertFalse(COURSES[new].get("unavailableFrom"))

    def test_seminars_with_one_number_in_many_departments_dont_match(self):
        self.assertEqual([c for c in prereqs.RENAMED if re.match(r"[A-Z]{3} (09[089]|19)", c)], [])

    def test_the_new_biology_series_stands_in_for_the_old_one_after_you_ask(self):
        math = ("MAT 017A", "MAT 017B")
        self.assertNotIn(self.state("ESP 100", "BIS 002A", "BIS 002B", "BIS 002C", *math), ("missing", "review"))
        self.assertEqual(self.state("ESP 100", "BIO 001", "BIO 002", "BIO 003", *math), "review")
        self.assertEqual(self.state("ESP 100", "BIO 001", "BIO 002", *math), "missing")

    def test_the_new_calculus_series_stands_in_for_mat_016_after_you_ask(self):
        before = ("ARE 100A", "ARE 018", "ECN 001A", "ECN 001B")
        self.assertNotIn(self.state("ARE 100B", *before, "MAT 017A", "MAT 017B"), ("missing", "review"))
        self.assertEqual(self.state("ARE 100B", *before, "MAT 019A", "MAT 019B"), "review")
        self.assertEqual(self.state("ARE 100B", *before, "MAT 019A"), "missing")

    def test_a_plan_never_takes_calculus_or_biology_twice(self):
        for major, twice in (("business-bs", ("MAT 017", "MAT 021")), ("managerial-economics-bs", ("MAT 017", "MAT 021")),
                             ("biological-sciences-ab", ("BIS 002",)), ("environmental-toxicology-bs", ("BIS 002",))):
            found = plan(major)
            with self.subTest(major):
                self.assertEqual([c for c in found if c.startswith(twice)], [])

    def test_a_class_that_covers_one_you_have_is_the_last_resort(self):
        needs = minors._Needs(COURSES, {}, {}, {"MAT 019A", "MAT 019B"})
        rule = {"any": [{"course": "MAT 017B"}, {"course": "MAT 021B"}]}
        self.assertTrue(credits.less_credit("MAT 019B", {"MAT 017B"}))
        self.assertIsNotNone(needs.before(rule))  # There's no other way, so it's still found.
        self.assertFalse(needs.strict)
        needs = minors._Needs(COURSES, {}, {}, {"ECS 032A"})
        self.assertEqual(needs.before({"course": "ECS 032B"}), (("ECS 032B",), False))  # The next one of a sequence is fine.
        self.assertTrue(needs.strict)


def plan(major):
    result = check_majors.check((major, next(iter(routes.tracks().get(major) or [None]))))
    return [c for codes in result["quarters"].values() for c in codes]


class EarlierCreditTest(unittest.TestCase):
    """A student who took another series first still gets a plan. It never repeats a class, and it says what to ask."""

    def make(self, major, *finished):
        self.finished = done(*finished)
        made = route(major, finished)
        planned = [c for codes in made["quarters"].values() for c in codes]
        self.assertEqual([c for c in planned if credits.covers(c, finished)], [])
        after = routes.evaluate_selected(CATALOG, {**empty_draft()["plan"], "history": self.finished, "quarters": made["quarters"]}, major)
        self.assertEqual([c["course"] for c in after["checks"] if c["status"] == "missing"], [])
        self.assertEqual([r["label"] for r in after["requirements"] if r["status"] == "remaining" and r["area"] == "major"], [])
        return planned, {r["label"]: r for r in after["requirements"]}, made

    def test_the_old_biology_series_counts_once_you_ask(self):
        planned, rows, _ = self.make("biological-sciences-bs", "BIS 002A", "BIS 002B", "BIS 002C", "CHE 002A")
        self.assertEqual([c for c in planned if c.startswith(("BIO 00", "BIS 002"))], ["BIO 002L"])  # BIS 002A had no lab.
        row = next(r for r in rows.values() if "BIS 002A" in r["counted"])
        self.assertEqual(row["status"], "review")
        self.assertIn("You have BIS 002A. The major now asks for BIO 002.", row["detail"])

    def test_the_other_chemistry_series(self):
        planned, rows, made = self.make("mechanical-engineering-bs", "CHE 004A", "MAT 021A")
        self.assertNotIn("CHE 002A", planned)
        self.assertIn("CHE 002B", planned)
        self.assertEqual(rows["Chemistry"]["status"], "review")
        self.assertTrue(any(m.startswith("CHE 002A covers what CHE 004A does, so we left it out.") for m in made["messages"]), made["messages"])

    def test_the_other_calculus_statistics_and_programming(self):
        for major, finished, never in (("chemical-engineering-bs", ("MAT 017A", "MAT 017B"), "MAT 021A"),
                                       ("managerial-economics-bs", ("STA 035A",), "STA 013"),
                                       ("mathematical-analytics-operations-research-bs", ("ECS 036A",), "ECS 032A"),
                                       ("computer-engineering-bs", ("ECS 032A", "ECS 032B"), "ECS 036A")):
            with self.subTest(major=major, finished=finished):
                self.assertNotIn(never, self.make(major, *finished)[0])

    def test_a_covered_class_is_a_question_and_not_an_open_prerequisite(self):
        state, why = _check({"course": "MAT 021A"}, {"MAT 017A": "A", "MAT 017B": "A"}, {}, {}, set())
        self.assertEqual(state, "review")
        self.assertIn("Ask the department if MAT 017B counts here", why)
        self.assertEqual(_check({"course": "MAT 021A"}, {"MAT 017B": "F"}, {}, {}, set())[0], "missing")
        self.assertEqual(_check({"course": "MAT 021A"}, {}, {}, {}, set())[0], "missing")


class CollegeTest(unittest.TestCase):
    def test_agriculture_plans_two_writing_classes_even_when_the_major_has_its_own(self):
        found = plan("environmental-toxicology-bs")
        self.assertIn("UWP 101", found)
        self.assertTrue(breadth.LOWER & set(found))

    def test_a_chemistry_placement_isnt_a_class_to_plan(self):
        found = plan("chemistry-bs")
        self.assertIn("CHE 004A", found)
        self.assertNotIn(routes.PLACED, found)

    def test_a_major_the_app_cant_plan_still_says_so(self):
        for major in sorted(WITHOUT):
            made = routes.generate(CATALOG, empty_draft()["plan"], dict(
                start="Winter 2027", graduation="Spring 2030", load=16, summers=False, breaks=[], lockedTerms=[], lockedCourses=[],
                searchLimit=300, current=major, targets=[], tracks={}, year=CATALOG["year"]))
            with self.subTest(major):
                self.assertEqual(made["routes"], [])
                self.assertTrue(made["comparisons"][0]["petition"])
