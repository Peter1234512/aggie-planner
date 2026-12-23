"""Minors: the data, which classes count, the sharing limit, adding one to a plan, saving and the pages."""
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import minors, units
from planner_app import engine

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
CATALOG = engine.CATALOG
DS, STATS, CS = "data-science-bs", "statistics-ab", "computer-science-bs"
HISTORY = [dict(course=c, grade="B", term="Fall 2026", status="completed")
           for c in ("MAT 021A", "MAT 021B", "MAT 021C", "MAT 022A", "ECS 032A", "ECS 032B", "ECS 017", "STA 035A", "STA 035B",
                     "STA 035C")]


def profile(major=DS, minor="mathematics", **more):
    return {**dict(major=major, minor=minor, tracks={}, graduation="Spring 2030", load=16, summers=False, ready=True), **more}


def plan(*planned, history=HISTORY):
    """One class a quarter from Fall 2027, so each can need the one before."""
    quarters = {t: [] for t in engine.TERMS}
    later = [t for t in engine.TERMS[engine.TERMS.index("Fall 2027"):] if not t.startswith("Summer")]
    for n, code in enumerate(planned):
        quarters[later[n]].append(code)
    return dict(history=[dict(h) for h in history], quarters=quarters)


def look(planned, major=DS, minor="mathematics", history=HISTORY):
    evaluation = engine.evaluate(plan(*planned, history=history), profile(major, minor))
    return evaluation["minor"], {r["id"]: r for r in evaluation["requirements"] if r["area"] == "minor"}


class DataTest(unittest.TestCase):
    def test_every_rule_has_a_source_and_a_status(self):
        self.assertEqual(minors.ids(), ["computer-science", "economics", "mathematics", "statistics"])
        for minor, entry in minors.MINORS.items():
            self.assertTrue(entry["source"].startswith("https://catalog.ucdavis.edu/departments-programs-degrees/"), minor)
            for major in CATALOG["majors"]:
                for key in ("share", "department", "gpa"):
                    rule = minors._rule(CATALOG, minor, major, key)
                    self.assertIn(rule["status"], ("verified", minors.REVIEW))
                    self.assertRegex(rule["source"], r"^https://[a-z.]+\.ucdavis\.edu/")
                    # Only what the Math department's own page says counts as checked.
                    self.assertEqual(rule["status"] == "verified", minor == "mathematics", (minor, key))

    def test_every_listed_class_is_in_the_catalog(self):
        for minor, entry in minors.MINORS.items():
            listed = [c for slot in entry["slots"] for c in slot.get("classes", [])]
            listed += [c for slot in entry["slots"] for series in slot.get("series", []) for c in series]
            listed += [c for prep in entry["prep"] for option in prep["any"] for c in option]
            self.assertEqual([c for c in listed if c not in CATALOG["courses"]], [], minor)

    def test_same_department_majors_are_blocked(self):
        def allowed(major):
            return engine.minor_ids(major)

        self.assertEqual(allowed(DS), ["computer-science", "economics", "mathematics"])
        self.assertEqual(allowed(STATS), ["computer-science", "economics", "mathematics"])
        self.assertEqual(allowed(CS), ["economics", "mathematics", "statistics"])
        self.assertEqual(allowed("economics-ab"), ["computer-science", "mathematics", "statistics"])
        self.assertEqual(minors.blocked(CATALOG, "statistics", DS)["status"], minors.REVIEW)
        self.assertEqual(minors.blocked(CATALOG, "mathematics", "applied-mathematics-bs")["status"], "verified")


