"""Deciding on a major before the first plan: setup, the steps on Home, Switch major and Graduation plan."""
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from planner_app import state, words

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
DS, CS = "data-science-bs", "computer-science-bs"
FIRST = "Say if you might switch first"


class FirstMajorTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)
        self.at = AppTest.from_file(APP, default_timeout=120).run()

    def ok(self):
        self.assertFalse(self.at.exception, self.at.exception)

    def press(self, label):
        next(b for b in self.at.button if b.label == label).click().run()
        self.ok()

    def labels(self):
        return [b.label for b in self.at.button]

    def text(self):
        return "\n".join(x.value for x in [*self.at.title, *self.at.header, *self.at.subheader, *self.at.markdown, *self.at.caption])

    def set_up(self, decided, major=DS):
        self.at.selectbox(key="w_goal_major_start").select(major).run()
        self.at.segmented_control(key="w_goal_decided_start").set_value(decided).run()
        self.press("Let's go")

    def go(self, page):
        self.at.switch_page(f"app_pages/{page}.py").run()
        self.ok()

    def steps(self):
        """The steps on Home, in order: the big one first, then the links."""
        lines = [m.value for m in self.at.markdown]
        big = next(m for m in lines if m.startswith("**") and "  \n" in m).split("**")[1]
        return [big] + [p.proto.label for p in self.at.get("page_link")]

    def test_setup_starts_with_no_major_and_asks_about_switching(self):
        self.assertIsNone(self.at.selectbox(key="w_goal_major_start").value)
        self.assertNotIn("Let's go", self.labels())
        self.assertTrue(next(b for b in self.at.button if b.label == "Pick your major first").disabled)
        self.at.selectbox(key="w_goal_major_start").select(DS).run()  # The one the app starts with has to be picked too.
        self.assertTrue(next(b for b in self.at.button if b.label == FIRST).disabled)
        self.assertEqual(self.at.segmented_control(key="w_goal_decided_start").options, ["No, I'm staying", "Yes or maybe"])
        self.assertIsNone(self.at.segmented_control(key="w_goal_decided_start").value)

    def test_a_student_who_stays_never_needs_switch_major(self):
        self.set_up(True)
        self.assertEqual(self.at.title[0].value, "Let's make your graduation plan")
        self.assertEqual(self.steps()[:3], ["Add the classes you've already taken", "Decide on your major (done)",
                                            "Make your graduation plan"])
        self.go("plan")
        self.assertIn("This plan is for **Data Science B.S.** with no minor. Thinking of switching? Do that first.", self.text())
        self.press("Use this plan")
        self.assertTrue(any(self.at.session_state.plan["quarters"].values()))
        self.assertEqual((self.at.session_state.profile["major"], self.at.session_state.profile["now"]), (DS, None))
        self.assertNotIn("Switch major", self.labels())  # Only before the first plan.

    def test_a_student_who_may_switch_gets_a_first_plan_for_the_new_major(self):
        self.set_up(False)
        self.assertEqual(self.at.title[0].value, "Switch major")
        self.assertIn("I'm staying in Data Science", self.labels())
        self.at.selectbox(key="w_switch_target").select(CS).run()
        self.ok()
        text = self.text()
        self.assertNotIn("B.S..", text)
        self.assertNotIn("You won't need these if you switch", text)
        self.assertFalse([b for b in self.labels() if b.startswith("Switch my plan")])
        self.press("Make a plan for this major")
        self.assertIn("This plan is for **Computer Science B.S.** It doesn't file anything", self.text())
        self.assertNotIn("Only change my major", self.labels())
        self.press("Use this plan")
        ss = self.at.session_state
        self.assertEqual((ss.profile["major"], ss.profile["now"], ss.profile["decided"]), (CS, DS, True))
        planned = {c for q in ss.plan["quarters"].values() for c in q}
        self.assertIn("ECS 122A", planned)
        self.go("plan")
        self.assertFalse(any("still missing" in h.value.lower() for h in self.at.header))
        self.go("home")
        self.assertIn("Decide on your major (done)", self.steps())
        self.press_undo()

    def press_undo(self):
        """Undo goes back to no plan, still deciding."""
        self.go("plan")
        self.press("Undo the switch")
        ss = self.at.session_state
        self.assertEqual((ss.profile["major"], ss.profile["now"], ss.profile["decided"]), (DS, None, False))
        self.assertFalse(any(ss.plan["quarters"].values()))

    def test_plan_styles_can_be_compared_for_the_new_major(self):
        self.set_up(False)
        self.at.selectbox(key="w_switch_target").select(CS).run()
        self.press("Make a plan for this major")
        self.press("Compare plan styles")
        self.go("plan")
        self.assertIn("This plan is for **Computer Science B.S.** with no minor. You're still in Data Science B.S.\n", self.text() + "\n")
        self.press("Use this plan")
        self.assertIn("ECS 122A", {c for q in self.at.session_state.plan["quarters"].values() for c in q})

    def test_staying_takes_one_press(self):
        self.set_up(False)
        self.go("home")
        self.assertEqual(self.steps()[0], "Add the classes you've already taken")
        self.assertIn("Decide on your major", self.steps())
        self.go("switch")
        self.press("I'm staying in Data Science")
        self.assertTrue(self.at.session_state.profile["decided"])
        self.go("home")
        self.assertIn("Decide on your major (done)", self.steps())

    def test_staying_after_all_drops_the_new_major(self):
        self.set_up(False)
        self.at.selectbox(key="w_switch_target").select(CS).run()
        self.press("Make a plan for this major")
        self.press("Compare plan styles")
        self.go("switch")
        self.press("I'm staying in Data Science")
        profile = self.at.session_state.profile
        self.assertEqual((profile["major"], profile["now"], profile["decided"]), (DS, None, True))

    def test_a_major_without_every_rule_still_has_a_way_forward(self):
        self.set_up(False, "sociology-ab")
        self.assertIn("Then go on to your plan.", self.text())
        self.press("I'm staying in Sociology")
        self.assertTrue(self.at.session_state.profile["decided"])
        self.go("plan")

    def test_switch_major_comes_before_the_plan_in_the_menu(self):
        source = Path(APP).read_text()
        order = [source.index(f'title="{t}"') for t in ("Home", "My grades", "Switch major", "Graduation plan", "Pick GEs", "Course ratings",
                                                        "Weekly schedule", "Due dates", "Advisor", "Look up")]
        self.assertEqual(order, sorted(order))
        # The top row of a laptop fits ten (theme.css). Check there before adding one.
        self.assertEqual(source.count("st.Page(") - source.count('visibility="hidden"'), 10)

    def test_due_dates_opens_from_the_bell_and_not_from_home(self):
        self.assertIn('title="Due dates", icon=":material/event_upcoming:", visibility="hidden"', Path(APP).read_text())
        self.assertIn('st.page_link("app_pages/due.py"', (Path(APP).parent / "planner_app/account.py").read_text())
        self.press("Try a sample student")
        self.assertNotIn("Add your due dates", " ".join(p.proto.label for p in self.at.get("page_link")))


