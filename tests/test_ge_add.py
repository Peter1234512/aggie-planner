"""Add my GEs to my plan: every GE covered, never later than a new plan, and the student's own classes stay put."""
import copy
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import breadth, ge_picker, ge_swap
from backend.sections import REAL_OFFERINGS
from planner_app import engine, progress, state
from planner_app.engine import CATALOG, TERMS

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
SAMPLE = {**state.DEFAULT_PROFILE, "ready": True, "minor": "mathematics"}


def planned(plan, route):
    return {**plan, "quarters": {**plan["quarters"], **{t: list(q) for t, q in route["quarters"].items()}}}


def without(plan, codes):
    return {**plan, "quarters": {t: [c for c in q if c not in codes] for t, q in plan["quarters"].items()}}


def everything(plan):
    return [c for q in plan["quarters"].values() for c in q]


def units(plan):
    return {t: sum(engine.course(c)["units"] for c in q) for t, q in plan["quarters"].items()}


def uncovered(plan, profile):
    counts = ge_picker.counters(engine.evaluate(plan, profile))
    return [r["name"] for r in [counts["total"], *counts["areas"], *counts["skills"]] if r["need"]]


class PlannerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.empty = {**state.empty_plan(), "history": copy.deepcopy(state.SAMPLE_HISTORY)}
        cls.scratch = engine.make_routes(cls.empty, SAMPLE)["routes"][0]
        cls.plan = planned(cls.empty, cls.scratch)

    def test_the_six_spots_come_back_on_time(self):
        bare = without(self.plan, self.scratch["slots"])
        self.assertTrue(uncovered(bare, SAMPLE))
        found = engine.add_ges(bare, SAMPLE)
        new = planned(bare, found["route"])
        self.assertEqual(uncovered(new, SAMPLE), [])
        self.assertLessEqual(max(units(new).values()), 16)
        self.assertEqual((found["route"]["finishTerm"], found["on_time"]), ("Spring 2030", True))
        self.assertTrue(progress.finish(new, SAMPLE, engine.evaluate(new, SAMPLE))["complete"])
        for term, codes in bare["quarters"].items():
            self.assertLessEqual(set(codes), set(new["quarters"][term]), term)  # Nothing else moved.

    def test_no_plan_yet_makes_the_whole_plan(self):
        found = engine.add_ges(self.empty, SAMPLE)
        self.assertEqual(found["route"]["finishTerm"], self.scratch["finishTerm"])
        self.assertEqual(uncovered(planned(self.empty, found["route"]), SAMPLE), [])

    def test_never_later_than_a_plan_from_scratch(self):
        tried = 0
        for major in filter(engine.modeled, CATALOG["majors"]):
            for minor in (None, "mathematics", "business", "economics"):
                if minor and minor not in engine.minor_ids(major):
                    continue
                profile = {**state.DEFAULT_PROFILE, "major": major, "minor": minor, "tracks": {}, "ready": True}
                new = engine.make_routes(state.empty_plan(), profile)["routes"][0]
                bare = without(planned(state.empty_plan(), new), new["slots"])
                with self.subTest(major=major, minor=minor):
                    tried += 1
                    route = engine.add_ges(bare, profile)["route"]
                    after = planned(bare, route)
                    self.assertLessEqual(TERMS.index(route["finishTerm"]), TERMS.index(new["finishTerm"]))
                    self.assertEqual(uncovered(after, profile), [])
                    heavy = {t: n for t, n in units(after).items() if n > profile["load"]}
                    self.assertEqual(heavy, route["over"])
                    self.assertTrue(route["meetsTarget"] or not heavy)  # It goes over only to graduate on time.
        self.assertEqual(tried, 41)

    def test_missing_major_classes_are_planned_too(self):
        bare = without(self.plan, [*self.scratch["slots"], *self.plan["quarters"]["Fall 2028"]])
        found = engine.add_ges(bare, SAMPLE)
        new = planned(bare, found["route"])
        self.assertTrue(found["on_time"])
        self.assertTrue(progress.finish(new, SAMPLE, engine.evaluate(new, SAMPLE))["complete"])

    def test_own_classes_stay_where_they_are(self):
        bare = without(self.plan, self.scratch["slots"])
        bare["quarters"]["Fall 2027"].append("MUS 010")
        found = engine.add_ges(bare, SAMPLE, ["MUS 010"])
        self.assertIn("MUS 010", found["route"]["quarters"]["Fall 2027"])
        self.assertTrue(found["on_time"])

    def test_too_many_units_in_one_quarter_says_where(self):
        mine = list(self.scratch["slots"])
        bare = without(self.plan, mine)
        bare["quarters"]["Winter 2027"] += mine
        found = engine.add_ges(bare, SAMPLE, bare["quarters"]["Winter 2027"])
        self.assertIsNone(found["route"])
        self.assertEqual([t for t, _ in found["full"]], ["Winter 2027"])

    def test_only_fixes_that_work_are_shown(self):
        late = {**SAMPLE, "graduation": "Spring 2029"}
        found = engine.add_ges(self.empty, late)
        self.assertFalse(found["on_time"])
        fixes = engine.ge_fixes(self.empty, late)
        self.assertTrue(fixes)
        for what, change, finish in fixes:
            with self.subTest(what):
                again = engine.add_ges(self.empty, {**late, **change})
                self.assertEqual((again["on_time"], again["route"]["finishTerm"]), (True, finish))


