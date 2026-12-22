"""The weekly reset: look back, look ahead, grades to enter, and when-and-where plans."""
import datetime as dt
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import deadlines, ics, reset

TODAY = dt.date(2027, 1, 20)
APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def item(id, due, kind="homework", hours=4.0, **extra):
    return {"id": id, "kind": kind, "course": "STA 035A", "title": f"Work {id}", "due": due, "hours": hours,
            "actual": None, "done": False, "steps_done": [], **extra}


class WhenTest(unittest.TestCase):
    def test_due_with_no_reset_or_after_a_week(self):
        self.assertTrue(reset.is_due(None, TODAY))
        self.assertFalse(reset.is_due("2027-01-14", TODAY))  # 6 days ago
        self.assertTrue(reset.is_due("2027-01-13", TODAY))  # 7 days ago
        self.assertEqual(reset.next_one("2027-01-13"), TODAY)


class ReviewTest(unittest.TestCase):
    def test_counts_last_week_and_lists_the_next(self):
        # Problem sets get two days, done the day before: due Jan 18 -> steps Jan 16, 16, 17; due Jan 23 -> 21, 21, 22.
        late = item("aaaaaa", "2027-01-18", steps_done=[0, 1])
        soon = item("bbbbbb", "2027-01-23")
        later = item("cccccc", "2027-03-01")
        r = reset.review([late, soon, later], per_day=2, today=TODAY)
        self.assertEqual((r["done_steps"], r["past_steps"]), (2, 3))
        self.assertEqual([i["id"] for i in r["left_over"]], ["aaaaaa"])
        self.assertEqual([i["id"] for i in r["due_soon"]], ["bbbbbb"])
        self.assertEqual([row["step"]["date"] for row in r["coming"]],
                         [dt.date(2027, 1, 21), dt.date(2027, 1, 21), dt.date(2027, 1, 22)])
        self.assertEqual(r["busiest"], (dt.date(2027, 1, 21), 2))
        self.assertIsNone(reset.review([later, item("dddddd", "2027-01-26", kind="exam", hours=6)], per_day=2,
                                       today=TODAY)["busiest"])  # One step a day is not busy.

    def test_finished_work_counts_as_checked_off_and_drops_out(self):
        done = item("aaaaaa", "2027-01-18", done=True, actual=5.0)
        r = reset.review([done], per_day=2, today=TODAY)
        self.assertEqual((r["done_steps"], r["past_steps"], r["left_over"]), (3, 3, []))

    def test_busiest_day_and_saved_plans(self):
        a = item("aaaaaa", "2027-01-22", hours=2, plans={"0": "2pm, Shields Library"})
        b = item("bbbbbb", "2027-01-22", hours=2)
        r = reset.review([a, b], per_day=2, today=TODAY)
        self.assertEqual(r["busiest"], (dt.date(2027, 1, 20), 4))  # Two steps each on their first day.
        self.assertEqual(r["planned"], 1)
        self.assertEqual(r["coming"][0]["plan"], "2pm, Shields Library")


class GradesTest(unittest.TestCase):
    def test_quarters_that_are_over_ask_for_grades(self):
        plan = {"history": [{"course": "MAT 021B", "status": "in_progress", "grade": None, "term": "Fall 2026"},
                            {"course": "SOC 001", "status": "completed", "grade": "A", "term": "Fall 2026"}],
                "quarters": {"Winter 2027": ["STA 035A"], "Fall 2026": ["ECS 032B"], "Spring 2027": []}}
        rows = reset.grades_to_enter(plan, over=lambda term: term in ("Fall 2026", "Winter 2027"))
        self.assertEqual(rows, [{"term": "Fall 2026", "taking": ["MAT 021B"], "planned": ["ECS 032B"]},
                                {"term": "Winter 2027", "taking": [], "planned": ["STA 035A"]}])
        self.assertEqual(reset.grades_to_enter(plan, over=lambda term: False), [])

    def test_a_quarter_is_over_after_its_last_day_of_instruction(self):
        from planner_app import engine
        ends = ics.dates("Fall 2026")["ends"]
        self.assertFalse(engine.quarter_over("Fall 2026", ends))
        self.assertTrue(engine.quarter_over("Fall 2026", ends + dt.timedelta(days=1)))
        # No registrar dates for 2027-28 yet: over once the next quarter starts.
        self.assertFalse(engine.quarter_over("Fall 2027", engine.quarter_start("Winter 2028") - dt.timedelta(days=1)))
        self.assertTrue(engine.quarter_over("Fall 2027", engine.quarter_start("Winter 2028")))


