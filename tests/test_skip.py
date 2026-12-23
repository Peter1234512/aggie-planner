"""Checkboxes on Switch major: skip the planned classes a new major doesn't need, and keep them out."""
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
CS, STA_AB, CE = "computer-science-bs", "statistics-ab", "computer-engineering-bs"
SERIES = ["STA 035A", "STA 035B", "STA 035C"]


def run(script):
    at = AppTest.from_function(script, default_timeout=120).run()
    assert not at.exception, at.exception
    return at.session_state


def codes(quarters):
    return {c for q in quarters.values() for c in q}


class ChoiceTest(unittest.TestCase):
    def test_which_classes_get_a_box(self):
        def script():
            import streamlit as st

            from planner_app import engine, state

            state.init()
            ss = st.session_state
            ss.rows = {}
            for minor in (None, "economics"):
                state.load_sample(minor=minor)
                for target in ("computer-science-bs", "statistics-ab", "computer-engineering-bs"):
                    found = engine.switch_plan(state.plan(), state.profile(), target)
                    ss.rows[target, minor] = {r["course"]: r for r in found["unneeded"] + found["only_ge"]}
            state.load_sample(minor=None)
            found = engine.switch_plan(state.plan(), state.profile(), "computer-science-bs", locks=["STA 108"])
            ss.locked = {r["course"]: r for r in found["unneeded"] + found["only_ge"]}

        ss = run(script)
        plain = ss.rows[CS, None]
        self.assertTrue(all(plain[c]["box"] for c in SERIES))
        self.assertEqual(plain["STA 035C"]["counts"], ["Scientific literacy"])  # Only a GE now, and the page says so.
        # Statistics needs the first two, and so does an Economics minor. Then there's no box.
        for key in ((STA_AB, None), (STA_AB, "economics"), (CS, "economics")):
            self.assertFalse({"STA 035A", "STA 035B"} & ss.rows[key].keys(), key)
        # These share credit with a class the new major requires, so there's nothing to choose.
        self.assertEqual((plain["ECS 117"]["box"], plain["ECS 117"]["repeats"]), (False, "ECS 122A"))
        self.assertEqual(ss.rows[CE, None]["ECS 032B"]["repeats"], "ECS 036B")
        # A locked class stays, and so does everything it needs first.
        self.assertEqual((ss.locked["STA 108"]["box"], ss.locked["STA 108"]["locked"]), (False, True))
        self.assertFalse({"STA 035A", "STA 035B"} & ss.locked.keys())

    def test_kept_and_skipped_classes(self):
        def script():
            import streamlit as st

            from planner_app import engine, state

            state.init()
            state.load_sample(minor=None)
            series = ["STA 035A", "STA 035B", "STA 035C"]
            st.session_state.found = {
                key: engine.switch_choice(state.plan(), state.profile(), "computer-science-bs", None, (), skip)
                for key, skip in (("none", []), ("series", series), ("only C", ["STA 035C"]), ("not a box", ["MAT 021B"]))}

        found = run(script).found
        for key, choice in found.items():
            new = codes(choice["route"]["quarters"])
            self.assertLessEqual(set(choice["kept"]), new, key)  # A class with an empty box stays.
            self.assertFalse(set(choice["skipped"]) & new, key)
            self.assertEqual((choice["missing"], choice["problems"]), ([], []), key)
        self.assertEqual(found["none"]["skipped"], [])
        self.assertEqual(found["not a box"]["skipped"], [])
        self.assertEqual(found["only C"]["skipped"], ["STA 035C"])
        # Skipping the series takes the classes that need it along, and says which one they need.
        also = found["series"]["also"]
        self.assertEqual((also["STA 108"], also["STA 141A"]), (["STA 035B"], ["STA 108"]))
        self.assertEqual(set(found["series"]["skipped"]), {*SERIES, *also})
        self.assertEqual(found["series"]["finish"], "Spring 2030")

    def test_a_skipped_class_stays_out(self):
        def script():
            import streamlit as st

            from planner_app import engine, planb, state

            state.init()
            ss = st.session_state
            state.load_sample(minor=None)
            found = engine.switch_choice(state.plan(), state.profile(), "computer-science-bs", None, state.locks(),
                                         ["STA 035A", "STA 035B", "STA 035C"])
            ss.error = state.switch_major("computer-science-bs", None, found["route"], found["start"], found["skipped"], found["kept"])
            ss.skipped, ss.want = state.profile()["skipped"], found["skipped"]
            ss.planned = {c for q in state.plan()["quarters"].values() for c in q}
            everything = list(ss.planned)
            ss.remade = [engine.make_routes(state.plan(), state.profile(), kept)["routes"]
                         for kept in (ss.kept + state.locks(), everything)]  # Remake my plan, Fill the gaps
            ss.kept_now = list(ss.kept)
            areas = ("SL", "VL", "QL", "SE", "SS")
            ss.offered = {o["course"] for a in areas for o in
                          engine.ge_options(state.plan(), state.profile(), a, "Winter 2027")["options"]}
            ss.searched = {o["course"] for o in
                           engine.ge_options(state.plan(), state.profile(), "SL", "Winter 2027", "STA 035C")["options"]}
            meta = dict(swaps={"AAS 010": ["STA 035C", "CHI 010"]})
            ss.stand_ins = planb.candidates(dict(history=[], quarters={}), state.profile(), meta, "AAS 010", "Winter 2027")

        ss = run(script)
        self.assertIsNone(ss.error)
        self.assertEqual(ss.skipped, ss.want)
        for routes in ss.remade:
            self.assertTrue(routes)
            for route in routes:
                self.assertFalse(set(ss.skipped) & codes(route["quarters"]))
                self.assertFalse(set(ss.skipped) & {c for q in route["swaps"].values() for c in q})
        for route in ss.remade[0]:  # A remade plan keeps the classes whose boxes were empty.
            self.assertLessEqual(set(ss.kept_now), codes(route["quarters"]))
        self.assertFalse(set(ss.skipped) & ss.offered)
        self.assertIn("STA 035C", ss.searched)  # Searching by name still finds it.
        self.assertEqual(ss.stand_ins, ["CHI 010"])


