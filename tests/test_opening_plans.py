"""Saved plans that are old, damaged or edited by hand: a plain message or a working plan, and nothing lost."""
import copy
import json
import os
import unittest
from pathlib import Path
from unittest import mock

import streamlit as st
from streamlit.testing.v1 import AppTest

from planner_app import device, engine, state

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
KEEPS = ("profile", "plan", "kept", "locks", "week", "ge_likes", "due", "meta", "before")


def saved(**changes):
    """A small saved plan, with whole parts replaced."""
    plan = {"history": [{"course": "SOC 001", "status": "completed", "grade": "A", "term": "Fall 2026"}],
            "quarters": {"Spring 2027": ["AAS 010"]}}
    return {"app": "aggie-course-planner", "version": 1, "profile": {"major": "data-science-bs", "ready": True, "decided": True},
            "plan": plan, **changes}


def open_plan(text):
    """The app's state after opening this text. `error` is the message a student sees, or None."""
    def script(text):
        import streamlit as st

        from planner_app import state

        state.init()
        st.session_state.error = state.import_text(text)
    return AppTest.from_function(script, args=(text,), default_timeout=60).run()


class OpeningPlansTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def assert_page_works(self, data, page):
        """The file is refused with a message, or it opens and this page draws."""
        opened = open_plan(json.dumps(data))
        self.assertFalse(opened.exception)
        if opened.session_state["error"]:
            return
        at = AppTest.from_file(APP, default_timeout=120)
        for key in KEEPS:
            at.session_state[key] = copy.deepcopy(opened.session_state[key])
        at.session_state["restored"] = True
        at.run()
        at.switch_page(f"app_pages/{page}.py").run()
        self.assertEqual([e.message for e in at.exception], [])

    def test_a_plan_this_browser_cannot_open_is_not_erased(self):
        """A class that left the catalog is enough to stop a remembered plan from opening. The browser must keep it."""
        def script(text, key):
            import streamlit as st

            from planner_app import device, state

            state.init()
            st.session_state.restored = False
            with st.container():
                st.session_state[key] = {"found": {"plan": text, "share": "", "kept": True}}
                device._restore()
            device.remember()

        text = json.dumps(saved(plan={"history": [{"course": "OLD 999", "status": "completed", "grade": "A", "term": "Fall 2026"}]}))
        with mock.patch.object(device, "_STORE") as store:
            at = AppTest.from_function(script, args=(text, device.KEY), default_timeout=60).run()
        self.assertFalse(at.exception)
        self.assertIn("couldn't open", at.session_state["device_note"])
        sent = store.call_args.kwargs["data"]
        # An empty write is what tells the browser to delete the plan it kept (_JS in device.py).
        self.assertFalse(sent["mode"] == "write" and (sent["empty"] or sent["value"] != text), sent)

    def test_undo_the_switch_is_still_there_after_saving_and_opening(self):
        """A grade added since the switch stays when it's undone, before and after a refresh."""
        def script(reopen):
            import streamlit as st

            from planner_app import state

            state.init()
            state.set_profile(major="data-science-bs", ready=True, decided=True)
            state.add_class("SOC 001", "Winter 2027")
            state.add_class("AAS 010", "Spring 2027")
            st.session_state.problems = [state.switch_major("statistics-bs"), state.add_history("SOC 001", "Winter 2027", "A")]
            if reopen:
                st.session_state.problems.append(state.import_text(state.export_text()))
            st.session_state.undo = state.undo_switch()

        for reopen in (False, True):
            with self.subTest(reopen=reopen):
                at = AppTest.from_function(script, args=(reopen,), default_timeout=60).run()
                self.assertFalse(at.exception)
                self.assertFalse(any(at.session_state["problems"]), at.session_state["problems"])
                self.assertIsNone(at.session_state["undo"])
                self.assertEqual(at.session_state["profile"]["major"], "data-science-bs")
                self.assertEqual([h["course"] for h in at.session_state["plan"]["history"]], ["SOC 001"])
                self.assertEqual(at.session_state["plan"]["quarters"]["Spring 2027"], ["AAS 010"])

    def test_a_file_with_the_wrong_kind_of_value_gets_a_message(self):
        cases = {part: saved(**{part: 5}) for part in ("profile", "plan", "week", "meta", "due", "kept", "locks")}
        cases["major"] = saved(profile={"major": ["data-science-bs"]})
        cases["due kind"] = saved(due={"items": [{"id": "essay1", "title": "Essay", "course": "", "kind": ["essay"], "due": "2027-02-01",
                                                  "hours": 5, "done": False}]})
        for year in ("0001", "9999"):
            cases["due in year " + year] = saved(due={"items": [{"id": "essay1", "title": "Essay", "course": "", "kind": "other", "due": year + "-02-01",
                                                                 "hours": 5, "done": False}]})
        texts = {name: json.dumps(data) for name, data in cases.items()} | {"brackets": "[" * 200_000}
        for name, text in texts.items():
            with self.subTest(name):
                at = open_plan(text)
                self.assertEqual([e.message for e in at.exception], [])
                self.assertIsInstance(at.session_state["error"], str)

    def test_a_grade_with_a_blank_quarter_does_not_break_the_app(self):
        data = saved()
        data["plan"]["history"][0]["term"] = " "
        self.assert_page_works(data, "grades")

    def test_a_busy_time_on_a_day_that_does_not_exist_does_not_break_the_week(self):
        busy = {"label": "Work", "days": [7], "start": 600, "end": 660}
        self.assert_page_works(saved(week={"blocked": [busy]}), "schedule")

    def test_a_reason_that_is_not_text_does_not_break_the_plan(self):
        self.assert_page_works(saved(meta={"reasons": {"AAS 010": 5}}), "plan")

    def test_a_stray_space_does_not_make_a_class_worth_nothing(self):
        """The check ignores spaces around a class or grade, so what it accepts has to work the same as without them."""
        profile = dict(major="data-science-bs", tracks={}, graduation="Spring 2030", load=16, summers=False, now=None, minor=None, skipped=[])
        planned = open_plan(json.dumps(saved(plan={"history": [], "quarters": {"Spring 2027": [" AAS 010"]}})))
        self.assertEqual(planned.session_state["plan"]["quarters"]["Spring 2027"], ["AAS 010"])
        for field, value in (("course", " SOC 001"), ("grade", "A ")):
            with self.subTest(field):
                data = saved()
                plain = engine.evaluate(data["plan"], profile)["ledger"]["earned"]
                data["plan"]["history"][0][field] = value
                at = open_plan(json.dumps(data))
                self.assertFalse(at.exception)
                if at.session_state["error"] is None:
                    self.assertEqual(engine.evaluate(at.session_state["plan"], profile)["ledger"]["earned"], plain)

    def test_a_file_with_an_editors_mark_at_the_start_opens(self):
        self.assertIsNone(open_plan("\ufeff" + json.dumps(saved())).session_state["error"])

    def test_a_file_that_cannot_open_changes_nothing(self):
        def script(text):
            import streamlit as st

            from planner_app import state

            state.init()
            state.set_profile(major="statistics-bs", ready=True, decided=True)
            state.add_class("SOC 001", "Spring 2027")
            st.session_state.was = state.export_text()
            st.session_state.error = state.import_text(text)
            st.session_state.same = state.export_text() == st.session_state.was
        for text in (json.dumps(saved(meta=5)), json.dumps(saved(due={"items": "x"})), "[]"):
            at = AppTest.from_function(script, args=(text,), default_timeout=60).run()
            self.assertTrue(at.session_state["error"])
            self.assertTrue(at.session_state["same"])

class UndoTest(unittest.TestCase):
    def test_undo_works_whatever_grade_was_added_since(self):
        self.addCleanup(st.session_state.clear)
        for grade in ("A", "I", None, "F", "D", "W"):
            for refreshed in (False, True):
                with self.subTest(grade=grade, refreshed=refreshed):
                    st.session_state.clear()
                    state.init()
                    state.load_sample()
                    self.assertIsNone(state.change_minor(None))
                    code = state.plan()["quarters"]["Winter 2027"][0]
                    self.assertIsNone(state.remove_class(code))
                    self.assertIsNone(state.add_history(code, "Winter 2027", grade))
                    if refreshed:
                        self.assertIsNone(state.import_text(state.export_text()))
                    self.assertIsNone(state.undo_switch())
                    self.assertIn(code, [h["course"] for h in state.plan()["history"]])
                    self.assertIsNone(state.planned_term(code))
