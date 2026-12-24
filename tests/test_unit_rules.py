"""Classes from the catalog that crash the plan check, or count twice."""
import unittest

from backend.ge_likes import base
from planner_app import engine

COURSES = engine.CATALOG["courses"]
DATA = dict(major="data-science-bs", tracks={}, graduation="Spring 2030", load=16, summers=False, now=None, minor=None, skipped=[])


def took(course, grade="A", term="Fall 2026"):
    return dict(course=course, status="completed", grade=grade, term=term)


def check(history=(), major="data-science-bs", **quarters):
    """The plan check for these classes. Quarters are written like Fall_2027=["SOC 001"]."""
    plan = dict(history=list(history), quarters={term.replace("_", " "): codes for term, codes in quarters.items()})
    return engine.evaluate(plan, dict(DATA, major=major))


class UnitRulesTest(unittest.TestCase):
    def test_a_class_that_ends_in_a_summer_session_can_be_planned(self):
        """17 classes, like MCB 193, are marked as ending in "Summer Session 1 2027" rather than "Summer 2027"."""
        ending = sorted(c for c, row in COURSES.items() if "Session" in (row.get("unavailableFrom") or ""))
        self.assertIn("MCB 193", ending)
        for code in ending:
            with self.subTest(code):
                self.assertIn("ledger", check(Winter_2027=[code]))
        # One that has ended can't be taken, the same as a class with a plain quarter.
        row, = [c for c in check(Winter_2028=["MCB 193"])["checks"] if c["course"] == "MCB 193"]
        self.assertEqual(row["status"], "missing")

    def test_one_and_a_half_units_of_new_credit(self):
        """The catalog gives BIS 102 1.5 units after BIS 105 (data/prereqs.v1.json.gz). The app can only read whole numbers."""
        before = [took(c, term="Winter 2026") for c in ("BIS 002A", "CHE 008B", "BIS 105")]
        for name, history, quarters in (("taken", [*before, took("BIS 102")], {}), ("planned", before, {"Spring_2027": ["BIS 102"]})):
            with self.subTest(name):
                ledger = check(history, **quarters)["ledger"]
                self.assertEqual(sum(e["units"] for e in ledger["entries"] if e["course"] == "BIS 102"), 1.5)

    def test_a_class_and_its_online_version_count_once(self):
        """"The online version of a class is the same class" (ge_likes.base). Two of them still give credit once."""
        self.assertEqual(base("CGS 001V", COURSES), "CGS 001")
        self.assertEqual(check(Winter_2028=["CGS 001"], Spring_2028=["CGS 001V"])["ledger"]["planned"], 4)
        self.assertEqual(check([took("CGS 001")], Spring_2028=["CGS 001V"])["ledger"]["planned"], 0)

    def test_different_classes_with_a_v_still_both_count(self):
        """The same number isn't enough: the title and units have to match too. What we can't cite asks for an advisor."""
        apart = [(base(c, COURSES), c) for c in COURSES if base(c, COURSES) != c and COURSES[c]["units"] != COURSES[base(c, COURSES)]["units"]]
        self.assertTrue(apart)
        for plain, online in apart:
            ledger = check(Winter_2028=[plain], Spring_2028=[online])["ledger"]
            self.assertNotIn("in person or online", " ".join(ledger["messages"]), online)
        entry = check(Winter_2028=["CGS 001"], Spring_2028=["CGS 001V"])["ledger"]["entries"][-1]
        self.assertEqual((entry["units"], entry["status"]), (0, "review"))
        self.assertIn("ask an advisor", entry["detail"])

class PickGesTest(unittest.TestCase):
    def test_the_other_version_of_a_class_cant_be_added(self):
        for have, other in (("SOC 001", "SOC 001V"), ("SOC 001V", "SOC 001")):
            for plan in (dict(history=[took(have)], quarters={}), dict(history=[], quarters={"Winter 2027": [have]})):
                with self.subTest(other, planned=bool(plan["quarters"])):
                    found = engine.ge_options(plan, DATA, "ANY", "Winter 2028", other)["options"]
                    row = next(r for r in found if r["course"] == other)
                    self.assertEqual((row["addable"], row["status"]), (False, f"Same class as {have}"))
