"""Classes a department teaches in some quarters only: plans keep to its list, and say so."""
from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest

from backend import fouryear, minors, routes
from backend.routes import CE, CS, DS, EE
from backend.seed import CATALOG, empty_draft
from tests.test_next_class import done, route

MAT, ECN = "mathematics-bs", "economics-ab"
# https://www.math.ucdavis.edu/undergrad/courses/all-courses for 2026-27, read on December 24, 2026.
# Classes on it in all three quarters aren't here.
LISTED = {
    "Fall": "MAT 115A, MAT 118A, MAT 147, MAT 165", "Winter": "MAT 022AL, MAT 027A, MAT 111, MAT 115B, MAT 150B",
    "Spring": "MAT 027B, MAT 067, MAT 107, MAT 114, MAT 119B, MAT 133, MAT 141, MAT 146, MAT 150C, MAT 170",
    "Fall Winter": "MAT 119A, MAT 128A, MAT 150A", "Winter Spring": "MAT 128B, MAT 135B", "Fall Spring": "MAT 128C",
}
LISTED = {c: tuple(when.split()) for when, codes in LISTED.items() for c in codes.split(", ")}
LISTED |= {"BIS 027A": LISTED["MAT 027A"], "BIS 027B": LISTED["MAT 027B"], "BIS 107": LISTED["MAT 107"]}  # Same classes.
NOT_LISTED = {"MAT 021AH", "MAT 021BH", "MAT 021CH", "MAT 108V", "MAT 116", "MAT 118B", "MAT 118C", "MAT 124", "MAT 129",
              "MAT 148", "MAT 167V", "MAT 168V", "MAT 185B", "MAT 189", "MAT 192", "MAT 194"}
YEAR = ["MAT 021A", "MAT 021B", "MAT 021C", "STA 035A", "STA 035B", "ECS 032A"]
SWITCHERS = {  # Data Science students after a quarter, a year and two years.
    "quarter": ["MAT 021A", "STA 035A"], "year": YEAR,
    "two years": [*YEAR, "MAT 022A", "STA 035C", "ECS 032B", "ECS 020", "STA 108", "STA 141A", "UWP 001"]}
ALMOST = ["MAT 021A", "MAT 021B", "MAT 021C", "MAT 021D", "MAT 022A", "MAT 022AL", "MAT 108", "MAT 022B", "PHY 009A", "ECS 032A",
          "MAT 127A", "MAT 127B", "MAT 127C", "MAT 135A", "MAT 115A", "MAT 145", "MAT 167", "MAT 147"]  # Only a few left.
GOALS = dict(year=CATALOG["year"], start="Winter 2027", graduation="Spring 2030", load=16, summers=False, breaks=[], tracks={},
             lockedTerms=[], lockedCourses=[])


def generate(major, finished=(), current=None, minor=None, quarters=None, **changes):
    plan = {**empty_draft()["plan"], "history": done(*finished), "minor": minor}
    plan["quarters"] = {**plan["quarters"], **(quarters or {})}
    goals = {**GOALS, "current": current or major, "targets": [major], "only": [major], **changes}
    return plan, goals, routes.generate(CATALOG, plan, goals)


def outside(quarters):
    return [(c, t) for t, codes in quarters.items() for c in codes if c in NOT_LISTED or t.split()[0] not in LISTED.get(c, t)]


def outlook(major, finished, graduation, **changes):
    plan, goals, found = generate(major, finished, graduation=graduation, **changes)
    plan = {**plan, "quarters": found["routes"][0]["quarters"], "currentMajor": major}
    return found["routes"][0], fouryear.outlook(CATALOG, plan, goals, routes.evaluate_selected(CATALOG, plan, major))


class PlanTest(unittest.TestCase):
    def check(self, major, finished=(), current=None, **changes):
        _, _, found = generate(major, finished, current, **changes)
        self.assertTrue(found["routes"], found["messages"])
        for option in found["routes"]:
            self.assertEqual(outside(option["quarters"]), [], option["id"])

    def test_mathematics_keeps_to_the_departments_quarters(self):
        self.check(MAT)
        for name, finished in SWITCHERS.items():
            with self.subTest(name):
                self.check(MAT, finished, DS)
                self.check(MAT, finished, DS, tracks={MAT: "teaching"})

    def test_so_does_every_other_major_and_minor(self):
        for major, minor, finished in ((CS, "mathematics", YEAR), (EE, "mathematics", []), (ECN, "mathematics", YEAR), (DS, "mathematics", []),
                                       (CE, None, []), (ECN, "computer-science", YEAR), ("statistics-ab", "computer-science", [])):
            if minor and minors.blocked(CATALOG, minor, major):
                continue
            with self.subTest(major=major, minor=minor):
                self.check(major, finished, DS if finished else None, minor=minor)

    def test_summers_dont_get_them_either(self):
        self.check(MAT, summers=True)

    def test_a_plan_that_already_fits_isnt_remade(self):
        """These have no Math class with a limit, so the list changes nothing."""
        for major in ("statistics-ab", ECN):
            found = route(major, [])
            self.assertFalse([c for q in found["quarters"].values() for c in q if c in LISTED])
            self.assertFalse([m for m in found["messages"] if "certain quarters" in m])


