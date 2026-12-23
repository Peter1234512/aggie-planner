"""Due dates: start dates worked out backward, steps, and guesses corrected by past work."""
import datetime as dt
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import deadlines, ics

TODAY = dt.date(2027, 1, 10)
APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def item(id, kind="project", due="2027-01-25", hours=8.0, **extra):
    return {"id": id, "kind": kind, "course": "STA 035A", "title": f"Work {id}", "due": due, "hours": hours,
            "actual": None, "done": False, "steps_done": [], **extra}


def finished(id, kind, hours, actual):
    return item(id, kind, due="2026-12-01", hours=hours, actual=actual, done=True)


class CorrectionTest(unittest.TestCase):
    def test_no_history_keeps_the_guess(self):
        self.assertEqual(deadlines.correction("project", []), (1.0, 0, None))
        self.assertEqual(deadlines.correction("project", [finished("aaaaaa", "project", 6, 9)]), (1.0, 0, None))

    def test_two_of_the_same_kind_use_the_median_ratio(self):
        history = [finished("aaaaaa", "project", 6, 9), finished("bbbbbb", "project", 5, 8)]
        ratio, count, scope = deadlines.correction("project", history)
        self.assertAlmostEqual(ratio, 1.55)
        self.assertEqual((count, scope), (2, "kind"))

    def test_three_of_any_kind_when_this_kind_has_too_few(self):
        history = [finished("aaaaaa", "project", 6, 9), finished("bbbbbb", "project", 5, 8),
                   finished("cccccc", "exam", 8, 4)]
        self.assertEqual(deadlines.correction("homework", history)[1:], (3, "all"))

    def test_ratio_is_kept_within_half_and_triple(self):
        wild = [finished("aaaaaa", "exam", 1, 50), finished("bbbbbb", "exam", 1, 40)]
        self.assertEqual(deadlines.correction("exam", wild)[0], 3.0)
        tiny = [finished("aaaaaa", "exam", 40, 1), finished("bbbbbb", "exam", 40, 2)]
        self.assertEqual(deadlines.correction("exam", tiny)[0], 0.5)

    def test_pieces_without_hours_are_ignored(self):
        history = [finished("aaaaaa", "project", 6, None), finished("bbbbbb", "project", 5, 8)]
        self.assertEqual(deadlines.correction("project", history), (1.0, 0, None))


class ScheduleTest(unittest.TestCase):
    def test_project_works_backward_from_the_day_before(self):
        plan = deadlines.schedule(item("pppppp"), [], per_day=2, today=TODAY)
        self.assertEqual(plan["finish"], dt.date(2027, 1, 24))
        self.assertEqual(plan["start"], dt.date(2027, 1, 21))  # 8 hours at 2 a day: 4 days.
        self.assertEqual([s["date"] for s in plan["steps"]][0], plan["start"])
        self.assertEqual([s["date"] for s in plan["steps"]][-1], plan["finish"])
        self.assertFalse(plan["behind"])

    def test_corrected_hours_start_earlier(self):
        history = [finished("aaaaaa", "project", 6, 9), finished("bbbbbb", "project", 5, 8)]
        plan = deadlines.schedule(item("pppppp"), history, per_day=2, today=TODAY)
        self.assertEqual(plan["hours"], 12.5)  # 8 × 1.55, to the half hour.
        self.assertEqual(plan["start"], dt.date(2027, 1, 18))  # 7 days.

    def test_exam_review_is_spread_over_at_least_four_days(self):
        plan = deadlines.schedule(item("eeeeee", "exam", due="2027-01-20", hours=2), [], per_day=6, today=TODAY)
        dates = [s["date"] for s in plan["steps"]]
        self.assertEqual(dates[0], dt.date(2027, 1, 16))
        self.assertEqual(dates[-1], dt.date(2027, 1, 19))  # The day before the exam.
        self.assertEqual(len(set(dates)), 4)
        self.assertEqual(dates, sorted(dates))

    def test_behind_says_hours_a_day_from_now(self):
        plan = deadlines.schedule(item("pppppp", due="2027-01-13", hours=8), [], per_day=2, today=TODAY)
        self.assertTrue(plan["behind"])
        self.assertEqual(plan["per_day_now"], 2.7)  # 8 hours over Jan 10, 11 and 12 (done a day early).

    def test_upcoming_lists_steps_due_dates_and_late_steps(self):
        items = [item("pppppp", due="2027-01-13", hours=8), item("qqqqqq", due="2027-03-01")]
        rows = deadlines.upcoming(items, per_day=2, today=TODAY)
        self.assertTrue(all(r["item"]["id"] == "pppppp" for r in rows))
        self.assertTrue(any(r["late"] for r in rows))
        self.assertEqual(rows[-1]["what"], "Due")
        items[0]["steps_done"] = [0, 1, 2, 3]
        self.assertEqual([r["what"] for r in deadlines.upcoming(items, per_day=2, today=TODAY)], ["Due"])

    def test_done_and_past_items_drop_out(self):
        items = [item("pppppp", due="2027-01-05"), item("qqqqqq", due="2027-01-12", done=True)]
        self.assertEqual(deadlines.upcoming(items, today=TODAY), [])
        self.assertEqual(deadlines.calendar_entries(items, today=TODAY), [])


