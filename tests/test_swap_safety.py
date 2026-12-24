"""Swapping one GE class for another never hides a requirement that comes up short."""
import unittest

from backend import ge_likes
from planner_app import engine, likes

PROFILE = dict(major="computer-science-bs", tracks={}, graduation="Spring 2030", load=16, summers=False, now=None, minor=None, skipped=[])
QUARTERS = {
    "Winter 2027": ["MAT 021A", "ECS 036A", "EDU 001"], "Spring 2027": ["ECS 036B", "ECS 020", "MAT 021B", "AHI 001A"],
    "Fall 2027": ["ECS 036C", "MAT 021C", "ECS 050", "AHI 001B"], "Winter 2028": ["MAT 022A", "PHY 009A", "CHE 002A"],
    "Spring 2028": ["PHY 009B", "SOC 001", "CHI 010"], "Fall 2028": ["HIS 017A", "NAS 001", "ECS 154A", "ECS 132"],
    "Winter 2029": ["ECS 140A", "ECS 150", "ECS 120", "ECS 122A"], "Spring 2029": ["ECS 152A", "ECS 153A", "ECS 160", "ECS 165A"],
    "Fall 2029": ["ECS 170", "ECS 175", "MAT 145", "EDU 100"], "Winter 2030": ["EDU 119", "EDU 120", "EDU 121", "EDU 122"],
    "Spring 2030": ["EDU 150", "EDU 154", "EDU 155", "EDU 185"], "Fall 2030": ["UWP 101"]}


def plan(**extra):
    """A Computer Science plan with every GE covered, for a student who passed UWP 1."""
    quarters = {t: [*QUARTERS.get(t, []), *extra.get(t.replace(" ", "_"), [])] for t in engine.TERMS}
    return dict(history=[dict(course="UWP 001", status="completed", grade="B", term="Fall 2026")], quarters=quarters)


def writing(record):
    """(units planned for Writing Experience, units needed)."""
    row = next(r for r in engine.evaluate(record, PROFILE)["requirements"] if r["id"] == "ge-we")
    return row["completed"] + row["planned"], row["target"]


class SwapSafetyTest(unittest.TestCase):
    def test_a_swap_says_when_writing_comes_up_short(self):
        """CHI 010 is half of the 6 writing units and AHI 110 isn't writing. Entry-level writing isn't confirmed in the first plan."""
        for name, record in (("without UWP 7", plan()), ("with UWP 7", plan(Winter_2027=["UWP 007"]))):
            with self.subTest(name):
                self.assertEqual(writing(record), (6, 6))
                self.assertEqual(writing(likes.swapped(record, "CHI 010", "AHI 110")), (4, 6))
                found = likes.check(record, PROFILE, "CHI 010", "AHI 110")
                self.assertIn("ge-we", [i for i, _ in found["opened"]])
                self.assertIn("**Writing Experience** would be 2 units short.", found["problems"])
                good, _, _ = likes.options(record, PROFILE, "CHI 010", "AHI 110")  # The ones that "keep everything covered".
                self.assertNotIn("AHI 110", [row["course"] for row in good])

    def test_a_search_does_not_offer_the_online_version_of_a_planned_class(self):
        """EDU 120 is planned for Winter 2030, so EDU 120V isn't a class that keeps everything covered."""
        good, _, _ = likes.options(plan(Winter_2027=["UWP 007"]), PROFILE, "EDU 100", "EDU 120V")
        self.assertNotIn("EDU 120V", [row["course"] for row in good])


ARABIC = dict(PROFILE, major="data-science-bs", minor="arabic")  # ARB 1 to 23 come first, then ARB 121 to 123 fill the minor.


def arabic():
    """(plan, why each class is in it) from the planner, for a Data Science student with the Arabic minor."""
    route = engine.make_routes(dict(history=[], quarters={}), ARABIC)["routes"][0]
    return dict(history=[], quarters={t: list(route["quarters"].get(t, [])) for t in engine.TERMS}), route["reasons"]


def sure(record):
    """The classes whose prerequisites are done or planned earlier."""
    return {c["course"] for c in engine.evaluate(record, ARABIC)["checks"] if c["status"] in ("met", "conditional")}


class NeededClassesTest(unittest.TestCase):
    def test_ges_for_what_i_like_keep_the_classes_others_need(self):
        """Picking Music as a like can't trade ARB 1 away while ARB 2 is still in the plan."""
        record, reasons = arabic()
        liked = {**ge_likes.DEFAULT, "topics": ["music"]}
        quarters, traded, _ = likes.trades(record, ARABIC, likes.app_picks(record, ARABIC, reasons, set()), liked)
        self.assertTrue(traded)
        after = dict(record, quarters=quarters)
        planned = {c for codes in quarters.values() for c in codes}
        self.assertEqual((sure(record) & planned) - sure(after), set())

    def test_a_swap_says_when_another_class_needs_the_old_one(self):
        """ARB 2 needs ARB 1. A swap that takes ARB 1 out has to say so before it's saved."""
        record, _ = arabic()
        self.assertIn("ARB 002", sure(record))
        self.assertNotIn("ARB 002", sure(likes.swapped(record, "ARB 001", "ANT 015")))
        found = likes.check(record, ARABIC, "ARB 001", "ANT 015")
        self.assertTrue(any("ARB 002" in text or "ARB 2" in text for text in found["problems"] + found["ask"]), found)
