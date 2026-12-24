"""The Streamlit front end, run headless with Streamlit's own test runner."""
import datetime as dt
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import ics

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
PAGES = ["home", "grades", "plan", "ge", "schedule", "switch", "advisor", "lookup"]


def start():
    return AppTest.from_file(APP, default_timeout=120).run()


def button(at, label):
    return next(b for b in at.button if b.label == label)


def finish_setup(at):
    """A Data Science student who isn't thinking of switching."""
    at.selectbox(key="w_goal_major_start").select("data-science-bs").run()
    at.segmented_control(key="w_goal_decided_start").set_value(True).run()
    return button(at, "Let's go").click().run()


class StreamlitAppTest(unittest.TestCase):
    def setUp(self):
        # Never reach the network in tests, and keep the password gate off unless a test sets it.
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def test_every_page_runs_before_setup(self):
        at = start()
        self.assertFalse(at.exception)
        for page in PAGES:
            at.switch_page(f"app_pages/{page}.py").run()
            self.assertFalse(at.exception, page)

    def test_password_gate_when_one_is_set(self):
        with mock.patch.dict(os.environ, {"APP_PASSWORD": "aggies-2030"}), \
                mock.patch("planner_app.gate.WAIT_AFTER_WRONG", 0):
            at = start()
            self.assertFalse(at.exception)
            self.assertEqual([t.value for t in at.text_input], [""])
            self.assertNotIn("profile", at.session_state)
            at.text_input[0].input("go-ags")
            button(at, "Open").click().run()
            self.assertIn("That's not the password. Try again.", [e.value for e in at.error])
            self.assertNotIn("profile", at.session_state)
            at.text_input[0].input("aggies-2030")
            button(at, "Open").click().run()
            self.assertFalse(at.exception)
            self.assertTrue(at.session_state.unlocked)
            self.assertIsNone(at.selectbox(key="w_goal_major_start").value)

    def test_setup_starts_with_no_major_and_finishes(self):
        at = start()
        self.assertIsNone(at.selectbox(key="w_goal_major_start").value)
        finish_setup(at)
        self.assertTrue(at.session_state.profile["ready"])
        # Home leads with the answer: when the student finishes.
        self.assertIn("Let's make your graduation plan", [t.value for t in at.title])

    def test_sample_student_fills_every_page(self):
        at = start()
        button(at, "Try a sample student").click().run()
        self.assertFalse(at.exception)
        plan = at.session_state.plan
        self.assertIn("STA 035A", plan["quarters"]["Winter 2027"])  # The failed class is retaken.
        for page in PAGES:
            at.switch_page(f"app_pages/{page}.py").run()
            self.assertFalse(at.exception, page)
            self.assertFalse(at.error, page)

    def test_adding_a_failed_class_offers_a_retake(self):
        at = finish_setup(start())
        at.switch_page("app_pages/grades.py").run()
        at.text_input(key="w_add_history_query").input("sta 35a").run()
        picker = next(s for s in at.selectbox if s.key and s.key.startswith("w_add_history_pick"))
        self.assertEqual(picker.value, "STA 035A")
        at.selectbox(key="w_add_grade").select("F").run()
        button(at, "Add class").click().run()
        self.assertEqual(at.session_state.plan["history"][0]["grade"], "F")
        retake = next(b for b in at.button if b.label.startswith("Retake it in"))
        retake.click().run()
        planned = [c for codes in at.session_state.plan["quarters"].values() for c in codes]
        self.assertIn("STA 035A", planned)

    def test_saved_plan_round_trips(self):
        def script():
            import streamlit as st

            from planner_app import state

            state.init()
            state.load_sample()
            text = state.export_text()
            state.reset()
            st.session_state.cleared = state.has_data()
            st.session_state.error = state.import_text(text)
            st.session_state.same = state.export_text() == text
            st.session_state.bad = state.import_text('{"app": "something-else"}')
            st.session_state.broken = state.import_text(text.replace('"STA 035A"', '"NOPE 999"'))

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        self.assertFalse(at.session_state.cleared)
        self.assertIsNone(at.session_state.error)
        self.assertTrue(at.session_state.same)
        self.assertIn("isn't a saved plan", at.session_state.bad)
        self.assertTrue(at.session_state.broken)

    def test_saved_plan_keeps_ap_exams(self):
        # Browser memory and the Save my plan file both use export_text, so AP
        # credit entered on the first screen must come back after a reload.
        def script():
            import streamlit as st

            from planner_app import ap, state

            state.init()
            st.session_state.error, st.session_state.removed = ap.save(
                [{"name": "Calculus AB", "score": 4, "year": 2026, "posted": False}])
            st.session_state.counts = state.has_data()
            text = state.export_text()
            state.reset()
            st.session_state.import_error = state.import_text(text)
            st.session_state.exams = state.plan().get("exams")

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state.error)
        self.assertTrue(at.session_state.counts)
        self.assertIsNone(at.session_state.import_error)
        self.assertEqual(at.session_state.exams[0]["name"], "Calculus AB")
        self.assertEqual(at.session_state.exams[0]["score"], 4)

    def test_ap_button_on_first_screen(self):
        at = start()
        self.assertFalse(at.exception)
        self.assertIn("Add AP exam credit", [b.label for b in at.button])

    def test_plan_edits_are_checked(self):
        def script():
            import streamlit as st

            from planner_app import state

            state.init()
            state.load_sample()
            out = {}
            out["dup"] = state.add_class("MAT 021B", "Fall 2028")
            out["unknown"] = state.add_class("NOPE 999", "Fall 2028")
            out["add"] = state.add_class("STA 160", "Spring 2029")
            out["move"] = state.move_class("STA 160", "Winter 2029")
            out["where"] = state.planned_term("STA 160")
            out["swap"] = state.swap_class("STA 160", "STA 141C")
            out["swapped"] = (state.planned_term("STA 160"), state.planned_term("STA 141C"))
            out["kept"] = list(st.session_state.kept)
            out["remove"] = state.remove_class("STA 141C")
            out["gone"] = state.planned_term("STA 141C")
            out["clear"] = state.clear_future("Winter 2027")
            out["left"] = sum(len(v) for v in state.plan()["quarters"].values())
            st.session_state.out = out

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        out = at.session_state.out
        self.assertIn("already in", out["dup"])
        self.assertIn("isn't in the UC Davis catalog", out["unknown"])
        self.assertIsNone(out["add"])
        self.assertIsNone(out["move"])
        self.assertEqual(out["where"], "Winter 2029")
        self.assertIsNone(out["swap"])
        self.assertEqual(out["swapped"], (None, "Winter 2029"))
        self.assertIn("STA 141C", out["kept"])
        self.assertNotIn("STA 160", out["kept"])
        self.assertIsNone(out["remove"])
        self.assertIsNone(out["gone"])
        self.assertIsNone(out["clear"])
        self.assertEqual(out["left"], 0)

    def test_four_year_plan_page(self):
        at = start()
        button(at, "Try a sample student").click().run()
        at.switch_page("app_pages/plan.py").run()
        self.assertFalse(at.exception)
        # The sample student fails STA 035A, retakes it and still finishes in four years.
        self.assertEqual([s.value for s in at.success], ["On track: you finish in Spring 2030 with 181 units."])
        self.assertTrue(any("Confirm your plan with an advisor" in c.value for c in at.caption))
        slots = at.session_state.meta["slots"]
        self.assertTrue(slots)
        self.assertTrue(all(isinstance(v, list) and v for v in slots.values()))
        # The load choice runs 12 to 17 units.
        options = at.select_slider(key="w_goal_load_popover").options
        self.assertEqual(options, [str(n) for n in range(12, 18)])

    def plan_page(self, boards, major="computer-science-bs"):
        """The Graduation plan page for a student with nothing planned, in Computer Science unless told otherwise.

        `boards` collects {class: (kind, label)} each time the page draws a board."""
        def board(years, seasons, **_):
            boards.append({c["code"]: (c["kind"], "GE" if c.get("slot") else c["tag"]) for y in years
                           for q in y["quarters"].values() for c in q["classes"] if not c.get("past")})
        patch = mock.patch("planner_app.pictures.board", board)
        patch.start()
        self.addCleanup(patch.stop)
        at = start()
        button(at, "Try a sample student").click().run()
        at.session_state.profile = {**at.session_state.profile, "major": major, "minor": None}
        at.session_state.plan = {**at.session_state.plan, "quarters": {t: [] for t in at.session_state.plan["quarters"]}}
        at.session_state.meta = {**at.session_state.meta, "reasons": {}, "swaps": {}, "slots": {}}
        at.switch_page("app_pages/plan.py").run()
        self.assertFalse(at.exception)
        return at

    def test_preview_labels_classes_like_the_plan_it_makes(self):
        boards = []
        at = self.plan_page(boards)
        preview = boards[-1]
        self.assertEqual({preview[c][0] for c in ("ECS 036A", "MAT 021B", "PHY 009A")}, {"major"})
        self.assertEqual({kind for kind, _ in preview.values()}, {"major", "ge", "writing", "free"})
        button(at, "Use this plan").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(boards[-1], preview)

    def test_preview_marks_a_held_ge_spot_as_ge(self):
        # In Statistics A.B. the audit fills one spot's GE areas with other classes. It's still a GE spot.
        boards = []
        at = self.plan_page(boards, "statistics-ab")
        preview = boards[-1]
        button(at, "Use this plan").click().run()
        self.assertFalse(at.exception)
        slots = at.session_state.meta["slots"]
        self.assertTrue(slots)
        self.assertEqual({c: preview[c] for c in slots}, {c: ("ge", "GE") for c in slots})
        self.assertEqual(boards[-1], preview)

    def test_electives_stay_free_choice_after_filling_the_gaps(self):
        boards = []
        at = self.plan_page(boards)
        button(at, "Use this plan").click().run()
        free = {c for c, (kind, _) in boards[-1].items() if kind == "free"}
        self.assertTrue(free)
        # Take out a year, then fill it again. The electives left were kept, not required.
        quarters = dict(at.session_state.plan["quarters"])
        for term in ("Fall 2027", "Winter 2028", "Spring 2028"):
            quarters[term] = []
        at.session_state.plan = {**at.session_state.plan, "quarters": quarters}
        at.run()
        button(at, "Fill the gaps for me").click().run()
        button(at, "Use this plan").click().run()
        self.assertFalse(at.exception)
        left = free & {c for codes in quarters.values() for c in codes}
        self.assertTrue(left)
        self.assertEqual({boards[-1][c] for c in left}, {("free", "Free choice")})

    def test_late_goal_says_why(self):
        at = start()
        button(at, "Try a sample student").click().run()
        at.session_state.profile = {**at.session_state.profile, "graduation": "Spring 2028"}
        at.switch_page("app_pages/plan.py").run()
        self.assertFalse(at.exception)
        warning = at.warning[0].value
        self.assertTrue(warning.startswith("**Not on time. Here's why:**"), warning)
        self.assertIn("after your Spring 2028 goal", warning)
        self.assertIn("units hold only", warning)

    def test_ge_slot_lock_and_old_loads(self):
        def script():
            import json

            import streamlit as st

            from planner_app import state

            state.init()
            state.load_sample()
            out = {}
            slot = sorted(st.session_state.meta["slots"])[0]
            term = state.planned_term(slot)
            out["fill"] = state.fill_slot(slot, "VEN 003")
            out["filled"] = (state.planned_term("VEN 003") == term, slot in st.session_state.meta["slots"],
                             "VEN 003" in st.session_state.meta["slots"], "VEN 003" in st.session_state.kept)
            out["lock"] = state.set_lock("VEN 003", True)
            out["ghost"] = state.set_lock("NOPE 999", True)
            text = state.export_text()
            state.reset()
            out["restore"] = state.import_text(text)
            out["locks"] = state.locks()
            out["slots"] = len(st.session_state.meta["slots"])
            old = json.loads(text)
            old["profile"]["load"] = 20
            out["old"] = state.import_text(json.dumps(old))
            out["load"] = state.profile()["load"]
            out["bad"] = state.set_profile(load=19)
            out["remove"] = state.remove_class("VEN 003")
            out["unlocked"] = state.locks()
            st.session_state.out = out

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        out = at.session_state.out
        self.assertIsNone(out["fill"])
        self.assertEqual(out["filled"], (True, False, False, True))
        self.assertIsNone(out["lock"])
        self.assertIn("isn't in your plan", out["ghost"])
        self.assertIsNone(out["restore"])
        self.assertEqual(out["locks"], ["VEN 003"])
        self.assertGreater(out["slots"], 0)
        self.assertIsNone(out["old"])
        self.assertEqual(out["load"], 17)
        self.assertEqual(out["bad"], "Pick between 12 and 17 units a quarter.")
        self.assertIsNone(out["remove"])
        self.assertEqual(out["unlocked"], [])

    def test_timeline_puts_grades_before_the_plan(self):
        def script():
            import streamlit as st

            from planner_app import progress, state

            state.init()
            state.load_sample()
            rows, start = progress.timeline(state.plan(), state.profile())
            st.session_state.first = rows[0]
            st.session_state.looks = [progress.quarter_state(r, start, "Spring 2030") for r in rows]
            st.session_state.terms = [r["term"] for r in rows]
            st.session_state.start = start

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        first = at.session_state.first
        self.assertEqual(first["term"], "Fall 2026")
        self.assertTrue(first["past"])
        self.assertEqual(len(first["history"]), 4)
        looks = at.session_state.looks
        self.assertEqual(looks[0], "done")
        self.assertEqual(looks[at.session_state.terms.index(at.session_state.start)], "next")
        self.assertEqual(at.session_state.terms[-1], "Spring 2030")
        self.assertNotIn("late", looks)

    def test_major_switch_page_answers_for_statistics(self):
        at = start()
        button(at, "Try a sample student").click().run()
        at.switch_page("app_pages/switch.py").run()
        at.selectbox(key="w_switch_target").select("statistics-bs").run()
        self.assertFalse(at.exception)
        answer = " ".join(m.value for m in at.markdown)
        self.assertIn("prep classes", answer)
        self.assertIn("Apply: **", answer)
        self.assertIn("**Graduation:** ", answer)
        self.assertIn("Counts toward Statistics B.S.", answer)
        self.assertIn("Won't count toward this major", answer)


