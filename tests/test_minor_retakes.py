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

    def test_a_grade_the_minor_takes_is_not_planned_again(self):
        history = [*READY, took("ARE 100A", "C-", "Fall 2026")]
        route = engine.make_routes(dict(history=history, quarters={}), PROFILE)["routes"][0]
        self.assertFalse(any("ARE 100A" in codes for codes in route["quarters"].values()))