class PlansTest(unittest.TestCase):
    def test_plans_are_checked_and_go_into_calendar_reminders(self):
        good = item("aaaaaa", "2027-01-23", plans={"0": "2pm, Shields Library"})
        self.assertIsNone(deadlines.check([good]))
        for plans in ({"9": "x"}, {"a": "x"}, {"0": 5}, {"0": "x" * 61}, ["x"]):
            self.assertIsNotNone(deadlines.check([{**good, "plans": plans}]), plans)
        entries = deadlines.calendar_entries([good], per_day=2, today=TODAY)
        self.assertTrue(entries[0]["description"].startswith("When and where: 2pm, Shields Library."))
        self.assertNotIn("When and where", entries[1]["description"])


class ResetAppTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)
        self.at = AppTest.from_file(APP, default_timeout=120).run()

    def test_weekly_reset_from_home(self):
        at = self.at
        self.assertFalse(any("weekly reset" in m.value.lower() for m in at.markdown))  # Nothing to reset yet.
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        card = " ".join(m.value for m in at.markdown)
        self.assertIn("**Your weekly reset**", card)
        self.assertIn("1 due date passed without Finished.", card)

        at.button(key="w_reset_open").click().run()
        self.assertFalse(at.exception)
        first = at.text_input[0]
        self.assertTrue(first.key.startswith("w_reset_plan_upprobset1_0"))
        first.input("  2pm,   Shields [Library] ").run()
        saved = next(i for i in at.session_state.due["items"] if i["id"] == "upprobset1")
        self.assertEqual(saved["plans"], {"0": "2pm, Shields (Library)"})

        at.number_input(key="w_reset_hours_lateprobset0").set_value(3.0).run()
        at.button(key="w_reset_done_lateprobset0").click().run()
        late = next(i for i in at.session_state.due["items"] if i["id"] == "lateprobset0")
        self.assertEqual((late["done"], late["actual"]), (True, 3.0))

        at.button(key="w_reset_finish").click().run()
        self.assertEqual(at.session_state.due["reset"], dt.date.today().isoformat())
        self.assertIn("Weekly reset done", at.success[0].value)
        self.assertTrue(any("**Weekly reset done** today" in m.value for m in at.markdown))

        at.switch_page("app_pages/due.py").run()
        self.assertFalse(at.exception)
        self.assertTrue(any(c.label.endswith(":blue[2pm, Shields (Library)]") for c in at.checkbox))

    def test_a_finished_quarter_asks_for_grades(self):
        from planner_app.engine import TERMS
        at = self.at  # A made-up student still "taking" a Fall 2026 class after Fall instruction ended.
        at.session_state["profile"] = {**at.session_state["profile"], "ready": True}
        at.session_state["plan"] = {"history": [dict(course="MAT 021A", status="in_progress", grade=None,
                                                     term="Fall 2026")], "quarters": {t: [] for t in TERMS}}
        at.run()
        self.assertFalse(at.exception)
        self.assertIn("Fall 2026: grades to add.", " ".join(m.value for m in at.markdown))
        at.button(key="w_reset_open").click().run()
        self.assertIn("**Fall 2026 is over.** Add your grades for MAT 021A", " ".join(m.value for m in at.markdown))
        self.assertTrue(any(b.label == "Add Fall 2026 grades" for b in at.button))

    def test_reset_date_round_trips_in_saved_plans(self):
        def script():
            import streamlit as st

            from planner_app import state

            state.init()
            state.load_sample()
            state.finish_reset()
            state.set_step_plan("upessay1", 1, "Library")
            text = state.export_text()
            state.reset()
            st.session_state.error = state.import_text(text)
            st.session_state.same = state.export_text() == text
            st.session_state.bad = state.import_text(text.replace(f'"reset": "{state.due()["reset"]}"',
                                                                  '"reset": "someday"'))

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state.error)
        self.assertTrue(at.session_state.same)
        self.assertIn("due-date settings", at.session_state.bad)


if __name__ == "__main__":
    unittest.main()