class GradesToEnterTest(unittest.TestCase):
    """Home asks for grades once a quarter is over."""
    PLAN = {"history": [{"course": "MAT 021B", "status": "in_progress", "grade": None, "term": "Fall 2026"},
                        {"course": "SOC 001", "status": "completed", "grade": "A", "term": "Fall 2026"}],
            "quarters": {"Winter 2027": ["STA 035A"], "Fall 2026": ["ECS 032B"], "Spring 2027": []}}

    def test_quarters_that_are_over(self):
        from planner_app import progress
        fall, winter = (ics.dates(term)["ends"] for term in ("Fall 2026", "Winter 2027"))
        self.assertEqual(progress.grades_to_enter(self.PLAN, fall), [])  # Classes still meet on the last day.
        after = [dict(term="Fall 2026", courses=["MAT 021B", "ECS 032B"])]
        self.assertEqual(progress.grades_to_enter(self.PLAN, fall + dt.timedelta(days=1)), after)
        self.assertEqual(progress.grades_to_enter(self.PLAN, winter + dt.timedelta(days=1)),
                         after + [dict(term="Winter 2027", courses=["STA 035A"])])

    def test_a_quarter_without_registrar_dates_is_over_when_the_next_one_starts(self):
        from planner_app import engine
        self.assertFalse(engine.quarter_over("Fall 2027", engine.quarter_start("Winter 2028") - dt.timedelta(days=1)))
        self.assertTrue(engine.quarter_over("Fall 2027", engine.quarter_start("Winter 2028")))

    def test_home_asks_and_opens_my_grades(self):
        from planner_app.engine import TERMS
        with mock.patch.dict(os.environ, {"APP_PASSWORD": ""}), mock.patch("planner_app.engine.quarter_over", lambda term, today=None: term == "Fall 2026"):
            at = start()  # A made-up student still "taking" a class after its quarter ended.
            at.session_state["profile"] = {**at.session_state["profile"], "ready": True}
            at.session_state["plan"] = {"history": [dict(course="MAT 021A", status="in_progress", grade=None, term="Fall 2026")],
                                        "quarters": {t: [] for t in TERMS}}
            at.run()
            self.assertFalse(at.exception)
            self.assertIn("**Fall 2026 is over.** Add your grades for MAT 021A", " ".join(m.value for m in at.markdown))
            button(at, "Add Fall 2026 grades").click().run()
            self.assertFalse(at.exception)
            self.assertEqual(at.title[0].value, "My grades")

    def test_nothing_to_ask(self):
        with mock.patch.dict(os.environ, {"APP_PASSWORD": ""}):
            at = start()
            button(at, "Try a sample student").click().run()
            self.assertFalse(any("is over" in m.value for m in at.markdown))


