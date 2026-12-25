"""Grades for classes that were in the plan, the GPA goal, the next plan and how late it is."""
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from planner_app import engine

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def took(course, grade, term="Fall 2026"):
    return dict(course=course, status="completed", grade=grade, term=term)


class RetakesTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def page(self, page, history, quarters, **profile):
        """One page of the app for this plan."""
        at = AppTest.from_file(APP, default_timeout=120)
        at.session_state["restored"] = True
        at.run()
        at.session_state["profile"] = {**at.session_state["profile"], "major": "data-science-bs", "ready": True, "decided": True, **profile}
        at.session_state["plan"] = dict(history=history, quarters={t: list(quarters.get(t, [])) for t in engine.TERMS})
        at.switch_page(f"app_pages/{page}.py").run()
        self.assertEqual([e.message for e in at.exception], [])
        return "\n".join(x.value for kind in (at.title, at.header, at.markdown, at.success, at.caption, at.warning, at.info, at.error, at.code) for x in kind)

    def test_failing_a_planned_class_leaves_room_for_the_retake(self):
        """The failed try isn't its own retake, and a new plan with a later retake can be used."""
        def script():
            import streamlit as st

            from backend import gpa
            from planner_app import engine, state

            state.init()
            state.set_profile(major="data-science-bs", ready=True, decided=True)
            state.add_class("MAT 021A", "Winter 2027")
            st.session_state.saved = state.add_history("MAT 021A", "Winter 2027", "F")
            st.session_state.row = gpa.trouble(state.plan())[0]
            found = engine.make_routes(state.plan(), state.profile())
            st.session_state.again = next(t for t, codes in found["routes"][0]["quarters"].items() if "MAT 021A" in codes)
            st.session_state.used = state.use_plan(found["routes"][0], found["start"])

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state["saved"])
        self.assertEqual(at.session_state["again"], "Spring 2027")
        with self.subTest("My grades"):
            self.assertEqual(at.session_state["row"]["state"], "action", at.session_state["row"]["detail"])
        with self.subTest("Use this plan"):
            self.assertIsNone(at.session_state["used"])

    def test_a_new_plan_can_be_used_after_a_planned_quarter_starts(self):
        """Winter 2027 has started and its classes aren't on My grades yet. The new plan starts in Spring 2027."""
        def script():
            import datetime as dt

            import streamlit as st

            from planner_app import engine, state

            state.init()
            state.set_profile(major="data-science-bs", ready=True, decided=True)
            for code in ("MAT 021A", "ECS 032A", "SOC 001"):
                state.add_class(code, "Winter 2027")
            real = engine.next_quarter
            engine.next_quarter = lambda today=None: real(dt.date(2027, 2, 1))
            try:
                found = engine.make_routes(state.plan(), state.profile())
                st.session_state.start = found["start"]
                st.session_state.used = state.use_plan(found["routes"][0], found["start"])
            finally:
                engine.next_quarter = real

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["start"], "Spring 2027")
        self.assertIsNone(at.session_state["used"])
        placed = [c for codes in at.session_state["plan"]["quarters"].values() for c in codes]
        self.assertEqual(len(placed), len(set(placed)))
        # They're taking these now, so they stay where they are and what comes next can build on them.
        self.assertEqual(at.session_state["plan"]["quarters"]["Winter 2027"], ["MAT 021A", "ECS 032A", "SOC 001"])
        self.assertIn("MAT 021B", at.session_state["plan"]["quarters"]["Spring 2027"])

    def test_an_incomplete_can_be_recorded_for_a_planned_class(self):
        def script():
            import streamlit as st

            from planner_app import state

            state.init()
            state.set_profile(major="data-science-bs", ready=True, decided=True)
            state.add_class("SOC 001", "Winter 2027")
            st.session_state.said = state.add_history("SOC 001", "Winter 2027", "I")

        at = AppTest.from_function(script, default_timeout=60).run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state["said"])
        self.assertEqual([h["grade"] for h in at.session_state["plan"]["history"]], ["I"])

    def test_a_planned_retake_replaces_the_old_grade_in_the_gpa_goal(self):
        """An A and an F are a 2.0. An A on the planned retake makes it a 4.0, so 3.0 can be reached."""
        history, quarters = [took("MAT 021A", "A"), took("STA 035A", "F")], {"Winter 2027": ["STA 035A"]}
        profile = dict(major="data-science-bs", tracks={}, graduation="Spring 2030", load=16, summers=False, now=None, minor=None, skipped=[])
        self.assertEqual(engine.what_if(dict(history=history, quarters=quarters), profile, {"STA 035A": "A"}), 4.0)
        said = self.page("grades", history, quarters)
        self.assertIn("What grades do I need?", said)
        self.assertNotIn("Even straight A's in your planned classes won't quite reach 3.0", said)

    def test_the_gpa_goal_keeps_old_grades_past_16_units_of_retakes(self):
        """Only the first 16 repeated units replace the old grade. After that both grades count."""
        failed = ["MAT 021A", "ECN 001A", "PSC 001", "SOC 001", "ANT 002"]
        plan = dict(history=[took(c, "F") for c in failed], quarters={"Winter 2027": failed[:4], "Spring 2027": failed[4:]})
        profile = dict(major="data-science-bs", tracks={}, graduation="Spring 2030", load=16, summers=False, now=None, minor=None, skipped=[])
        found = engine.gpa(plan, profile)
        units = sum(engine.course(c)["units"] for c in failed[3:])  # 4 + 4 + 4, then two of 5 go past 16.
        self.assertEqual((found["units"], found["staysUnits"], found["stays"]), (sum(engine.course(c)["units"] for c in failed), units, 0))
        straight_as = engine.what_if(plan, profile, dict.fromkeys(failed, "A"))
        self.assertAlmostEqual(4 * found["plannedUnits"] / (found["plannedUnits"] + units), straight_as, places=2)

    def test_a_late_finish_does_not_count_the_summer_between(self):
        """Fall 2030 is one regular quarter after Spring 2030: "Summers don't count" (engine.quarters_between), as on Switch major."""
        profile = dict(major="data-science-bs", tracks={}, graduation="Spring 2030", load=16, summers=False, now=None, minor=None, skipped=[])
        route = engine.make_routes(dict(history=[], quarters={}), profile, exact=True)["routes"][0]["quarters"]  # Never over 16 units.
        self.assertEqual(max((t for t, codes in route.items() if codes), key=engine.TERMS.index), "Fall 2030")
        self.assertEqual(engine.quarters_between("Spring 2030", "Fall 2030"), 1)
        for page in ("home", "advisor"):
            with self.subTest(page):
                self.assertIn("Fall 2030, 1 quarter late", self.page(page, [], route))
        self.assertEqual([engine.late_words("Spring 2030", t) for t in ("Summer 2030", "Winter 2031")], ["a summer late", "2 quarters late"])