class SavedTest(unittest.TestCase):
    """Plans saved before the app asked about switching."""

    def opened(self, change):
        def script(change):
            import json

            import streamlit as st

            from planner_app import state

            state.init()
            state.load_sample()
            saved = json.loads(state.export_text())
            for key, value in change.items():
                if value == "gone":
                    saved["profile"].pop(key)
                elif key == "plan":
                    saved["plan"] = value
                else:
                    saved["profile"][key] = value
            st.session_state.said = state.import_text(json.dumps(saved))
            st.session_state.is_decided = state.decided()

        at = AppTest.from_function(script, default_timeout=120, kwargs=dict(change=change)).run()
        self.assertFalse(at.exception)
        return at.session_state

    def test_a_plan_with_classes_counts_as_decided(self):
        ss = self.opened({"decided": "gone"})
        self.assertIsNone(ss.said)
        self.assertTrue(ss.is_decided)

    def test_a_plan_with_no_classes_does_not(self):
        ss = self.opened({"decided": "gone", "plan": dict(history=[], quarters={})})
        self.assertIsNone(ss.said)
        self.assertFalse(ss.is_decided)

    def test_still_deciding_is_kept(self):
        self.assertFalse(self.opened({"decided": False}).is_decided)

    def test_a_damaged_answer_is_refused(self):
        for bad in ("yes", 1, []):
            self.assertIn("doesn't understand", self.opened({"decided": bad}).said)

    def test_names_end_with_one_period(self):
        self.assertEqual([words.end("Computer Science B.S."), words.end("Undeclared")], ["Computer Science B.S.", "Undeclared."])
        self.assertIsNone(state.check_profile({**state.DEFAULT_PROFILE, "decided": None}))


if __name__ == "__main__":
    unittest.main()