class StudentsChoiceTest(unittest.TestCase):
    def test_a_locked_class_stays_with_a_note(self):
        _, _, found = generate(MAT, quarters={"Fall 2029": ["MAT 150B"]}, lockedCourses=["MAT 150B"])
        best = found["routes"][0]
        self.assertIn("MAT 150B", best["quarters"]["Fall 2029"])
        self.assertEqual(outside(best["quarters"]), [("MAT 150B", "Fall 2029")])  # Everything else still fits.
        check = next(c for c in best["checks"] if c["course"] == "MAT 150B")
        self.assertEqual(check["status"], "review")
        self.assertIn("The Math department lists MAT 150B in Winter only.", check["message"])

    def test_a_saved_plan_gets_the_note_too(self):
        plan = {**empty_draft()["plan"], "history": done(*ALMOST, "MAT 150A")}
        plan["quarters"] = {**plan["quarters"], "Fall 2027": ["MAT 150B"], "Winter 2028": ["MAT 185A"], "Spring 2028": ["MAT 116"]}
        checks = {c["course"]: c for c in routes.evaluate_selected(CATALOG, plan, MAT)["checks"]}
        self.assertEqual({c: checks[c]["status"] for c in ("MAT 150B", "MAT 185A", "MAT 116")},
                         {"MAT 150B": "review", "MAT 185A": "met", "MAT 116": "review"})
        self.assertIn("isn't on the Math department's 2026–27 list", checks["MAT 116"]["message"])

    def test_a_kept_class_can_move(self):
        _, _, found = generate(MAT, SWITCHERS["year"], DS, quarters={"Fall 2028": ["MAT 150B"]}, keepCourses=["MAT 150B"])
        self.assertTrue(found["routes"], found["messages"])
        self.assertEqual(outside(found["routes"][0]["quarters"]), [])


class WordingTest(unittest.TestCase):
    YEARS = "This follows the Math department's 2026–27 list, and assumes later years match."

    def test_the_plan_says_later_years_are_assumed(self):
        found, out = outlook(MAT, YEAR, "Spring 2030")
        self.assertTrue([m for m in found["messages"] if self.YEARS in m])
        self.assertTrue([n for n in out["notes"] if self.YEARS in n])
        self.assertIn("listed in Winter only", found["reasons"]["MAT 150B"])

    def test_an_order_that_doesnt_fit_the_goal_says_so(self):
        """MAT 150A, B and C take a fall or winter, the next winter and a spring. That's past Spring 2027."""
        full = ["UWP 001", "UWP 101", "CMN 001", "HIS 017A", "HIS 017B", "AAS 010", "ASA 001", "SPA 001", "SPA 002", "SPA 003",
                "PHY 009B", "PHY 009C", "CHE 002A", "CHE 002B", "ECN 001A", "ECN 001B", "SOC 001", "PSC 001", "NAS 001",
                "BIS 002A", "BIS 002B", "BIS 002C", "STA 013", "PHI 001", "ENL 003", "CHI 010", "AHI 001A", "MAT 185A"]
        found, out = outlook(MAT, [*ALMOST, *full], "Spring 2027")
        self.assertEqual((found["finishTerm"], outside(found["quarters"])), ("Spring 2028", []))
        self.assertFalse(out["onTime"])
        why = ("The Math department lists MAT 150A in Fall and Winter only, MAT 150B in Winter only, and MAT 150C in Spring only. "
               "In this order, the plan can't end sooner.")
        self.assertIn(why, out["reasons"])
        # With MAT 150A done, the same order fits.
        found, out = outlook(MAT, [*ALMOST, *full, "MAT 150A"], "Spring 2027")
        self.assertTrue(out["onTime"], out["reasons"])
        # A plan that's late for another reason doesn't blame the list.
        _, out = outlook(MAT, [], "Spring 2028")
        self.assertFalse([r for r in out["reasons"] if "can't end sooner" in r])


