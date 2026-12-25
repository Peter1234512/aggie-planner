"""The quickest switch, with a date: plans for someone who hasn't switched yet, and the date on both pages."""
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
DS, CS = "data-science-bs", "computer-science-bs"


def run(script, **kwargs):
    at = AppTest.from_function(script, default_timeout=120, kwargs=kwargs).run()
    assert not at.exception, at.exception
    return at.session_state


def switched(history, major, target, minor=None, load=16, graduation="Spring 2030"):
    """A made-up student whose plan is for `target` while they're still in `major`."""
    import streamlit as st

    from planner_app import engine, state

    state.init()
    ss = st.session_state
    ss.plan = dict(state.empty_plan(), history=[dict(course=c, status="completed", grade="A", term="Fall 2026") for c in history])
    state.set_profile(major=major, minor=minor, load=load, graduation=graduation, ready=True)

    def use(found):
        best = next(r for r in found["routes"] if r["id"] == found["comparison"]["recommended"])
        assert state.apply_route(best, found["start"]) is None

    use(engine.make_routes(state.plan(), state.profile()))
    ss.dates_before = engine.switch_dates(state.plan(), state.profile())
    ss.faster = {t: engine.sooner(state.plan(), state.profile(), t, None,
                                  engine.switch_summary(state.plan(), state.profile(), t)["milestones"]["apply"]["term"])
                 for t in ("computer-science-bs", "statistics-bs") if t != major}
    ss.found = engine.switch_plan(state.plan(), state.profile(), target)
    ss.other_way = engine.switch_plan(state.plan(), state.profile(), target, prefer="graduate")
    assert state.switch_major(target, None, ss.found["route"], ss.found["start"]) is None
    ss.first = {t: list(q) for t, q in state.plan()["quarters"].items()}
    use(engine.make_routes(state.plan(), state.profile(), ss.kept + state.locks()))  # Remake my plan
    ss.dates = engine.switch_dates(state.plan(), state.profile())


class PlanTest(unittest.TestCase):
    STUDENT = ("MAT 021A", "ECS 032A", "STA 035A")

    def test_remade_plan_is_for_someone_still_applying(self):
        ss = run(switched, history=self.STUDENT, major=DS, target=CS)
        self.assertEqual((ss.profile["now"], ss.profile["major"]), (DS, CS))
        for quarters in (ss.first, ss.plan["quarters"]):
            self.assertIn("ECS 032B", quarters["Winter 2027"])
            self.assertFalse([c for q in quarters.values() for c in q if c.startswith("ECS 036")])
        self.assertIsNone(ss.dates_before)  # No switch is planned yet.
        dates = ss.dates["dates"]
        self.assertEqual([dates[k]["term"] for k in ("prep", "apply", "decision", "degree")],
                         ["Winter 2028", "Spring 2028", None, "Spring 2030"])
        self.assertEqual([(c["course"], c["only"]) for c in ss.dates["chain"]],
                         [("ECS 032B", None), ("ECS 032C", "Fall"), ("ECS 034", "Winter")])
        self.assertEqual(ss.dates["needed"], [])

    def test_faster_only_when_the_planner_finds_it(self):
        ss = run(switched, history=self.STUDENT, major=DS, target=CS)
        self.assertEqual(ss.faster, {CS: [], "statistics-bs": [("summer", "Fall 2027")]})

    def test_soonest_switch_and_soonest_graduation_can_differ(self):
        ss = run(switched, history=("MAT 021A", "MAT 021B", "MAT 021C", "PHY 009A"), major="computer-engineering-bs",
                 target="statistics-ab", load=15, graduation="Spring 2031")
        from backend.degree import term_rank
        first, second = ss.found, ss.other_way
        self.assertLess(term_rank(first["apply"]), term_rank(second["apply"]))
        self.assertGreater(term_rank(first["finish"]), term_rank(second["finish"]))
        self.assertEqual(first["other"], dict(prefer="graduate", apply=second["apply"], finish=second["finish"]))
        self.assertEqual(second["other"], dict(prefer="switch", apply=first["apply"], finish=first["finish"]))

    def test_saving_undo_and_being_in_the_new_major(self):
        def script():
            import copy
            import json

            import streamlit as st

            from planner_app import engine, state

            ss = st.session_state
            state.init()
            state.load_sample(minor=None)
            found = engine.switch_plan(state.plan(), state.profile(), "computer-science-bs")
            ss.errors = [state.switch_major("computer-science-bs", None, found["route"], found["start"])]
            text = state.export_text()
            ss.errors.append(state.import_text(text))
            ss.opened = [state.profile()["now"], ss.before["now"]]
            ss.errors.append(state.in_new_major())
            ss.approved = copy.deepcopy(state.profile())
            ss.approved_dates = engine.switch_dates(state.plan(), state.profile())
            ss.errors.append(state.undo_switch())
            ss.undone = state.profile()["now"]
            ss.errors.append(state.switch_major("data-science-bs"))  # Changed their mind: back to the major they're in.
            ss.back = copy.deepcopy(state.profile())

            saved = json.loads(text)
            ss.bad = []
            for wrong in ("no-such-major", 5):
                ss.bad.append(state.import_text(json.dumps({**saved, "profile": {**saved["profile"], "now": wrong}})))
            del saved["profile"]["now"], saved["before"]["now"]  # Saved before the app kept two majors.
            ss.errors.append(state.import_text(json.dumps(saved)))
            ss.older = [state.profile()["now"], ss.before["now"]]

        ss = run(script)
        self.assertEqual(ss.errors, [None] * 6)
        self.assertEqual(ss.opened, [DS, None])
        self.assertEqual((ss.approved["major"], ss.approved["now"], ss.approved_dates), (CS, None, None))
        self.assertEqual(ss.undone, DS)
        self.assertEqual((ss.back["major"], ss.back["now"]), (DS, None))
        self.assertTrue(all("major this app doesn't know" in message for message in ss.bad))
        self.assertEqual(ss.older, [None, None])


class PageTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def press(self, at, label):
        next(b for b in at.button if b.label == label).click().run()
        self.assertFalse(at.exception)

    def text(self, at):
        return "\n".join(x.value for x in [*at.header, *at.markdown, *at.caption])

    def test_date_on_both_pages_after_the_switch(self):
        at = AppTest.from_file(APP, default_timeout=120).run()
        self.press(at, "Try a sample student")
        at.switch_page("app_pages/switch.py").run()
        at.selectbox(key="w_switch_target").select(CS).run()
        answer, path = "You could be in Computer Science by Spring 2028", "Finish your prep: **Winter 2028** → Apply: **Spring 2028**"
        self.assertTrue(at.header[0].value.startswith(answer))
        text = self.text(at)
        for words in (path, "if you're approved", "needs review", "**ECS 032C** (fall only), then **ECS 034** (winter only)",
                      "Summer classes or 17 units a quarter wouldn't make it sooner."):
            self.assertIn(words, text)
        self.assertNotIn("I'm in the new major now", [b.label for b in at.button])
        self.press(at, "Switch my plan to this major")
        self.press(at, "Switch my plan")

        at.switch_page("app_pages/plan.py").run()
        self.assertIn(answer, self.text(at))
        self.press(at, "Remake my plan")
        self.press(at, "Use this plan")
        self.assertIn("ECS 032B", at.session_state.plan["quarters"]["Winter 2027"])
        text = self.text(at)
        for words in (answer, path, "You're still in Data Science B.S."):
            self.assertIn(words, text)

        at.switch_page("app_pages/switch.py").run()  # Opens on the switch they've planned.
        self.assertFalse(at.exception)
        self.assertTrue(at.header[0].value.startswith(answer))
        self.assertIn("Update my plan with these choices", [b.label for b in at.button])
        self.press(at, "I'm in the new major now")
        self.assertIsNone(at.session_state.profile["now"])
        self.assertNotIn(answer, self.text(at))
        at.switch_page("app_pages/plan.py").run()
        self.assertFalse(at.exception)
        self.assertNotIn(answer, self.text(at))
        self.assertIn("**You said you're in Computer Science B.S. now.**", self.text(at))

    def test_data_science_is_a_lottery(self):
        at = AppTest.from_file(APP, default_timeout=120).run()
        self.press(at, "Try a sample student")
        at.session_state.profile = {**at.session_state.profile, "major": "statistics-bs", "minor": None}
        at.switch_page("app_pages/switch.py").run()
        at.selectbox(key="w_switch_target").select(DS).run()
        self.assertFalse(at.exception)
        self.assertIn("picks students at random", self.text(at))
        self.assertNotIn("if you're approved", at.header[0].value)

    def test_a_major_without_rules_has_no_date(self):
        at = AppTest.from_file(APP, default_timeout=120).run()
        self.press(at, "Try a sample student")
        at.switch_page("app_pages/switch.py").run()
        at.selectbox(key="w_switch_target").select("ecological-management-restoration-bs").run()
        self.press(at, "Plan as if I switched")
        self.press(at, "Only change my major")
        at.switch_page("app_pages/plan.py").run()
        self.assertFalse(at.exception)
        self.assertIn("We can't give you a date for Ecological Management & Restoration yet.", self.text(at))
        self.press(at, "I'm in the new major now")
        self.assertEqual(json.dumps(at.session_state.profile["now"]), "null")


if __name__ == "__main__":
    unittest.main()