class CountingTest(unittest.TestCase):
    def test_classes_fill_the_minor(self):
        info, rows = look(["MAT 108", "MAT 115A", "MAT 115B"])
        self.assertEqual((info["slots"], info["done"], info["planned"]), (5, 0, 3))
        self.assertEqual(rows["minor-0"]["status"], "remaining")
        self.assertNotIn("MAT 108V", rows["minor-0"]["remaining"])  # The online version of a class you have.
        self.assertEqual(rows["minor-units"]["planned"], 12)
        done = [dict(course=c, grade="B", term="Fall 2026", status="completed") for c in ("MAT 108", "MAT 115A")]
        info, rows = look(["MAT 115B"], history=HISTORY + done)
        self.assertEqual((info["done"], info["planned"]), (2, 1))
        self.assertEqual(rows["gpa-minor"]["completed"], 3)

    def test_low_minor_gpa_is_still_open(self):
        done = [dict(course="MAT 108", grade="C-", term="Fall 2026", status="completed")]
        self.assertEqual(look([], history=HISTORY + done)[1]["gpa-minor"]["status"], "remaining")
        self.assertEqual(look([])[1]["gpa-minor"]["status"], "review")

    def test_only_one_class_counts_twice(self):
        # Data Science takes MAT 167 and 168, so the Math minor gets only one of them. MAT 108 is free.
        info, _ = look(["MAT 108", "MAT 167", "MAT 168"])
        self.assertEqual((info["shared"], info["over"], set(info["counted"])), (["MAT 167"], ["MAT 168"], {"MAT 108", "MAT 167"}))
        # The CS minor could use ECS 111, 116, 117 and 119, but the major takes all four.
        info, _ = look(["STA 108", "ECS 111", "ECS 116", "ECS 117", "ECS 119"], minor="computer-science")
        self.assertEqual((len(info["shared"]), info["done"] + info["planned"]), (1, 1))
        self.assertEqual(len(info["over"]), 3)
        self.assertEqual(set(info["shared"] + info["over"]), {"ECS 111", "ECS 116", "ECS 117", "ECS 119"})

    def test_a_series_needs_both_halves(self):
        self.assertEqual(look(["STA 130A"], CS, "statistics")[1]["minor-2"]["status"], "remaining")
        self.assertEqual(look(["STA 130A", "STA 130B"], CS, "statistics")[1]["minor-2"]["status"], "planned")

    def test_a_stand_in_prep_class_needs_the_department(self):
        rows = look([], minor="economics")[1]
        self.assertEqual(rows["minor-prep-2"]["status"], "review")
        self.assertIn("Ask the department", rows["minor-prep-2"]["detail"])
        without = [h for h in HISTORY if not h["course"].startswith("STA")]
        self.assertEqual(look([], minor="economics", history=without)[1]["minor-prep-2"]["status"], "remaining")
        self.assertEqual(look(["STA 013"], minor="economics", history=without)[1]["minor-prep-2"]["status"], "planned")

    def test_unchecked_sharing_rule_is_labeled(self):
        self.assertNotIn("minor-share", look(["MAT 108"])[1])
        row = look(["ECS 120"], minor="computer-science")[1]["minor-share"]
        self.assertEqual(row["status"], "review")
        self.assertTrue(row["source"].startswith("https://lettersandscience.ucdavis.edu/"))
        # A major this app doesn't have every rule for: it can't tell what's shared.
        self.assertIn("can't tell", look(["MAT 108"], "economics-ab")[1]["minor-share"]["detail"])

    def test_no_minor_changes_nothing(self):
        evaluation = engine.evaluate(plan("MAT 108"), profile(minor=None))
        self.assertIsNone(evaluation.get("minor"))
        self.assertFalse([r for r in evaluation["requirements"] if r["area"] == "minor"])
        self.assertEqual([c["id"] for c in units.counters(evaluation)], ["major", "ge", "all"])
        with_one = engine.evaluate(plan("MAT 108"), profile())
        self.assertEqual([c["id"] for c in units.counters(with_one)], ["major", "minor", "ge", "all"])


class PlanningTest(unittest.TestCase):
    def test_every_allowed_minor_fits_a_data_science_plan(self):
        for minor in engine.minor_ids(DS):
            with self.subTest(minor=minor):
                found = engine.make_routes(plan(), profile(minor=minor))
                route = found["routes"][0]
                done = engine.evaluate(dict(plan(), quarters=route["quarters"]), profile(minor=minor))
                rows = [r for r in done["requirements"] if r["area"] == "minor"]
                self.assertEqual([r["label"] for r in rows if r["status"] == "remaining"], [])
                self.assertEqual(done["minor"]["planned"], 5)
                self.assertLessEqual(len(done["minor"]["shared"]), 1)
                self.assertEqual([c for c in done["checks"] if c["status"] == "missing"], [])
                self.assertIn(f"{minors.name(minor)}: ", " ".join(route["reasons"].values()))

    def test_adding_a_minor_keeps_what_you_picked(self):
        def script():
            import streamlit as st

            from planner_app import engine, state

            state.init()
            state.load_sample(minor=None)
            st.session_state.was = state.planned_term("EDU 185")
            st.session_state.found = engine.minor_plan(state.plan(), state.profile(), "computer-science", ["EDU 185"])

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        found = at.session_state.found
        self.assertIn("EDU 185", found["route"]["quarters"][at.session_state.was])
        self.assertEqual((found["finish"], found["missing"], found["problems"]), ("Spring 2030", [], []))
        self.assertTrue(any(c.startswith("ECS 1") for c in found["added"]))

    def test_switching_majors_keeps_minor_classes(self):
        def script():
            import streamlit as st

            from planner_app import engine, state

            state.init()
            state.load_sample()
            st.session_state.found = engine.switch_plan(state.plan(), state.profile(), "computer-science-bs")

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        found = at.session_state.found
        self.assertEqual((found["finish"], found["missing"]), ("Spring 2030", []))
        listed = {r["course"] for r in found["unneeded"] + found["only_ge"]}
        for code in ("MAT 108", "MAT 115A", "MAT 115B", "MAT 128A", "MAT 167"):
            self.assertNotIn(code, listed | set(found["removed"]))


