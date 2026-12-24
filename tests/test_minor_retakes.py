"""Minors with a lowest grade: an old low grade doesn't cancel the retake."""
import unittest

from planner_app import engine

PROFILE = dict(major="data-science-bs", tracks={}, graduation="Spring 2030", load=16, summers=False, now=None, minor="managerial-economics",
               skipped=[])


def took(course, grade="A", term="Fall 2025"):
    return dict(course=course, status="completed", grade=grade, term=term)


READY = [took(c) for c in ("ECN 001A", "ECN 001B", "MAT 021A", "MAT 021B", "MAT 021C")]


class MinorRetakesTest(unittest.TestCase):
    def test_a_planned_retake_counts_for_a_minor_with_a_lowest_grade(self):
        """Managerial Economics needs a C- in ARE 100A. The planner plans the retake, so the row is planned, not still needed."""
        for name, history in (("first try", READY), ("retake after an F", [*READY, took("ARE 100A", "F", "Fall 2026")])):
            with self.subTest(name):
                found = engine.evaluate(dict(history=history, quarters={"Winter 2027": ["ARE 100A"]}), PROFILE)
                row = next(r for r in found["requirements"] if r["id"] == "minor-0")
                self.assertEqual((row["status"], row["counted"]), ("planned", ["ARE 100A"]))

    def test_a_grade_under_the_minors_lowest_is_planned_again(self):
        """A D passes the class, but not for this minor. The planner used to find no plan at all."""
        for code in ("ARE 100A", "ECN 001B"):  # A class in the minor, and one of its prep classes.
            with self.subTest(code):
                history = [*(r for r in READY if r["course"] != code), took(code, "D", "Fall 2026")]
                found = engine.make_routes(dict(history=history, quarters={}), PROFILE)
                self.assertTrue(found["routes"], found["messages"])
                route = found["routes"][0]
                self.assertTrue(any(code in codes for codes in route["quarters"].values()))
                self.assertIn("Retake after D", route["reasons"][code])
                rows = engine.evaluate(dict(history=history, quarters=route["quarters"]), PROFILE)["requirements"]
                self.assertEqual([r["label"] for r in rows if r["area"] == "minor" and r["status"] == "remaining"], [])

    def test_a_retake_counts_when_the_minor_sets_a_lowest_grade_for_every_class(self):
        """Materials Science needs a C- in each class. EMS 160 needs ENG 045, PHY 009B and MAT 022B first."""
        for grade in ("F", "D"):
            with self.subTest(grade):
                history = [*READY, took("CHE 002A"), took("PHY 009A"), took("PHY 009B"), took("MAT 022A"), took("MAT 022B"), took("ENG 045", "B"), took("EMS 160", grade, "Fall 2026")]
                found = engine.evaluate(dict(history=history, quarters={"Winter 2028": ["EMS 160"]}), dict(PROFILE, minor="materials-science"))
                row = next(r for r in found["requirements"] if r["id"] == "minor-0")
                self.assertEqual((row["status"], row["counted"]), ("planned", ["EMS 160"]), [c["message"] for c in found["checks"]])

    def test_a_retake_isnt_done_until_its_over(self):
        d, now = took("ARE 100A", "D", "Fall 2026"), dict(course="ARE 100A", status="in_progress", grade=None, term="Winter 2027")
        for name, history, quarters, said in (("no retake", [d], {}, "remaining"), ("planned", [d], {"Spring 2027": ["ARE 100A"]}, "planned"),
                                              ("taking it now", [d, now], {}, "planned"), ("passed", [d, took("ARE 100A", "B", "Winter 2027")], {}, "completed")):
            with self.subTest(name):
                rows = {r["id"]: r for r in engine.evaluate(dict(history=[*READY, *history], quarters=quarters), PROFILE)["requirements"]}
                self.assertEqual(rows["minor-0"]["status"], said)
                self.assertEqual((rows["minor-units"]["completed"], rows["minor-units"]["planned"]),
                                 {"remaining": (0, 0), "planned": (0, 4), "completed": (4, 0)}[said])

    def test_a_grade_the_minor_takes_is_not_planned_again(self):
        history = [*READY, took("ARE 100A", "C-", "Fall 2026")]
        route = engine.make_routes(dict(history=history, quarters={}), PROFILE)["routes"][0]
        self.assertFalse(any("ARE 100A" in codes for codes in route["quarters"].values()))