class PageTest(unittest.TestCase):
    """Graduation plan, for a student who put MAT 150B in a Fall."""

    def setUp(self):
        self.at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py"), default_timeout=120).run()
        self.at.session_state["profile"] = {**self.at.session_state["profile"], "major": MAT, "ready": True, "decided": True,
                                            "graduation": "Spring 2030", "start": "Winter 2027"}
        plan = self.at.session_state["plan"]
        self.at.session_state["plan"] = {**plan, "history": done("MAT 021A", "MAT 021B", "MAT 021C", "MAT 022A", "MAT 108"),
                                         "quarters": {**plan["quarters"], "Fall 2027": ["MAT 150A"], "Fall 2028": ["MAT 150B"]}}
        self.show()

    def show(self, dialog=None):
        if dialog:
            self.at.session_state["dialog"] = dialog
        self.at.switch_page("app_pages/plan.py").run()
        self.assertFalse(self.at.exception)

    def said(self, kind):
        return "\n".join(x.value for x in getattr(self.at, kind))

    def test_the_page_says_a_class_is_outside_its_quarters(self):
        self.assertIn("MAT 150B is in Fall 2028. The Math department lists MAT 150B in Winter only.", self.said("caption"))
        self.assertNotIn("MAT 150A is in", self.said("caption"))
        self.assertIn("Unless its department says otherwise, the plan assumes a class runs every Fall, Winter and Spring.", self.said("caption"))

    def test_the_class_says_so_and_a_move_warns_first(self):
        self.show(("class", "MAT 150B"))
        self.assertIn("The Math department lists MAT 150B in Winter only.", self.said("markdown"))
        for term, label in (("Fall 2029", "Move anyway"), ("Winter 2029", "Move to Winter 2029")):
            with self.subTest(term):
                self.at.selectbox(key="w_move_to_MAT 150B").set_value(term).run()
                self.assertEqual(self.at.button(key="move_MAT 150B").label, label)
                self.assertEqual("ask the department about Fall 2029" in self.said("markdown"), term == "Fall 2029")

    def test_dragging_a_class_to_a_quarter_it_isnt_taught_asks_first(self):
        self.show(("drop", "MAT 150B|Fall 2029"))
        self.assertIn("MAT 150B", self.at.session_state["plan"]["quarters"]["Fall 2028"])
        self.assertEqual(self.at.button(key="move_MAT 150B").label, "Move anyway")
        self.assertIn("ask the department about Fall 2029", self.said("markdown"))


class ListTest(unittest.TestCase):
    def test_the_data_matches_the_departments_page(self):
        spec = routes.offerings.LISTS["mathematics"]
        self.assertEqual({c: tuple(q) for c, q in spec["classes"].items() if len(q) < 3}, {c: q for c, q in LISTED.items() if c.startswith("MAT")})
        self.assertEqual((spec["status"], spec["year"], len(spec["classes"])), ("verified", "2026–27", 48))
        self.assertFalse(set(spec["classes"]) & NOT_LISTED)
        self.assertLessEqual(set(spec["classes"]) | NOT_LISTED, set(CATALOG["courses"]))

    def test_quarters(self):
        offerings, courses = routes.offerings, CATALOG["courses"]
        self.assertEqual(offerings.quarters(courses, "MAT 150A"), ("Fall", "Winter"))
        self.assertEqual(offerings.quarters(courses, "BIS 027A"), ("Winter",))  # The same class as MAT 027A.
        for code in ("MAT 108", "HIS 017A"):  # All year, and no list.
            self.assertTrue(all(offerings.fits(courses, code, f"{s} 2028") for s in fouryear.SEASONS))
        self.assertFalse(offerings.fits(courses, "MAT 150B", "Summer Session I 2028"))
        self.assertEqual((offerings.only(courses, "ECS 032C"), offerings.only(courses, "ECS 034"), offerings.only(courses, "MAT 150A")),
                         ("Fall", "Winter", None))
        self.assertTrue(offerings.unlisted(courses, "MAT 116"))
        self.assertFalse(offerings.unlisted(courses, "ECS 036A") or offerings.unlisted(courses, "MAT 201A"))
        self.assertIsNone(offerings.note(courses, ["MAT 108"]))


if __name__ == "__main__":
    unittest.main()
