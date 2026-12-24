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