class SavingTest(unittest.TestCase):
    def script(self):
        def script():
            import json

            import streamlit as st

            from planner_app import state

            out = {}
            state.init()
            state.load_sample()
            saved = json.loads(state.export_text())
            out["saved"] = saved["profile"]["minor"]
            out["again"] = state.import_text(json.dumps(saved)), state.profile()["minor"]
            for name, value in (("unknown", "basket-weaving"), ("list", ["mathematics"]), ("blocked", "statistics")):
                bad = json.loads(json.dumps(saved))
                bad["profile"]["minor"] = value
                out[name] = state.import_text(json.dumps(bad)), state.profile()["minor"]
            old = json.loads(json.dumps(saved))
            del old["profile"]["minor"]
            out["old"] = state.import_text(json.dumps(old)), state.profile()["minor"]

            state.load_sample()
            before = json.dumps(state.plan()["quarters"])
            out["drop"] = state.change_minor(None), state.profile()["minor"], json.dumps(state.plan()["quarters"]) == before
            text = state.export_text()
            out["undo"] = state.undo_switch(), state.profile()["minor"]
            state.import_text(text)
            out["undo saved"] = state.profile()["minor"], state.undo_switch(), state.profile()["minor"]
            out["no"] = state.change_minor("statistics"), state.profile()["minor"]
            out["major"] = state.switch_major("applied-mathematics-bs"), state.profile()["minor"], st.session_state.flash_info
            out["back"] = state.undo_switch(), state.profile()["minor"]
            st.session_state.out = out

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        return at.session_state.out

    def test_saving_import_undo_and_lost_minors(self):
        out = self.script()
        self.assertEqual(out["saved"], "mathematics")
        self.assertEqual(out["again"], (None, "mathematics"))
        for name in ("unknown", "list", "blocked"):
            self.assertTrue(out[name][0], name)
            self.assertEqual(out[name][1], "mathematics", name)
        self.assertEqual(out["old"], (None, None))
        self.assertEqual(out["drop"], (None, None, True))
        self.assertEqual(out["undo"], (None, "mathematics"))
        self.assertEqual(out["undo saved"], (None, None, "mathematics"))
        self.assertIn("run by your major's department", out["no"][0])
        self.assertEqual(out["major"][:2], (None, None))
        self.assertIn("We took the Mathematics minor off your plan", out["major"][2])
        self.assertEqual(out["back"], (None, "mathematics"))


class PageTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def open(self, page):
        at = AppTest.from_file(APP, default_timeout=120).run()
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.switch_page(f"app_pages/{page}.py").run()
        self.assertFalse(at.exception)
        return at

    def press(self, at, label):
        next(b for b in at.button if b.label == label).click().run()
        self.assertFalse(at.exception)

    def test_look_preview_add_and_undo(self):
        at = self.open("switch")
        at.segmented_control(key="w_switch_topic").set_value("A minor").run()
        self.assertIn("Mathematics minor", [h.value for h in at.subheader])
        self.assertTrue(any("This minor is in your plan" in m.value for m in at.markdown))
        at.selectbox(key="w_minor_pick").set_value("computer-science").run()
        self.assertFalse(at.exception)
        text = "\n".join(m.value for m in at.markdown)
        self.assertIn("**Graduation with this minor:** **Spring 2030**, on time", text)
        self.assertIn(":orange-badge[needs review]", text)
        self.press(at, "Add this minor to my plan")
        self.assertEqual(at.session_state.profile["minor"], "mathematics")  # A preview changes nothing.
        self.press(at, "Add it to my plan")
        self.assertEqual(at.session_state.profile["minor"], "computer-science")
        at.switch_page("app_pages/plan.py").run()
        self.assertTrue(any("You added a minor to this plan" in m.value for m in at.markdown))
        self.press(at, "Undo the minor")
        self.assertEqual(at.session_state.profile["minor"], "mathematics")

    def test_goals_offer_only_allowed_minors(self):
        at = self.open("plan")
        box = at.selectbox(key="w_goal_minor_popover")
        self.assertEqual(box.options, ["No minor", "Computer Science minor", "Economics minor", "Mathematics minor"])
        self.assertTrue(any("Not listed: the Statistics minor" in c.value for c in at.caption))
        box.set_value(None).run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state.profile["minor"])

    def test_fill_the_gaps_makes_room_for_the_minor(self):
        at = self.open("plan")
        at.selectbox(key="w_goal_minor_popover").set_value("economics").run()
        self.press(at, "Fill the gaps for me")
        self.assertTrue(any("make room for your minor" in c.value for c in at.caption))
        self.press(at, "Use this plan")
        planned = {c for q in at.session_state.plan["quarters"].values() for c in q}
        self.assertLessEqual({"ECN 100A", "ECN 101"}, planned)
        self.assertTrue(any(s.value.startswith("On track: you finish in Spring 2030") for s in at.success))

    def test_comparing_majors_covers_the_minor(self):
        at = self.open("switch")
        at.selectbox(key="w_switch_target").select(CS).run()
        self.assertFalse(at.exception)
        text = "\n".join(m.value for m in at.markdown)
        self.assertIn("5 of 5** classes covered", text)
        self.assertIn("The sharing rule stays the same", text)
        at.selectbox(key="w_switch_target").select("applied-mathematics-bs").run()
        self.assertIn("You couldn't keep it", "\n".join(m.value for m in at.markdown))

    def test_advisor_sheet_has_the_minor(self):
        at = self.open("advisor")
        self.assertIn("Mathematics minor", at.code[0].value)


if __name__ == "__main__":
    unittest.main()
