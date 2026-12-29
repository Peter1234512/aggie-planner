"""Bugs found by trying odd cases in GE swaps, saved plans, minors and course ratings.

Each test fails because of a bug that isn't fixed yet, and says what a student sees. A fix makes its test pass.
Then move the test next to the others for that part of the app. The most harmful bugs come first.
"""
import copy
import json
import os
import unittest
from pathlib import Path
from unittest import mock

import streamlit as st
from streamlit.testing.v1 import AppTest

from backend import shared_ratings
from planner_app import device, engine, likes, state

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


class Session(dict):
    """Stands in for one visitor's session, so state.py works without a page."""
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


def took(course, grade="B", term="Fall 2026"):
    return dict(course=course, status="in_progress" if grade is None else "completed", grade=grade, term=term)


class StateCase(unittest.TestCase):
    def setUp(self):
        self.ss = Session()
        patch = mock.patch.object(st, "session_state", self.ss)
        patch.start()
        self.addCleanup(patch.stop)
        state.init()

    def sample(self):
        """The sample student, and one GE the app picked for them."""
        state.load_sample()
        return next(iter(self.ss.meta["slots"]))


class DiscontinuedPagesTest(unittest.TestCase):
    """The catalog says 17 classes end in "Summer Session 1 2027". The plan check can't read that quarter and stops."""

    def test_pages_open_with_such_a_class_in_the_plan(self):
        # Seen: after adding PLB 190C, Home, My grades, Graduation plan, Pick GEs and Advisor show only an error.
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)
        at = AppTest.from_file(APP, default_timeout=120).run()
        at.session_state["profile"] = {**at.session_state["profile"], "ready": True}
        for code in ("PLB 105", "PLB 190C"):  # The first one doesn't end, and works.
            plan = copy.deepcopy(at.session_state["plan"])
            plan["quarters"]["Winter 2028"] = [code]
            self.assertIsNone(engine.validate(plan))  # The app lets the student add it.
            at.session_state["plan"] = plan
            for page in ("home", "grades", "plan", "ge", "advisor"):
                with self.subTest(code=code, page=page):
                    at.switch_page(f"app_pages/{page}.py").run()
                    self.assertEqual([e.value for e in at.exception], [])


class DiscontinuedSearchTest(StateCase):
    def test_searching_for_a_replacement_works(self):
        # Seen: typing "textiles" in the Replace box shows an error instead of classes.
        old = self.sample()
        try:
            likes.options(self.ss.plan, self.ss.profile, old, "textiles")
        except ValueError as error:
            self.fail(f"The search stopped: {error}")


class SameClassOnlineTest(StateCase):
    """MUS 010V is the online MUS 010. "What do you like?" and minors know that. Replace, Pick GEs and units don't."""

    def test_replace_does_not_offer_a_class_already_taken(self):
        # Seen: the sample student finished SOC 001. Replace says SOC 001V keeps everything covered.
        old = self.sample()
        good, _, _ = likes.options(self.ss.plan, self.ss.profile, old, "SOC 001V")
        self.assertNotIn("SOC 001V", [row["course"] for row in good])

    def test_pick_ges_marks_it_as_taken(self):
        # Seen: SOC 001 says "Already taken", but SOC 001V right below can be added.
        plan = {**state.empty_plan(), "history": [took("SOC 001")]}
        found = engine.ge_options(plan, state.DEFAULT_PROFILE, "ANY", "Winter 2028", "SOC 001V")["options"]
        self.assertEqual([row["course"] for row in found if row["addable"] and row["course"] == "SOC 001V"], [])

    def test_units_count_once(self):
        # Seen: 5 more units toward 180 and toward GE for the same class, so the plan looks finished too early.
        plan = {**state.empty_plan(), "history": [took("SOC 001")]}
        plan["quarters"]["Winter 2028"] = ["SOC 001V"]
        self.assertEqual(engine.evaluate(plan, state.DEFAULT_PROFILE)["ledger"]["planned"], 0)


