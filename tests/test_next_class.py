"""The next class follows what you've taken: finished classes count, then a started series goes on, then new classes."""
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import choices, majors, routes
from backend.routes import CE, CS, CSE, DS, EE, STA_AB, STA_BS, covered
from backend.seed import CATALOG, empty_draft

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
SCIENCE = ("CHE", "PHY", "BIS", "BIO")
CHOICES = {major: {c[0]: c for c in routes.PROGRAMS[major]["choices"]} for major in covered()}


def done(*codes):
    return [dict(course=c, status="completed", grade="A", term="Fall 2026") for c in codes]


def route(major, finished, current=None, quarters=None, **changes):
    plan = empty_draft()["plan"]
    plan["history"] = done(*finished)
    plan["quarters"].update(quarters or {})
    goals = dict(year=CATALOG["year"], start="Winter 2027", graduation="Spring 2030", load=16, summers=False, breaks=[],
                 current=current or major, targets=[major], only=[major], tracks={}, lockedTerms=[], lockedCourses=[])
    found = routes.generate(CATALOG, plan, {**goals, **changes})
    assert found["routes"], found["messages"]
    return found["routes"][0]


def planned(found):
    return [c for codes in found["quarters"].values() for c in codes]


def science(found):
    """New science classes, leaving out ones that are there for a GE."""
    return sorted(c for c in planned(found) if c.startswith(SCIENCE) and "Laboratory" in found["reasons"][c])


class SeriesTest(unittest.TestCase):
    def test_programming(self):
        found = route(DS, ["ECS 032A"])
        self.assertIn("ECS 032B", planned(found))
        self.assertEqual(found["reasons"]["ECS 032B"], "Data structures · Next after ECS 032A")
        found = route(CS, ["ECS 032A"], current=DS)
        self.assertIn("ECS 032B", planned(found))
        self.assertFalse({"ECS 036A", "ECS 036B"} & set(planned(found)))
        self.assertIn("Next after ECS 032A", found["reasons"]["ECS 032B"])

    def test_computer_science_lab_classes(self):
        for finished, expected in [
            (["CHE 002A", "CHE 002B"], ["CHE 002C"]), (["CHE 002A", "CHE 002B", "CHE 002C"], []),
            (["BIS 002A", "BIS 002B", "BIS 002C"], []), (["CHE 002A"], ["CHE 002B", "CHE 002C"]),
            (["BIO 001", "BIO 001L", "BIO 003", "PHY 009A"], []), ([], ["CHE 002A", "PHY 009A", "PHY 009B"]),
        ]:
            with self.subTest(finished=finished):
                self.assertEqual(science(route(CS, finished, current=DS)), expected)

    def test_a_lecture_without_its_lab_doesnt_count(self):
        self.assertEqual(len(science(route(CS, ["BIO 001"], current=DS))), 3)

    def test_the_other_majors(self):
        """In every major: a finished class from the catalog's list means one fewer to take from that list."""
        for major, label, finished in [
            (CSE, "Engineering electives · 15 units minimum", ["ECS 163", "ECN 122"]),
            (CE, "Technical electives · 8 units", ["CHE 002A", "CHE 002B"]),
            (CE, "Upper-division EEC or ECS electives", ["ECS 163", "EEC 118"]),
            (EE, "Technical elective · 5 units", ["CHE 002B"]), (EE, "Design laboratory electives", ["EEC 118", "EEC 133"]),
            (EE, "Core electives", ["EEC 140B", "EEC 160"]), (STA_AB, "Advanced statistics electives", ["STA 141C", "MAT 168"]),
            (STA_BS, "Advanced statistics electives", ["STA 137", "MAT 168"]), (DS, "Machine learning", ["STA 142B"]),
            (CS, "Computer science electives", ["ECS 163", "ECS 178"]), (CS, "Mathematics elective", ["STA 131B"]),
        ]:
            with self.subTest(major=major, label=label):
                target = CHOICES[major][label][1]
                found = route(major, finished)
                new = [c for c, why in found["reasons"].items() if why.split(" · Next")[0].startswith(label)]
                self.assertEqual(len(new), target - len(finished))

    def test_series_in_the_other_majors(self):
        for major, finished, expected in [(STA_AB, "MAT 017A", "MAT 017B"), (STA_BS, "MAT 019A", "MAT 019B"),
                                          (CS, "STA 141B", "STA 141C"), (EE, "PHY 009A", "PHY 009B"), (CSE, "MAT 021A", "MAT 021B"),
                                          (CE, "ECS 036A", "ECS 036B"), (DS, "STA 035A", "STA 035B")]:
            with self.subTest(major=major):
                found = route(major, [finished])
                self.assertIn(f"Next after {finished}", found["reasons"][expected])

    def test_language_series(self):
        found = route(STA_AB, ["FRE 001"])
        self.assertLessEqual({"FRE 002", "FRE 003"}, set(planned(found)))
        self.assertFalse([c for c in planned(found) if c.startswith("SPA")])

    def test_never_later_than_without_the_series(self):
        for finished in (["CHE 002A"], ["BIS 002A"], ["PHY 009A"], ["MAT 022A", "ECS 122A"]):
            for major in majors.REVIEWED:
                plan = empty_draft()["plan"]
                plan["history"] = done(*finished)
                normalized, _ = routes._normalized(CATALOG, plan, major)
                goals = dict(year=CATALOG["year"], start="Winter 2027", graduation="Spring 2030", load=16, summers=False, breaks=[],
                             current=DS, targets=[major], tracks={})
                plain, _ = routes._suggest(CATALOG, normalized, {**plan, "currentMajor": DS}, goals, major, routes._series(normalized, DS),
                                           "early", {c: 1 for c in CATALOG["courses"]}, {}, None, False)
                with self.subTest(major=major, finished=finished):
                    self.assertLessEqual(routes.speed(route(major, finished, current=DS))[:2], routes.speed(plain)[:2])


