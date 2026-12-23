"""Switching the plan to another major: unneeded classes, the new plan, saving and undo."""
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def run(script):
    at = AppTest.from_function(script, default_timeout=120).run()
    assert not at.exception, at.exception
    return at.session_state


class SwitchPlanTest(unittest.TestCase):
    def test_sample_student_to_computer_science(self):
        def script():
            import streamlit as st

            from planner_app import engine, state

            state.init()
            state.load_sample(minor=None)
            st.session_state.found = engine.switch_plan(state.plan(), state.profile(), "computer-science-bs")
            st.session_state.mine = {c: t for t, codes in state.plan()["quarters"].items() for c in codes}
            st.session_state.terms = engine.TERMS

        result = run(script)
        found, mine = result.found, result.mine
        rows = {r["course"]: r for r in found["unneeded"]}
        self.assertIn("STA 108", rows)
        self.assertEqual(rows["STA 108"]["was"], ["Methods and computing"])
        self.assertEqual(rows["STA 035A"]["retake"], "F")
        self.assertEqual(rows["MAT 167"]["option"], "Mathematics elective")
        # Still count for Computer Science, a GE or writing, or were only free units before.
        for code in ("MAT 021B", "ECS 032B", "MAT 108", "STA 131A", "AAS 010", "UWP 101", "UWP 007", "EDU 185"):
            self.assertNotIn(code, rows)
        self.assertEqual([r["course"] for r in found["only_ge"]], ["ECS 017", "STA 035C", "ECS 111"])
        order = [result.terms.index(r["term"]) for r in found["unneeded"]]
        self.assertEqual(order, sorted(order))
        # The new plan is whole, on time, and works without every class on the list.
        self.assertEqual((found["finish"], found["missing"], found["problems"]), ("Spring 2030", [], []))
        self.assertLessEqual(set(rows), set(found["removed"]))
        new = {c: t for t, codes in found["route"]["quarters"].items() for c in codes}
        self.assertEqual(set(new), set(mine) - set(found["removed"]) | set(found["added"]))
        for code in ("MAT 108", "STA 131A", "ASA 115"):  # Useful classes keep their quarter.
            self.assertEqual(new[code], mine[code])

    def test_locked_classes_stay_with_what_they_need(self):
        def script():
            import streamlit as st

            from planner_app import engine, state

            state.init()
            state.load_sample()
            st.session_state.was = state.planned_term("ECS 117")
            st.session_state.found = engine.switch_plan(state.plan(), state.profile(), "statistics-ab", locks=["ECS 117"])

        result = run(script)
        found = result.found
        self.assertIn("ECS 117", found["route"]["quarters"][result.was])
        self.assertEqual((found["missing"], found["problems"]), ([], []))
        self.assertEqual([r["course"] for r in found["unneeded"] if r["locked"]], ["ECS 117"])

    def test_majors_without_full_rules(self):
        def script():
            import streamlit as st

            from planner_app import engine, state

            state.init()
            state.load_sample()
            other = dict(state.profile(), major="economics-ab", tracks={})
            st.session_state.unknown_now = engine.switch_plan(state.plan(), other, "statistics-bs")
            st.session_state.unknown_new = engine.switch_plan(state.plan(), state.profile(), "economics-ab")

        result = run(script)
        self.assertFalse(result.unknown_now["known"])
        codes = [r["course"] for r in result.unknown_now["unneeded"]]
        self.assertIn("STS 101", codes)
        self.assertNotIn("UWP 007", codes)  # Entry-level writing is everyone's rule.
        self.assertIsNone(result.unknown_new)


