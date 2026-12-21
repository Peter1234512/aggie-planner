"""GPA answers: overall, per quarter, major, retakes and grade targets."""
from unittest import TestCase

from backend import api  # noqa: F401  Loads structured prerequisites into CATALOG.
from backend.credits import normalize
from backend.gpa import grade_for, major_courses, needed_average, summary, trouble, what_if
from backend.seed import CATALOG

DS = "data-science-bs"


def attempt(course, grade, term="Fall 2026", status="completed", units=None):
    return dict(course=course, grade=grade, term=term, status=status, units=units)


def plan(history=(), quarters=None):
    return dict(history=list(history), quarters=quarters or {}, exams=[], external=[], approvals=[])


def gpa(p, major=DS):
    ledger = normalize(CATALOG, p, major)[1]
    return summary(CATALOG, p, ledger, major)


class Overall(TestCase):
    def test_unit_weighted_average(self):
        # 4 units of A (4.0) and 4 units of C (2.0) average to 3.0.
        result = gpa(plan([attempt("MAT 021A", "A"), attempt("ECS 032A", "C")]))
        self.assertEqual(result["overall"], 3.0)
        self.assertEqual(result["units"], 8)

    def test_pass_and_in_progress_have_no_gpa(self):
        result = gpa(plan([attempt("MAT 021A", "P"), attempt("ECS 032A", None, status="in_progress")]))
        self.assertIsNone(result["overall"])
        self.assertEqual(result["terms"], [])

    def test_failed_course_counts_zero_points(self):
        result = gpa(plan([attempt("MAT 021A", "A"), attempt("STA 035A", "F")]))
        self.assertEqual(result["overall"], 2.0)

    def test_retake_replaces_failed_grade(self):
        result = gpa(plan([attempt("STA 035A", "F"), attempt("STA 035A", "B", term="Winter 2027"),
                           attempt("MAT 021A", "A")]))
        self.assertEqual(result["overall"], 3.5)
        # Quarter GPAs keep what was earned that quarter.
        self.assertEqual([t["gpa"] for t in result["terms"]], [2.0, 3.0])

    def test_major_gpa_only_uses_major_courses(self):
        result = gpa(plan([attempt("STA 035A", "A"), attempt("ENL 003", "C")]))
        self.assertEqual(result["major"], 4.0)
        self.assertEqual(result["overall"], 3.0)
        self.assertIn("STA 035A", major_courses(CATALOG, DS))
        self.assertIn("PSC 001", major_courses(CATALOG, "psychology-bs"))


class Trouble(TestCase):
    def test_failed_without_retake_asks_for_action(self):
        row, = trouble(plan([attempt("STA 035A", "F")]))
        self.assertEqual((row["state"], row["label"]), ("action", "Failed"))

    def test_planned_retake_is_recognized(self):
        row, = trouble(plan([attempt("STA 035A", "F")], {"Winter 2027": ["STA 035A"]}))
        self.assertEqual(row["state"], "planned")
        self.assertIn("Winter 2027", row["detail"])

    def test_completed_retake_is_recognized(self):
        rows = trouble(plan([attempt("STA 035A", "D"), attempt("STA 035A", "B+", term="Winter 2027")]))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["state"], "retaken")

    def test_retake_with_b_raises_gpa(self):
        result = gpa(plan([attempt("MAT 021A", "A"), attempt("STA 035A", "F")]))
        row, = result["problems"]
        self.assertEqual(row["gpaAfterB"], 3.5)

    def test_good_grades_are_not_trouble(self):
        self.assertEqual(trouble(plan([attempt("MAT 021A", "C-")])), [])


class Targets(TestCase):
    def test_needed_average_math(self):
        # 3.0 on 12 units; 12 more units at 3.4 average reach 3.2.
        self.assertAlmostEqual(needed_average(3.0, 12, 3.2, 12), 3.4)
        self.assertIsNone(needed_average(3.0, 12, 3.2, 0))

    def test_grade_for_points(self):
        self.assertEqual(grade_for(3.4), "A-")
        self.assertEqual(grade_for(3.0), "B")
        self.assertEqual(grade_for(-1), "F")
        self.assertIsNone(grade_for(4.5))

    def test_targets_use_planned_units(self):
        p = plan([attempt("MAT 021A", "B")], {"Winter 2027": ["MAT 021B"]})
        result = gpa(p)
        self.assertEqual(result["plannedUnits"], 4)
        target = next(t for t in result["targets"] if t["target"] == 3.5)
        self.assertEqual((target["need"], target["grade"]), (4.0, "A"))

    def test_what_if_uses_the_ledger(self):
        p = plan([attempt("MAT 021A", "B")], {"Winter 2027": ["MAT 021B"]})
        self.assertEqual(what_if(CATALOG, p, DS, {"MAT 021B": "A"}), 3.5)
        self.assertEqual(what_if(CATALOG, p, DS, {}), 3.0)
        # A retake in the plan replaces the earlier F.
        p = plan([attempt("STA 035A", "F")], {"Winter 2027": ["STA 035A"]})
        self.assertEqual(what_if(CATALOG, p, DS, {"STA 035A": "A-"}), 3.7)