class OldDueDatesTest(unittest.TestCase):
    """The app had a Due dates page. Plans saved then still open, and keep what the student typed."""

    def test_old_plans_keep_them_and_show_nothing(self):
        def script(due):
            import json

            import streamlit as st

            from planner_app import state
            state.init()
            state.add_class("SOC 001", "Spring 2027")
            clean = json.loads(state.export_text())
            st.session_state.clean = "due" in clean
            st.session_state.error = state.import_text(json.dumps({**clean, "due": due}))
            st.session_state.old_due = json.loads(state.export_text()).get("due")
            state.reset()
            st.session_state.after = json.loads(state.export_text()).get("due")

        typed = {"items": [{"id": "essay1", "title": "Essay", "due": "2027-02-01"}], "per_day": 2.0, "reset": None}
        for due, kept in ((typed, typed), ({"items": [], "per_day": 2.0, "reset": None}, None), (5, None), (None, None)):
            with self.subTest(due=due):
                at = AppTest.from_function(script, args=(due,), default_timeout=60).run()
                self.assertFalse(at.exception)
                ss = at.session_state
                self.assertEqual((ss["clean"], ss["error"], ss["old_due"], ss["after"]), (False, None, kept, None))


class NewDeployTest(unittest.TestCase):
    """Streamlit Cloud pulls new code into a running app: the old loaded copy must not stay."""

    def setUp(self):
        import sys
        ours = lambda: {n: m for n, m in sys.modules.items() if n.split(".")[0] in ("planner_app", "backend")}
        saved = ours()

        def restore():  # Put the copies other tests imported back.
            for name in ours():
                del sys.modules[name]
            sys.modules.update(saved)
        self.addCleanup(restore)
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def test_code_newer_than_the_loaded_copy_is_loaded_again(self):
        import sys

        import planner_app
        at = AppTest.from_file(APP, default_timeout=120).run()
        state_before = sys.modules["planner_app.state"]
        at.run()
        self.assertIs(sys.modules["planner_app.state"], state_before)  # Nothing changed: keep it.
        # Later tests get this copy back, so it needs its stamp back too, or every page would load the code again.
        self.addCleanup(setattr, planner_app, "LOADED", planner_app.LOADED)
        del sys.modules["planner_app"].LOADED  # As if loaded by code from before a deploy.
        at.run()
        self.assertFalse(at.exception)
        self.assertIsNot(sys.modules["planner_app.state"], state_before)
        self.assertEqual(sys.modules["planner_app"].LOADED, planner_app.code_stamp())


if __name__ == "__main__":
    unittest.main()
