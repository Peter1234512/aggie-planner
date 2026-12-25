"""The four-year plan: 12 quarters to 180 units, GE slots, running totals and an honest on-time answer."""
import unittest

from backend import fouryear, routes
from backend.api import CATALOG
from backend.degree import term_rank
from backend.seed import TERMS, empty_draft

CS = "computer-science-bs"
FOUR_YEARS = [f"{s} {y + (s != 'Fall')}" for y in range(2026, 2030) for s in ("Fall", "Winter", "Spring")]


def settings(**extra):
    return {**dict(current=CS, targets=[], year=CATALOG["year"], load=16, start="Fall 2026", graduation="Spring 2030",
                   summers=False, breaks=[], lockedCourses=[], lockedTerms=[], tracks={}), **extra}


def build(exams=(), **extra):
    """A brand-new CS student's generated plan, as the app would save it."""
    plan = empty_draft()["plan"]
    plan["exams"] = [dict(e) for e in exams]
    goals = settings(**extra)
    result = routes.generate(CATALOG, plan, goals)
    route = result["routes"][0]
    saved = dict(plan, quarters={t: list(route["quarters"].get(t, [])) for t in TERMS})
    evaluation = routes.evaluate_selected(CATALOG, dict(saved, currentMajor=CS), CS)
    return route, saved, goals, evaluation


AP = [dict(name="Calculus BC", score=5, year=2026, posted=True),
      dict(name="English Language and Composition", score=4, year=2026, posted=True),
      dict(name="Chemistry", score=5, year=2026, posted=True)]


class NoCredit(unittest.TestCase):
    """Hand check: 12 quarters, Fall 2026 to Spring 2030, summers off, 16 units at most."""

    @classmethod
    def setUpClass(cls):
        cls.route, cls.plan, cls.goals, cls.evaluation = build()

    def test_twelve_regular_quarters_reach_180(self):
        used = [t for t in TERMS if self.plan["quarters"][t]]
        self.assertEqual(used, FOUR_YEARS)
        self.assertEqual(self.route["plannedUnits"], 180)
        self.assertEqual(self.evaluation["ledger"]["remaining"], 0)
        for term in used:
            self.assertLessEqual(self.route["units"][term], 16, term)

    def test_every_requirement_and_prerequisite_holds(self):
        self.assertEqual([r["label"] for r in self.evaluation["requirements"] if r["status"] == "remaining"], [])
        self.assertEqual([c["course"] for c in self.evaluation["checks"] if c["status"] == "missing"], [])
        placed = {c: t for t, q in self.plan["quarters"].items() for c in q}
        # The calculus and programming chains go in order.
        for a, b in (("MAT 021A", "MAT 021B"), ("MAT 021B", "MAT 021C"), ("ECS 036A", "ECS 036B"),
                     ("ECS 036B", "ECS 036C")):
            self.assertLess(term_rank(placed[a]), term_rank(placed[b]), (a, b))

    def test_on_track_banner_and_running_total(self):
        view = fouryear.view(CATALOG, self.plan, self.goals, self.evaluation)
        self.assertTrue(view["outlook"]["onTime"], view["outlook"])
        self.assertEqual(view["outlook"]["title"], "On track: you finish in Spring 2030 with 180 units.")
        self.assertEqual(view["seasons"], ["Fall", "Winter", "Spring"])
        self.assertEqual([y["label"] for y in view["years"]], ["2026–27", "2027–28", "2028–29", "2029–30"])
        self.assertEqual(view["before"], 0)
        totals = [view["running"][t]["total"] for t in FOUR_YEARS]
        self.assertEqual(totals, sorted(totals))
        self.assertEqual(totals[-1], 180)
        self.assertEqual(view["running"]["Fall 2026"]["units"], self.route["units"]["Fall 2026"])
        self.assertIn("advisor", view["outlook"]["note"])

    def test_ge_slots_hold_a_place_for_each_area(self):
        slots = self.route["slots"]
        self.assertTrue(slots)
        for code, areas in slots.items():
            self.assertTrue(set(areas) <= {"AH", "SE", "SS", "WE", "OL", "VL", "ACGH", "DD", "WC", "QL", "SL"}, code)
            self.assertIn(code, {c for q in self.plan["quarters"].values() for c in q})
            self.assertTrue(self.route["reasons"][code].startswith("Covers "), code)
        # Major courses are never slots.
        self.assertFalse({"ECS 036A", "MAT 021A", "UWP 001"} & set(slots))