class CountingTest(unittest.TestCase):
    def rows(self, major, finished):
        plan = {**empty_draft()["plan"], "history": done(*finished)}
        return {r["label"]: r for r in routes.evaluate_selected(CATALOG, plan, major)["requirements"]}

    def test_a_class_fills_one_list(self):
        rows = self.rows(CS, ["ECS 120", "ECS 122B", "ECS 132", "MAT 135A"])
        self.assertEqual(sum(rows[k]["completed"] for k in ("Theory or algorithms", "Probability", "Computer science electives",
                                                                "Mathematics elective", "More computer science electives")), 4)
        self.assertEqual(rows["Computer science electives"]["completed"], 2)  # ECS 132, and 120 or 122B.
        rows = self.rows(CS, ["ECS 122A", "ECS 150"])  # Required, so never an elective too.
        self.assertEqual(rows["Computer science electives"]["completed"], 0)

    def test_only_one_of(self):
        rows = self.rows(STA_AB, ["STA 141B", "STA 141C"])
        self.assertEqual(rows["Advanced statistics electives"]["completed"], 1)
        rows = self.rows(CSE, ["ECN 122", "LIN 127", "PSC 120"])
        self.assertEqual(rows["Engineering electives · 15 units minimum"]["completed"], 1)

    def test_another_senior_design_project(self):
        rows = self.rows(CE, ["EEC 136A"])
        self.assertEqual(rows["Internet of Things senior design sequence"]["remaining"], ["EEC 136B"])

    def test_no_credit_classes_are_never_planned(self):
        for finished in (["ECS 032B"], ["ECS 036B"], ["MAT 021B"], ["CHE 002B"], ["ECS 122A"], ["ECS 165A"], ["MAT 067"],
                         ["MAT 017A", "MAT 017B"]):
            for major in majors.REVIEWED:
                with self.subTest(major=major, finished=finished):
                    if major in (CE, EE) and finished in (["ECS 032B"], ["MAT 067"]):
                        continue  # These majors require the exact class the student can't get credit for. The app says to ask.
                    for c in planned(route(major, finished)):
                        self.assertIsNone(choices.worthless(c, finished), c)

    def test_every_listed_class_is_real(self):
        for major in covered():
            for track in routes.tracks().get(major, {None: None}):
                program = routes._program(major, {"tracks": {major: track}} if track else {})
                labels = {c[0] for c in program["choices"]}
                for label, spec in program.get("accept", {}).items():
                    self.assertIn(label, labels, major)
                    self.assertLessEqual(set(spec["classes"] if "classes" in spec else ()), CATALOG["courses"].keys(), (major, label))


class PageTest(unittest.TestCase):
    def test_ecs_36_is_a_question_not_the_plan(self):
        def script():
            import streamlit as st

            from planner_app import engine, state

            state.init()
            st.session_state.plan = dict(st.session_state.plan, history=[
                dict(course=c, status="completed", grade="A", term="Fall 2026") for c in ("MAT 021A", "ECS 036A")])
            state.set_profile(ready=True)
            for major in ("computer-science-bs", "statistics-bs"):
                info = engine.switch_summary(state.plan(), state.profile(), major, None)
                st.write(engine.ask_36(state.plan(), state.profile(), major, None, info["milestones"]["apply"]["term"]))
                st.write(info["milestones"]["apply"]["term"])

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception, at.exception)
        soon, plan, none, _ = [m.value for m in at.markdown] if len(at.markdown) == 4 else [None] * 4
        self.assertEqual((soon, plan), ("Fall 2027", "Spring 2028"))
        self.assertNotIn("20", str(none))

    def test_both_pages(self):
        """Finished ECS 36A, CHE 2A and 2B in Data Science: a question on Switch major, and CHE 2C on Graduation plan."""
        with mock.patch.dict(os.environ, {"APP_PASSWORD": ""}):
            at = AppTest.from_file(APP, default_timeout=120).run()

            def press(label):
                next(b for b in at.button if b.label == label).click().run()
                self.assertFalse(at.exception)

            press("Try a sample student")
            at.session_state.plan = {**at.session_state.plan, "history": done("MAT 021A", "ECS 036A", "CHE 002A", "CHE 002B")}
            at.session_state.profile = {**at.session_state.profile, "minor": None}
            at.switch_page("app_pages/switch.py").run()
            at.selectbox(key="w_switch_target").select(CS).run()
            self.assertFalse(at.exception)
            text = "\n".join(m.value for m in at.markdown)
            self.assertIn("**Worth asking:** you've finished ECS 36A.", text)
            self.assertIn("**Fall 2027**, 2 quarters sooner", text)
            self.assertIn("so your plan uses ECS 32B, 32C and 34", text)

            press("Switch my plan to this major")
            press("Switch my plan")
            at.switch_page("app_pages/plan.py").run()
            self.assertFalse(at.exception)
            codes = {c for q in at.session_state.plan["quarters"].values() for c in q}
            self.assertIn("CHE 002C", codes)
            self.assertFalse({"PHY 009A", "PHY 009B"} & codes)
            self.assertIn("Next after CHE 002B", at.session_state.meta["reasons"]["CHE 002C"])


if __name__ == "__main__":
    unittest.main()
