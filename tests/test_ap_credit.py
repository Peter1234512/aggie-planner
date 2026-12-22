"""AP exam credit: what each score is worth, and how it changes the plan.

A new student's scores aren't on their UC Davis record yet, so an unposted
qualifying score counts as expected credit, clearly marked. A 4 on Calculus AB
must never leave MAT 021A in the plan or say "take MAT 021A".
"""
import unittest

from backend import api, credits, ge_picker, routes
from backend.seed import CATALOG, TERMS

DS = "data-science-bs"


def exam(name, score, year=2026, posted=False):
    return dict(name=name, score=score, year=year, posted=posted)


def ledger(*exams, major=DS):
    plan, tally = credits.normalize(CATALOG, dict(history=[], quarters={}, exams=list(exams)), major)
    return plan, tally, [e for e in tally["entries"] if e["category"] == "exam"]


def route(*exams):
    plan = dict(history=[], quarters={t: [] for t in TERMS}, exams=list(exams), currentMajor=DS,
                tracks={DS: "foundations"})
    goals = dict(summers=False, breaks=[], searchLimit=2000, tracks={DS: "foundations"}, current=DS,
                 targets=[], year=CATALOG["year"], start="Fall 2026", graduation="Spring 2030", load=16,
                 lockedCourses=[], lockedTerms=[])
    best = next(r for r in routes.generate(CATALOG, plan, goals)["routes"] if r["major"] == DS)
    return best, [c for codes in best["quarters"].values() for c in codes]


def prereq(code, *exams, term="Winter 2027"):
    data = api.Plan(history=[], quarters={}, exams=list(exams))
    return api.lookup(api.Lookup(plan=data, courses=[code], term=term, current=DS))[0]


class Scores(unittest.TestCase):
    def test_score_below_threshold_gives_nothing(self):
        for item in (exam("Calculus AB", 2), exam("Biology", 1), exam("Chemistry", 2, posted=True)):
            with self.subTest(item=item):
                plan, tally, (row,) = ledger(item)
                self.assertEqual(row["units"], 0)
                self.assertEqual(row["status"], "excluded")
                self.assertEqual(tally["exam"], 0)
                self.assertFalse(plan["examCourses"])
                self.assertFalse(plan["history"])

    def test_units_without_a_course_below_the_course_threshold(self):
        # Calculus AB earns units from 3 but MAT 021A only from 4.
        plan, tally, (row,) = ledger(exam("Calculus AB", 3))
        self.assertEqual(row["units"], 4)
        self.assertFalse(row["equivalents"])
        self.assertFalse(plan["examCourses"])

    def test_qualifying_scores_give_units_courses_and_no_ge(self):
        cases = {("Calculus AB", 4): (4, ["MAT 021A"]), ("Calculus BC", 5): (8, ["MAT 021A", "MAT 021B"]),
                 ("Chemistry", 5): (8, ["CHE 002A"]), ("Statistics", 4): (4, ["STA 013"]),
                 ("Computer Science A", 3): (8, ["ECS 032A"])}
        for (name, score), (units, courses) in cases.items():
            with self.subTest(exam=name):
                plan, tally, (row,) = ledger(exam(name, score))
                self.assertEqual(row["units"], units)
                self.assertEqual(row["equivalents"], courses)
                self.assertEqual(sorted(plan["examCourses"]), sorted(courses))
                self.assertIn("No UC GPA or GE credit", row["detail"])
        # CHE 002A carries Science & Engineering GE, but not when it comes from AP.
        evaluation = routes.evaluate_selected(CATALOG, dict(history=[], quarters={}, exams=[
            exam("Chemistry", 5)], currentMajor=DS), DS)
        self.assertEqual(ge_picker.needs(evaluation)["SE"]["done"], 0)

    def test_overlapping_exams_respect_limits(self):
        _, tally, rows = ledger(exam("Calculus AB", 5), exam("Calculus BC", 5))
        self.assertEqual(tally["exam"], 8)
        self.assertIn("8-unit maximum", " ".join(r["detail"] for r in rows))
        _, tally, _ = ledger(exam("Physics 1", 5), exam("Physics 2", 5), exam("Physics C: Mechanics", 5))
        self.assertEqual(tally["exam"], 8)
        _, tally, rows = ledger(exam("Biology", 5), exam("Biology", 3, 2025))
        self.assertEqual(tally["exam"], 8)
        self.assertIn("Repeated exam", " ".join(r["detail"] for r in rows))

    def test_unposted_score_is_expected_credit(self):
        plan, tally, (row,) = ledger(exam("Calculus AB", 4))
        self.assertEqual(row["status"], "expected")
        self.assertIn("Expected credit", row["detail"])
        self.assertEqual(tally["expectedExam"], 4)
        self.assertTrue(next(h for h in plan["history"] if h["course"] == "MAT 021A")["expected"])
        posted, tally, (row,) = ledger(exam("Calculus AB", 4, posted=True))
        self.assertEqual(row["status"], "earned")
        self.assertEqual(tally["expectedExam"], 0)

    def test_unverified_exam_needs_review_with_a_source(self):
        _, tally, (row,) = ledger(exam("Precalculus", 5, posted=True))
        self.assertEqual(row["status"], "review")
        self.assertTrue(row["needsReview"])
        self.assertEqual(row["units"], 0)
        self.assertTrue(row["detail"].startswith("Needs review"))
        self.assertTrue(row["source"].startswith("https://catalog.ucdavis.edu/"))