class WithAP(unittest.TestCase):
    def test_ap_credit_means_fewer_courses(self):
        plain, _, _, _ = build()
        route, plan, goals, evaluation = build(AP)
        taken = [c for q in plan["quarters"].values() for c in q]
        self.assertLess(len(taken), sum(len(q) for q in plain["quarters"].values()))
        self.assertLess(route["plannedUnits"], plain["plannedUnits"])
        self.assertNotIn("MAT 021A", taken)
        self.assertNotIn("MAT 021B", taken)
        view = fouryear.view(CATALOG, plan, goals, evaluation)
        # AP units count before the first quarter, and the total still reaches 180.
        self.assertGreater(view["before"], 0)
        self.assertEqual(view["before"], evaluation["ledger"]["exam"])
        self.assertGreaterEqual(view["running"][view["outlook"]["finish"]]["total"], 180)
        self.assertTrue(view["outlook"]["onTime"], view["outlook"])


class Impossible(unittest.TestCase):
    def test_two_years_from_nothing_reports_why(self):
        route, plan, goals, evaluation = build(graduation="Spring 2028")
        view = fouryear.view(CATALOG, plan, goals, evaluation)
        out = view["outlook"]
        self.assertFalse(out["onTime"])
        self.assertEqual(out["title"], "Not on time. Here's why:")
        self.assertTrue(out["reasons"][0].startswith("Your plan ends in "), out["reasons"])
        self.assertIn("after your Spring 2028 goal", out["reasons"][0])
        # 6 quarters x 16 units = 96 < 180.
        self.assertIn("You still need 180 units, but 6 quarters at up to 16 units hold only 96. "
                      "Take more units a quarter, add summer classes or pick a later goal.", out["reasons"])
        # The longest prerequisite run (6 quarters) still fits in 6, so it is not given as a reason.
        self.assertFalse(any(r.startswith("Prerequisites put ") for r in out["reasons"]), out["reasons"])

    def test_one_year_reports_the_prerequisite_chain(self):
        _, plan, goals, evaluation = build(graduation="Fall 2027")
        out = fouryear.outlook(CATALOG, plan, goals, evaluation)
        self.assertFalse(out["onTime"])
        self.assertIn("You still need 180 units, but 4 quarters at up to 16 units hold only 64. "
                      "Take more units a quarter, add summer classes or pick a later goal.", out["reasons"])
        chain = [r for r in out["reasons"] if r.startswith("Prerequisites put ")]
        self.assertEqual(len(chain), 1, out["reasons"])
        self.assertIn("MAT 021A → MAT 021B → MAT 021C", chain[0])
        self.assertIn("and only 4 are left through Fall 2027.", chain[0])

    def test_goal_before_start(self):
        plan = empty_draft()["plan"]
        goals = settings(start="Fall 2027", graduation="Spring 2027")
        evaluation = routes.evaluate_selected(CATALOG, dict(plan, currentMajor=CS), CS)
        self.assertEqual(fouryear.limits(CATALOG, plan, goals, evaluation),
                         ["Your graduation goal, Spring 2027, is before your next quarter, Fall 2027. Pick a later goal."])

    def test_empty_plan(self):
        plan = empty_draft()["plan"]
        evaluation = routes.evaluate_selected(CATALOG, dict(plan, currentMajor=CS), CS)
        out = fouryear.outlook(CATALOG, plan, settings(), evaluation)
        self.assertFalse(out["onTime"])
        self.assertEqual(out["title"], "Not on time. Here's why:")
        self.assertIn("You're 180 units short of 180.", out["reasons"])