class RememberedPlanTest(StateCase):
    def test_a_plan_that_does_not_open_is_not_erased(self):
        # Seen: "This device had a plan we couldn't open, so we started fresh." The browser's only copy is deleted then.
        # It can happen when a class leaves the catalog data, or the saved plan's version changes.
        self.sample()
        saved = json.loads(state.export_text())
        saved["plan"]["quarters"]["Winter 2028"] = ["ZZZ 999"]
        self.ss.clear()
        state.init()
        self.ss[device.KEY] = {"found": {"plan": json.dumps(saved), "share": "", "kept": True}}
        with mock.patch.object(device, "_STORE") as store:
            device._restore()
            self.assertIn("couldn't open", self.ss.device_note)
            device.remember()
        sent = store.call_args.kwargs["data"]
        self.assertFalse(sent["mode"] == "write" and sent["empty"], "The browser is told to delete the saved plan.")


class MinorRetakeTest(unittest.TestCase):
    def test_a_planned_retake_counts_for_the_minor(self):
        # Seen: EMS 160 is in the plan again after an F or a D, but the Materials Science minor still says EMS 160 is
        # needed, and the plan never becomes complete. The old grade is used for the new try.
        profile = {**state.DEFAULT_PROFILE, "minor": "materials-science"}
        for grade in ("F", "D"):
            with self.subTest(grade):
                plan = {**state.empty_plan(), "history": [took("EMS 160", grade)]}
                plan["quarters"]["Winter 2028"] = ["EMS 160"]
                rows = {r["id"]: r for r in engine.evaluate(plan, profile)["requirements"]}
                self.assertEqual(rows["minor-0"]["status"], "planned")


class UndoTest(StateCase):
    def setUp(self):
        super().setUp()
        self.sample()
        self.assertIsNone(state.change_minor(None))
        self.planned = self.ss.plan["quarters"]["Winter 2027"][0]

    def test_undo_is_still_there_after_a_new_class_and_a_refresh(self):
        # Seen: "Undo" promises to keep grades added since. It does, until the page is refreshed. Then the button is gone.
        self.assertIsNone(state.add_history(self.planned, "Winter 2027", "A"))
        self.assertIsNotNone(self.ss.before)
        self.assertIsNone(state.import_text(state.export_text()))
        self.assertIsNotNone(self.ss.before)

    def test_undo_works_after_an_incomplete(self):
        # Seen: pressing Undo only says "Already recorded or planned. Check the repeat grade or move the existing course."
        self.assertIsNone(state.remove_class(self.planned))
        self.assertIsNone(state.add_history(self.planned, "Winter 2027", "I"))
        self.assertIsNone(state.undo_switch())


class IncompleteTest(StateCase):
    def test_an_incomplete_can_be_added_for_a_planned_class(self):
        # Seen: every other grade works. "I (incomplete)" gives the same "Already recorded or planned" message.
        self.sample()
        self.assertIsNone(state.add_history(self.ss.plan["quarters"]["Winter 2027"][0], "Winter 2027", "I"))


class DamagedFileTest(StateCase):
    def test_a_damaged_file_gets_a_plain_message(self):
        # Seen: an error page instead of "That saved plan is damaged." Only a file changed outside the app does this.
        self.sample()
        good = json.loads(state.export_text())
        for part in ("profile", "plan", "week", "meta", "due", "kept", "locks"):
            with self.subTest(part):
                try:
                    said = state.import_text(json.dumps({**good, part: 3}))
                except (TypeError, AttributeError) as error:
                    self.fail(f"Opening it stopped: {error}")
                self.assertIsInstance(said, str)


class SharedRatingsTest(unittest.TestCase):
    def test_the_quarter_shared_is_the_one_that_was_finished(self):
        # Seen: nothing. But the switch promises to store "the quarter you took it", and it stores the retake that isn't over.
        history = [took("STA 035A", "F"), took("STA 035A", None, "Winter 2027")]
        sent = shared_ratings.to_share(history, {"STA 035A": {"score": 5, "on": "2026-12-24"}}, {"STA 035A"})
        self.assertEqual(sent, {"STA 035A": [5, "Fall 2026"]})

    def test_the_same_number_gets_the_same_word(self):
        # Seen: one class says "3.5 Medium" and another "3.5 Hard". The word uses 3.46, the number is rounded to 3.5.
        self.assertEqual(shared_ratings.label(45 / 13), shared_ratings.label(3.5))


if __name__ == "__main__":
    unittest.main()