class Plan(unittest.TestCase):
    def test_ap_credit_removes_the_matching_course_from_the_plan(self):
        _, without = route()
        self.assertIn("MAT 021A", without)
        best, codes = route(exam("Calculus AB", 4))
        self.assertNotIn("MAT 021A", codes)
        self.assertIn("MAT 021B", codes)
        self.assertEqual(len(codes), len(without) - 1)
        self.assertEqual(best["tally"]["exam"], 4)
        _, codes = route(exam("Calculus BC", 5), exam("Statistics", 4))
        self.assertFalse({"MAT 021A", "MAT 021B", "STA 013"} & set(codes))

    def test_prerequisites_never_say_take_the_course_ap_covers(self):
        posted = prereq("MAT 021B", exam("Calculus AB", 4, posted=True))
        self.assertEqual(posted["status"], "met")
        expected = prereq("MAT 021B", exam("Calculus AB", 4))
        self.assertEqual(expected["status"], "conditional")
        self.assertIn("expected AP credit", expected["message"])
        self.assertNotIn("Take MAT 021A", expected["message"])
        self.assertEqual(prereq("MAT 021B", exam("Calculus AB", 3))["status"], "missing")


class Coverage(unittest.TestCase):
    # College Board AP exams given in May 2026, from apstudents.collegeboard.org/course-index-page.
    # The page couldn't be reached from the build environment, so this list is from the published
    # course index as last known. Re-check it when College Board adds a course.
    COLLEGE_BOARD = (
        "2-D Art and Design", "3-D Art and Design", "Drawing", "Art History", "Music Theory",
        "English Language and Composition", "English Literature and Composition",
        "African American Studies", "Comparative Government and Politics", "European History",
        "Human Geography", "Macroeconomics", "Microeconomics", "Psychology",
        "United States Government and Politics", "United States History", "World History: Modern",
        "Calculus AB", "Calculus BC", "Computer Science A", "Computer Science Principles", "Precalculus",
        "Statistics", "Biology", "Chemistry", "Environmental Science", "Physics 1", "Physics 2",
        "Physics C: Electricity and Magnetism", "Physics C: Mechanics", "Chinese Language and Culture",
        "French Language and Culture", "German Language and Culture", "Italian Language and Culture",
        "Japanese Language and Culture", "Latin", "Spanish Language and Culture",
        "Spanish Literature and Culture", "Research", "Seminar",
    )

    def test_every_current_ap_exam_is_listed(self):
        self.assertEqual(set(self.COLLEGE_BOARD) - set(credits.exam_options()), set())

    def test_unverified_entries_carry_a_note_and_source(self):
        for name, rule in credits.RULES["exams"].items():
            if rule.get("review"):
                with self.subTest(exam=name):
                    self.assertTrue(rule["note"])
                    self.assertTrue(rule["source"].startswith("https://"))


if __name__ == "__main__":
    unittest.main()