class SavedTest(unittest.TestCase):
    def test_comes_back_when_needed_and_undo(self):
        def script():
            import copy
            import json

            import streamlit as st

            from planner_app import engine, state

            state.init()
            ss = st.session_state
            state.load_sample(minor=None)
            ss.old = copy.deepcopy([state.profile(), state.plan(), ss.kept])
            found = engine.switch_choice(state.plan(), state.profile(), "computer-science-bs", None, (), ["STA 035A", "STA 035B", "STA 035C"])
            ss.errors = [state.switch_major("computer-science-bs", None, found["route"], found["start"], found["skipped"], found["kept"])]
            switched = state.export_text()

            # An Economics minor also takes STA 032, so the skipped series can stay out.
            fit = engine.minor_plan(state.plan(), state.profile(), "economics", ss.kept)
            ss.economics = [fit["missing"], fit["added"]]
            # A Statistics minor takes STA 032 too, but not without STA 104 and 108.
            fit = engine.minor_plan(state.plan(), state.profile(), "statistics", ss.kept)
            ss.errors.append(state.change_minor("statistics", fit["route"], fit["start"]))
            ss.minor = copy.deepcopy([state.profile()["skipped"], state.plan()["quarters"], ss.pop("flash_info", ""), fit["missing"]])
            ss.errors.append(state.undo_switch())

            # Going back to Data Science needs the whole series.
            data = engine.switch_choice(state.plan(), state.profile(), "data-science-bs", None, (), [])
            ss.errors.append(state.switch_major("data-science-bs", None, data["route"], data["start"], data["skipped"], data["kept"]))
            ss.major = copy.deepcopy([state.profile()["skipped"], state.plan()["quarters"], ss.pop("flash_info", ""), data["missing"]])
            ss.errors.append(state.undo_switch())
            ss.back_out = list(state.profile()["skipped"])

            ss.errors += [state.import_text(switched)]
            ss.opened = list(state.profile()["skipped"])
            ss.errors += [state.put_back("STA 035B")]
            ss.put = copy.deepcopy([state.profile()["skipped"], state.plan()["quarters"], ss.pop("flash_ok", ""), ss.kept])
            ss.errors += [state.undo_switch()]  # Still undoes the whole switch.
            ss.undone = copy.deepcopy([state.profile(), state.plan(), ss.kept])

            saved = json.loads(switched)
            ss.bad = []
            for wrong in ("STA 035A", ["NOPE 999"], [1]):
                saved["profile"]["skipped"] = wrong
                ss.bad.append(state.import_text(json.dumps(saved)))
            del saved["profile"]["skipped"], saved["before"]["skipped"]
            ss.errors.append(state.import_text(json.dumps(saved)))  # A plan saved before this feature.
            ss.older = [state.profile()["skipped"], ss.before["skipped"]]

        ss = run(script)
        self.assertEqual(ss.errors, [None] * 9)
        missing, added = ss.economics
        self.assertEqual(missing, [])
        self.assertIn("STA 032", added)
        self.assertFalse(set(SERIES) & set(added))
        for (skipped, quarters, said, missing), back in ((ss.minor, ["STA 104", "STA 108"]), (ss.major, SERIES)):
            self.assertEqual(missing, [])
            self.assertLessEqual(set(back), codes(quarters))
            self.assertFalse(set(back) & set(skipped))
            self.assertIn("back in your plan. You skipped them before, but your major or minor needs them.", said)
            for code in back:
                self.assertIn(code, said)
        self.assertIn("STA 035A", ss.back_out)
        self.assertEqual(ss.opened, ss.back_out)
        # Put it back brings the class it needs first too, before it.
        skipped, quarters, said, kept = ss.put
        when = {c: list(quarters).index(t) for t, q in quarters.items() for c in q}
        self.assertLess(when["STA 035A"], when["STA 035B"])
        self.assertLessEqual({"STA 035A", "STA 035B"}, set(kept))
        self.assertNotIn("STA 108", when)
        self.assertIn("It needs STA 035A first", said)
        self.assertEqual(json.dumps(ss.undone, sort_keys=True), json.dumps(ss.old, sort_keys=True))
        self.assertTrue(all("skipped class" in message for message in ss.bad), ss.bad)
        self.assertEqual(ss.older, [[], []])


class PageTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def press(self, at, label):
        next(b for b in at.button if b.label == label).click().run()
        self.assertFalse(at.exception)

    def box(self, at, start):
        return next(c for c in at.checkbox if c.label.startswith(start))

    def text(self, at):
        return "\n".join(m.value for m in [*at.markdown, *at.caption])

    def test_one_box_skips_the_series(self):
        at = AppTest.from_file(APP, default_timeout=120).run()
        self.press(at, "Try a sample student")
        at.switch_page("app_pages/switch.py").run()
        at.selectbox(key="w_switch_target").select(CS).run()
        self.assertFalse([c.label for c in at.checkbox if c.value])  # Every box starts empty.
        self.assertIn("**Taken out:** nothing yet", self.text(at))
        self.assertIn("make your plan longer", self.text(at))

        self.box(at, "Skip the **STA 35 series**").check().run()
        self.assertFalse(at.exception)
        self.assertTrue(self.box(at, "Skip **STA 035B**").value)
        self.assertTrue(self.box(at, "Skip **STA 108**").disabled)  # It needs STA 035B, so it comes out too.
        text = self.text(at)
        self.assertIn("**Taken out:** 9 classes, 36 units", text)
        self.assertIn("**Still needed to reach 180:** 0 units", text)
        self.assertIn("**Graduation:** **Spring 2030**, on time", text)
        self.assertIn("the F stays in your GPA", text)
        self.assertEqual(at.session_state.profile["major"], "data-science-bs")  # Nothing is saved yet.

        self.press(at, "Switch my plan to this major")
        self.press(at, "Switch my plan")
        at.switch_page("app_pages/plan.py").run()
        self.assertIn("STA 035A", at.session_state.profile["skipped"])
        self.press(at, "Remake my plan")
        self.press(at, "Use this plan")
        self.assertFalse(set(SERIES) & codes(at.session_state.plan["quarters"]))
        self.assertTrue(any(e.label == "Classes you skipped (9)" for e in at.expander))
        at.button(key="put_back_STA 035A").click().run()
        self.assertFalse(at.exception)
        self.assertIn("STA 035A", codes(at.session_state.plan["quarters"]))
        self.assertTrue(any("STA 035A is back in" in s.value for s in at.success))


if __name__ == "__main__":
    unittest.main()