class CheckTest(unittest.TestCase):
    def test_good_items_pass(self):
        self.assertIsNone(deadlines.check([item("pppppp"), finished("aaaaaa", "exam", 3, 4)]))

    def test_damaged_items_are_refused(self):
        bad = [[item("PPP")], [item("pppppp"), item("pppppp")], [item("pppppp", kind="quiz")],
               [item("pppppp", due="2027-02-30")], [item("pppppp", hours=-1)], [item("pppppp", hours=True)],
               [item("pppppp", steps_done=[9])], [{**item("pppppp"), "title": ""}], "nope"]
        for items in bad:
            self.assertIsNotNone(deadlines.check(items), items)


class DueCalendarTest(unittest.TestCase):
    def test_steps_and_due_dates_become_all_day_entries(self):
        entries = deadlines.calendar_entries([item("pppppp")], per_day=2, today=TODAY)
        self.assertEqual(len(entries), 4 + 1)
        text = ics.build_days(entries, stamp=dt.datetime(2027, 1, 10, tzinfo=dt.timezone.utc))
        self.assertEqual(text.count("BEGIN:VEVENT"), 5)
        self.assertIn("DTSTART;VALUE=DATE:20270121\r\nDTEND;VALUE=DATE:20270122", text)
        self.assertIn("SUMMARY:Due: STA 035A Work pppppp", text)
        self.assertLessEqual(max(len(line.encode()) for line in text.split("\r\n")), 75)
        with self.assertRaises(ValueError):
            ics.build_days([])


class DuePageTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)
        self.at = AppTest.from_file(APP, default_timeout=120).run()

    def test_sample_student_has_due_dates_and_a_calendar_file(self):
        at = self.at
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.switch_page("app_pages/due.py").run()
        self.assertFalse(at.exception)
        self.assertEqual(len([i for i in at.session_state.due["items"] if not i["done"]]), 5)  # 4 ahead, 1 late
        self.assertTrue(at.markdown[0].value.startswith("**Next:**"))
        self.assertIn("Add steps to my calendar", [d.proto.label for d in at.get("download_button")])
        learned = " ".join(m.value for m in at.markdown)
        self.assertIn("Your papers and projects took about **1.6×** your guesses (2 finished pieces)", learned)

    def test_add_check_finish_and_round_trip(self):
        at = self.at
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.switch_page("app_pages/due.py").run()
        at.text_input[0].input("Midterm 2")
        at.selectbox[0].set_value("STA 035A")
        next(b for b in at.button if b.label == "Add").click().run()
        self.assertFalse(at.exception)
        saved = next(i for i in at.session_state.due["items"] if i["title"] == "Midterm 2")
        self.assertEqual((saved["course"], saved["kind"], saved["hours"]), ("STA 035A", "homework", 3.0))
        box = next(c for c in at.checkbox if c.key == f"w_step_card_{saved['id']}_0")
        box.check().run()
        saved = next(i for i in at.session_state.due["items"] if i["title"] == "Midterm 2")
        self.assertEqual(saved["steps_done"], [0])
        at.button(key=f"w_remove_{saved['id']}").click().run()
        self.assertNotIn("Midterm 2", [i["title"] for i in at.session_state.due["items"]])

    def test_due_dates_round_trip_in_saved_plans(self):
        def script():
            import streamlit as st

            from planner_app import state

            state.init()
            state.load_sample()
            state.set_per_day(3)
            text = state.export_text()
            state.reset()
            st.session_state.cleared = state.due()["items"]
            st.session_state.error = state.import_text(text)
            st.session_state.same = state.export_text() == text
            st.session_state.broken = state.import_text(text.replace('"kind": "exam"', '"kind": "quiz"'))
            st.session_state.old = state.import_text(text.replace('"due": {', '"unused": {'))

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state.cleared, [])
        self.assertIsNone(at.session_state.error)
        self.assertTrue(at.session_state.same)
        self.assertEqual(at.session_state.broken, "Those due dates are damaged.")
        self.assertIsNone(at.session_state.old)  # Plans saved before due dates still open.


if __name__ == "__main__":
    unittest.main()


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