class UndoTest(unittest.TestCase):
    def test_switch_undo_and_saving(self):
        def script():
            import copy
            import json

            import streamlit as st

            from planner_app import engine, state

            ss = st.session_state
            state.init()
            state.load_sample()
            state.move_class("HIS 017A", "Spring 2028")
            state.set_lock("UWP 101", True)

            def now():
                return copy.deepcopy([state.profile(), state.plan(), ss.kept, state.locks(), ss.meta])

            ss.old = now()
            found = engine.switch_plan(state.plan(), state.profile(), "statistics-bs", "applied", state.locks())
            ss.errors = [state.switch_major("statistics-bs", "applied", found["route"], found["start"])]
            ss.switched = now()
            text = state.export_text()
            ss.errors.append(state.undo_switch())
            ss.undone = now()
            ss.again = state.undo_switch()

            ss.errors.append(state.import_text(text))  # The browser remembers the switch after a reload.
            ss.errors += [state.add_history("MAT 021B", "Winter 2027", "A"), state.undo_switch()]
            ss.later = now()

            damaged = json.loads(text)
            damaged["before"]["quarters"] = {"Winter 1999": ["MAT 021B"]}
            ss.errors.append(state.import_text(json.dumps(damaged)))
            ss.damaged = ss.before
            del damaged["before"]
            ss.errors.append(state.import_text(json.dumps(damaged)))
            ss.missing = ss.before

        ss = run(script)
        self.assertEqual(ss.errors, [None] * 7)
        self.assertEqual(ss.switched[0]["major"], "statistics-bs")
        self.assertIn("UWP 101", ss.switched[3])
        self.assertNotEqual(ss.switched[1]["quarters"], ss.old[1]["quarters"])
        self.assertEqual(ss.switched[4]["questions"], ss.old[4]["questions"])
        self.assertEqual(json.dumps(ss.undone, sort_keys=True), json.dumps(ss.old, sort_keys=True))
        self.assertIn("nothing to undo", ss.again)
        profile, plan = ss.later[:2]
        self.assertEqual(profile["major"], "data-science-bs")
        self.assertIn(("MAT 021B", "A"), [(h["course"], h["grade"]) for h in plan["history"]])
        self.assertNotIn("MAT 021B", [c for codes in plan["quarters"].values() for c in codes])
        self.assertIn("STA 131A", [c for codes in plan["quarters"].values() for c in codes])
        self.assertIsNone(ss.damaged)
        self.assertIsNone(ss.missing)


class PageTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def open(self, major):
        at = AppTest.from_file(APP, default_timeout=120).run()
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.switch_page("app_pages/switch.py").run()
        at.selectbox(key="w_switch_target").select(major).run()
        self.assertFalse(at.exception)
        return at

    def press(self, at, label):
        next(b for b in at.button if b.label == label).click().run()
        self.assertFalse(at.exception)

    def test_list_preview_switch_and_undo(self):
        at = self.open("computer-science-bs")
        self.assertIn("You won't need these if you switch", [h.value for h in at.subheader])
        text = "\n".join(m.value for m in at.markdown)
        self.assertIn("**14 planned classes** (56 units) were for Data Science B.S., and Computer Science B.S. doesn't ask for them.", text)
        self.assertIn("If you skip it, the F stays in your GPA.", "\n".join(c.value for c in at.caption))
        self.press(at, "Skip all 13")
        self.press(at, "Switch my plan to this major")
        self.assertEqual(at.session_state.profile["major"], "data-science-bs")  # A preview changes nothing.
        preview = "\n".join(m.value for m in at.markdown)
        for words in ("**Graduation:** **Spring 2030**, on time", "**Taken out** (22 · ", "**Added** (21 · "):
            self.assertIn(words, preview)
        self.assertTrue(any("is a retake" in w.value for w in at.warning))
        self.press(at, "Switch my plan")
        self.assertEqual(at.session_state.profile["major"], "computer-science-bs")
        self.assertIn("ECS 154A", [c for q in at.session_state.plan["quarters"].values() for c in q])
        at.switch_page("app_pages/plan.py").run()
        self.press(at, "Undo the switch")
        self.assertEqual(at.session_state.profile["major"], "data-science-bs")
        self.assertNotIn("Undo the switch", [b.label for b in at.button])

    def test_major_with_only_prep_classes(self):
        at = self.open("economics-ab")
        self.assertNotIn("You won't need these if you switch", [h.value for h in at.subheader])
        self.assertTrue(any("we can't tell which planned classes" in c.value for c in at.caption))
        before = json.dumps(at.session_state.plan["quarters"])
        self.press(at, "Plan as if I switched")
        self.press(at, "Only change my major")
        self.assertEqual(at.session_state.profile["major"], "economics-ab")
        self.assertEqual(json.dumps(at.session_state.plan["quarters"]), before)


if __name__ == "__main__":
    unittest.main()