class Pieces(unittest.TestCase):
    def test_offering_marks(self):
        posted = dict(CATALOG, available={"Fall 2026": ["ECS 036A"]})
        self.assertEqual(fouryear.offering(posted, "ECS 036A", "Fall 2026"), "posted")
        self.assertEqual(fouryear.offering(posted, "VEN 003", "Fall 2026"), "missing")
        self.assertEqual(fouryear.offering(posted, "VEN 003", "Fall 2028"), "unposted")

    def test_light_and_heavy_quarters_are_notes_not_reasons(self):
        plan = empty_draft()["plan"]
        plan["quarters"]["Fall 2026"] = ["MAT 021A", "ECS 036A", "CHE 002A", "UWP 001", "VEN 003"]
        plan["quarters"]["Winter 2027"] = ["MAT 021B"]
        evaluation = routes.evaluate_selected(CATALOG, dict(plan, currentMajor=CS), CS)
        out = fouryear.outlook(CATALOG, plan, settings(), evaluation)
        self.assertIn("Fall 2026 has 20 units, more than the 16 you'd like. Going over can help you graduate on time.", out["notes"])
        self.assertTrue(any(n.startswith("Winter 2027 has 4 units. Full time is 12 or more.") for n in out["notes"]))

    def test_running_total_counts_dated_history_in_its_quarter(self):
        plan = empty_draft()["plan"]
        plan["history"] = [dict(course="MAT 021A", status="completed", grade="B", term="Fall 2026"),
                           dict(course="ECS 036A", status="in_progress", term="Winter 2027")]
        plan["exams"] = [dict(name="Chemistry", score=5, year=2026, posted=True)]
        plan["quarters"]["Spring 2027"] = ["MAT 021B"]
        goals = settings(start="Spring 2027")
        evaluation = routes.evaluate_selected(CATALOG, dict(plan, currentMajor=CS), CS)
        view = fouryear.view(CATALOG, plan, goals, evaluation)
        self.assertEqual(view["before"], evaluation["ledger"]["exam"])
        self.assertEqual(view["running"]["Fall 2026"]["units"], 4)
        self.assertEqual(view["running"]["Winter 2027"]["units"], 4)
        self.assertEqual(view["running"]["Spring 2027"]["units"], 4)
        self.assertEqual(view["running"]["Spring 2027"]["total"], view["before"] + 12)

    def test_summer_column_only_when_used(self):
        plan = empty_draft()["plan"]
        self.assertNotIn("Summer", fouryear.grid(plan, settings())[1])
        self.assertIn("Summer", fouryear.grid(plan, settings(summers=True))[1])
        plan["quarters"]["Summer 2027"] = ["VEN 003"]
        self.assertIn("Summer", fouryear.grid(plan, settings())[1])

    def test_chain_follows_planned_prerequisites(self):
        quarters = {"Fall 2026": ["MAT 021A"], "Winter 2027": ["MAT 021B"], "Spring 2027": ["MAT 021C", "VEN 003"]}
        self.assertEqual(fouryear.chain(CATALOG, quarters), ["MAT 021A", "MAT 021B", "MAT 021C"])


class Endpoint(unittest.TestCase):
    def test_api_returns_the_view(self):
        from fastapi.testclient import TestClient
        from backend.api import app
        _, plan, goals, _ = build()
        response = TestClient(app).post("/api/fouryear", json={"plan": plan, "settings": goals})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertTrue(body["outlook"]["onTime"])
        self.assertEqual(body["loads"], [12, 13, 14, 15, 16, 17])


if __name__ == "__main__":
    unittest.main()