class TimesTest(unittest.TestCase):
    """Winter 2027 has posted times for a few GEs. When it's a tie, the plan uses one that fits."""

    def setUp(self):
        self.week = copy.deepcopy(state.DEFAULT_WEEK)
        self.term = "Winter 2027"
        empty = {**state.empty_plan(), "history": copy.deepcopy(state.SAMPLE_HISTORY)}
        self.route = engine.make_routes(empty, SAMPLE)["routes"][0]
        # A plan that holds a social science spot in Winter 2027 with a class that has no posted times.
        quarters = {t: [c for c in q if c not in ("UWP 007", "EDU 119")] for t, q in self.route["quarters"].items()}
        quarters[self.term].append("SOC 002")
        self.plan = {**empty, "quarters": {**empty["quarters"], **quarters}}
        self.trial = dict(self.route, quarters=quarters, slots={"SOC 002": ["SS"]}, reasons={"SOC 002": "Covers Social sciences."})

    def test_a_tie_goes_to_posted_times_that_fit(self):
        self.assertFalse(engine.has_times(self.term, "SOC 002", self.week))
        after = engine._with_times(self.trial, self.plan, SAMPLE, self.week)
        new = next(iter(after["slots"]))
        self.assertNotEqual(new, "SOC 002")
        self.assertIn(new, REAL_OFFERINGS[self.term])
        self.assertIn("SS", breadth.designations(new, self.term))
        self.assertEqual(engine.course(new)["units"], engine.course("SOC 002")["units"])
        self.assertTrue(engine.times_fit(self.term, after["quarters"][self.term], new, self.week))
        self.assertEqual(after["reasons"], {new: "Covers Social sciences."})
        self.assertFalse(uncovered(planned(self.plan, after), SAMPLE) and not uncovered(self.plan, SAMPLE))

    def test_a_full_week_keeps_the_pick(self):
        self.week["blocked"] = [dict(label="Work", days=[0, 1, 2, 3, 4], start=420, end=1320)]
        self.assertIsNone(engine.check_week(self.week))
        after = engine._with_times(self.trial, self.plan, SAMPLE, self.week)
        self.assertEqual(after["slots"], {"SOC 002": ["SS"]})
        self.assertFalse(engine.times_fit(self.term, after["quarters"][self.term], "SOC 002", self.week))


class TradeTest(unittest.TestCase):
    def test_a_trade_never_makes_anything_worse(self):
        empty = {**state.empty_plan(), "history": copy.deepcopy(state.SAMPLE_HISTORY)}
        route = engine.make_routes(empty, SAMPLE)["routes"][0]
        plan = {**planned(empty, route), "currentMajor": "data-science-bs", "minor": "mathematics", "tracks": {}}
        spots = [(t, c) for t, q in plan["quarters"].items() for c in q if c in breadth.HISTORY]
        music = [c for c in ge_swap.open_classes(CATALOG, plan) if c.startswith("MUS ")]
        new, traded = ge_swap.trade(CATALOG, plan, "data-science-bs", spots,
                                    lambda now, *_: [c for c in music if c not in everything(now)])
        self.assertTrue(traded)
        # Each of these also covers American History & Institutions, and no music class does. So one stays.
        self.assertLess(len(traded), len(spots))
        after = engine.evaluate(new, SAMPLE)
        self.assertNotIn("remaining", {r["status"] for r in after["requirements"]})
        self.assertEqual(after["ledger"]["remaining"], 0)
        self.assertEqual({t: len(q) for t, q in new["quarters"].items()}, {t: len(q) for t, q in plan["quarters"].items()})


class PageTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)
        self.at = AppTest.from_file(APP, default_timeout=120).run()
        self.press("Try a sample student")
        self.slots = list(self.at.session_state["meta"]["slots"])

    def press(self, label):
        next(b for b in self.at.button if b.label == label).click().run()
        self.assertFalse(self.at.exception)

    def take_out(self):
        self.at.session_state["plan"] = without(self.at.session_state["plan"], self.slots)
        self.at.session_state["meta"]["slots"] = {}
        self.at.switch_page("app_pages/ge.py").run()

    def said(self):
        return "\n".join([m.value for m in self.at.markdown] + [s.value for s in self.at.success] + [c.value for c in self.at.caption]
                         + [w.value for w in self.at.warning])

    def test_one_press_a_preview_and_undo(self):
        self.take_out()
        before = copy.deepcopy(self.at.session_state["plan"]["quarters"])
        self.assertIn("You still need about **4 GE classes**", self.said())
        self.press("Add my GEs to my plan")
        said = self.said()
        self.assertIn("Every GE is covered, and you'd finish in **Spring 2030**, on time.", said)
        self.assertIn("Arts & Humanities", said)
        self.assertRegex(said, r"\*\*Fall 2027\*\* · 8 → 16 units")
        self.assertIn("no times yet", said)
        self.assertIn("2 classes here are only so you still reach 180 units.", said)
        self.assertIn("guess from this year's catalog", said)
        self.assertEqual(self.at.session_state["plan"]["quarters"], before)  # Nothing saved yet.
        self.press("Use this plan")
        self.assertIn("**Every GE is covered.**", self.said())
        self.assertTrue(self.at.session_state["meta"]["slots"])
        self.assertIn("**You updated this plan.**", self.said())
        self.press("Undo it")
        self.assertEqual(self.at.session_state["plan"]["quarters"], before)

    def test_cancel_changes_nothing(self):
        self.take_out()
        before = copy.deepcopy(self.at.session_state["plan"])
        self.press("Add my GEs to my plan")
        self.press("Cancel")
        self.assertEqual(self.at.session_state["plan"], before)
        self.assertIn("Where you stand", [h.value for h in self.at.header])

    def test_spots_that_were_kept_can_still_be_picked(self):
        kept, gone = self.slots[:2], self.slots[2:]
        self.at.session_state["plan"] = without(self.at.session_state["plan"], gone)
        self.at.session_state["meta"]["slots"] = {c: a for c, a in self.at.session_state["meta"]["slots"].items() if c in kept}
        self.at.switch_page("app_pages/ge.py").run()
        self.press("Add my GEs to my plan")
        self.press("Use this plan")
        self.assertLess(set(kept), set(self.at.session_state["meta"]["slots"]))

    def test_covered_plans_have_no_button(self):
        self.at.switch_page("app_pages/ge.py").run()
        self.assertNotIn("Add my GEs to my plan", [b.label for b in self.at.button])

    def test_a_fix_changes_the_goal(self):
        self.take_out()
        self.at.session_state["plan"] = {**state.empty_plan(), "history": self.at.session_state["plan"]["history"]}
        self.at.session_state["profile"] = {**self.at.session_state["profile"], "graduation": "Spring 2029"}
        self.at.run()
        self.press("Add my GEs to my plan")
        self.assertIn("it doesn't all fit by Spring 2029", self.said())
        fix = next(b for b in self.at.button if (b.key or "").startswith("ge_fix_"))
        self.press(fix.label)
        self.assertTrue(any("on time" in s.value for s in self.at.success))

    def test_adding_by_hand_shows_the_new_total(self):
        def script():
            from planner_app import state, ui

            state.init()
            ui.unit_change("Winter 2027", ["STA 035A"], ["STA 035A", "SOC 001"])
            ui.unit_change("Fall 2027", ["STA 035A"] * 4, ["STA 035A"] * 4 + ["SOC 001"])

        at = AppTest.from_function(script).run()
        self.assertEqual([c.value for c in at.caption], ["Winter 2027 goes from 4 to 9 units.", "Fall 2027 goes from 16 to 21 units."])
        self.assertEqual([w.value for w in at.warning], ["That's more than the 16 units a quarter you'd like."])


if __name__ == "__main__":
    unittest.main()
