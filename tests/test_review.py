"""Review blocks: short recall sessions the day after each lecture, in free spots in the week."""
import copy
import datetime as dt
import os
import unittest
from pathlib import Path
from unittest import mock

from dateutil import rrule
from streamlit.testing.v1 import AppTest

from backend import ics, review
from tests import department_times

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
MAT = {"course": "MAT 021B", "meetings": [{"kind": "Lecture", "days": [0, 2, 4], "start": 600, "end": 650},
                                          {"kind": "Discussion", "days": [2], "start": 850, "end": 900}]}
STA = {"course": "STA 035A", "meetings": [{"kind": "Lecture", "days": [1, 3], "start": 540, "end": 620}]}
ECS = {"course": "ECS 032B", "meetings": [{"kind": "Lecture", "days": [0, 1, 2, 3, 4], "start": 780, "end": 830}]}
WORK = {"days": [2], "start": 720, "end": 780, "label": "Work"}


def when(placed, course):
    return [(r["day"], r["start"]) for r in placed if r["course"] == course]


class BlocksTest(unittest.TestCase):
    def setUp(self):
        self.placed, self.missing = review.blocks([MAT, STA, ECS], [WORK], minutes=20,
                                                  where={"MAT 021B": "Shields Library"})

    def test_the_day_after_each_lecture_and_friday_after_class(self):
        # MWF: Tuesday and Thursday, in the gap between that day's classes; Friday's after Friday's lecture.
        self.assertEqual(when(self.placed, "MAT 021B"), [(1, 630), (3, 630), (4, 660)])
        # TR: Wednesday and Friday, both in gaps between classes.
        self.assertEqual(when(self.placed, "STA 035A"), [(2, 660), (4, 680)])
        self.assertEqual(self.missing, [])

    def test_at_most_three_a_week_spread_out(self):
        # Every weekday: Tuesday, Thursday and Friday, never more than three.
        self.assertEqual([day for day, _ in when(self.placed, "ECS 032B")], [1, 3, 4])
        self.assertGreaterEqual(dict(when(self.placed, "ECS 032B"))[4], 830 + review.WALK)

    def test_never_on_top_of_classes_busy_times_or_each_other(self):
        busy = {d: [] for d in range(5)}
        for bundle in (MAT, STA, ECS):
            for m in bundle["meetings"]:
                for d in m["days"]:
                    busy[d].append((m["start"] - review.WALK, m["end"] + review.WALK))
        busy[2].append((WORK["start"], WORK["end"]))
        for r in self.placed:
            self.assertTrue(review.DAY_START <= r["start"] and r["end"] <= review.DAY_END)
            self.assertEqual(r["end"] - r["start"], 20)
            for a, b in busy[r["day"]] + [(o["start"], o["end"]) for o in self.placed if o is not r and o["day"] == r["day"]]:
                self.assertTrue(r["end"] <= a or r["start"] >= b, (r, a, b))

    def test_a_day_without_classes_uses_the_lecture_time(self):
        placed, _ = review.blocks([STA])
        self.assertEqual(when(placed, "STA 035A"), [(2, 540), (4, 540)])  # Wed and Fri at 9am, like the lecture.

    def test_only_lectures_count_and_where_is_kept(self):
        lab = {"course": "BIS 002A", "meetings": [{"kind": "Lecture", "days": [0], "start": 600, "end": 650},
                                                  {"kind": "Discussion", "days": [2], "start": 600, "end": 650}]}
        self.assertEqual([day for day, _ in when(review.blocks([lab])[0], "BIS 002A")], [1])  # Not Thursday.
        no_lecture = {"course": "PHE 001", "meetings": [{"kind": "Activity", "days": [1], "start": 600, "end": 650}]}
        self.assertEqual([day for day, _ in when(review.blocks([no_lecture])[0], "PHE 001")], [2])
        self.assertEqual({r["location"] for r in self.placed if r["course"] == "MAT 021B"}, {"Shields Library"})

    def test_no_room_is_reported(self):
        full = [{"days": [1], "start": review.DAY_START, "end": review.DAY_END, "label": "Work"}]
        placed, missing = review.blocks([STA, {"course": "CHE 002A", "meetings": [
            {"kind": "Lecture", "days": [0], "start": 600, "end": 650}]}], full)
        self.assertEqual(missing, [("CHE 002A", 1)])
        self.assertNotIn(1, [r["day"] for r in placed])

    def test_lengths(self):
        self.assertEqual({r["end"] - r["start"] for r in review.blocks([MAT], minutes=30)[0]}, {30})
        with self.assertRaises(ValueError):
            review.blocks([MAT], minutes=45)


class CalendarFileTest(unittest.TestCase):
    def test_review_blocks_repeat_weekly_in_the_calendar_file(self):
        placed, _ = review.blocks([MAT], where={"MAT 021B": "Shields Library"})
        text = ics.build("Winter 2027", [MAT] + review.as_bundles(placed),
                         stamp=dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc))
        self.assertEqual(text.count("SUMMARY:MAT 021B Review"), 3)
        self.assertIn("LOCATION:Shields Library", text)
        self.assertIn("DESCRIPTION:Close your notes.", text)
        self.assertNotIn("Close your notes", text.split("SUMMARY:MAT 021B Lecture")[1].split("END:VEVENT")[0])
        # The Tuesday review runs every Tuesday of Winter instruction: Jan 5 to Mar 9, 10 times.
        quarter = ics.dates("Winter 2027")
        tuesdays = list(rrule.rrule(rrule.WEEKLY, byweekday=rrule.TU, dtstart=quarter["begins"],
                                    until=quarter["ends"]))
        self.assertEqual(len(tuesdays), 10)
        self.assertIn("BYDAY=TU;UNTIL=20270313T075959Z", text)

    def test_settings_check(self):
        good = {"on": True, "minutes": 20, "where": {"MAT 021B": "Library"}}
        self.assertIsNone(review.check(good))
        for bad in ({**good, "on": "yes"}, {**good, "minutes": 45}, {**good, "where": {"MAT 021B": 5}},
                    {**good, "where": {"MAT 021B": "x" * 41}}, {**good, "where": []}, None):
            self.assertIsNotNone(review.check(bad), bad)


class ReviewPageTest(unittest.TestCase):
    def setUp(self):
        department_times.use(self)
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)
        self.at = AppTest.from_file(APP, default_timeout=120).run()

    def test_sample_student_gets_review_blocks(self):
        at = self.at
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.switch_page("app_pages/schedule.py").run()
        self.assertFalse(at.exception)
        self.assertTrue(at.toggle(key="w_review_on").value)
        lines = [m.value for m in at.markdown]
        self.assertIn("**MAT 021B** · Tue 5:10pm, Thu 3:10pm, Fri 4:10pm", lines)
        self.assertTrue(any("Add times for STA 035A, ECS 032B and UWP 007" in c.value for c in at.caption))

        at.text_input(key="w_review_where_MAT 021B").input("  Shields   Library ").run()
        at.segmented_control(key="w_review_minutes").set_value(30).run()
        self.assertEqual(at.session_state.week["review"],
                         {"on": True, "minutes": 30, "where": {"MAT 021B": "Shields Library"}})
        self.assertIn("Each class and review block repeats every week", " ".join(c.value for c in at.caption))

        at.toggle(key="w_review_on").set_value(False).run()
        self.assertFalse(at.session_state.week["review"]["on"])
        self.assertNotIn("**MAT 021B** · Tue 5:10pm, Thu 3:10pm, Fri 4:10pm", [m.value for m in at.markdown])
        self.assertFalse(at.exception)

    def test_review_settings_round_trip_and_older_saves(self):
        def script():
            import json

            import streamlit as st

            from planner_app import state

            state.init()
            state.load_sample()
            state.set_review(minutes=15, where={"MAT 021B": "Library"})
            text = state.export_text()
            state.reset()
            st.session_state.error = state.import_text(text)
            st.session_state.same = state.export_text() == text
            data = json.loads(text)
            data["week"]["review"]["minutes"] = 45
            st.session_state.bad = state.import_text(json.dumps(data))
            del data["week"]["review"]
            st.session_state.old = state.import_text(json.dumps(data))
            st.session_state.old_review = state.review_settings()

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state.error)
        self.assertTrue(at.session_state.same)
        self.assertIn("review settings", at.session_state.bad)
        self.assertIsNone(at.session_state.old)
        self.assertEqual(at.session_state.old_review, {"on": False, "minutes": 20, "where": {}})

    def test_week_saved_before_review_blocks_still_opens(self):
        at = self.at
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        week = copy.deepcopy(at.session_state.week)
        del week["review"]  # A browser session from before this change.
        at.session_state["week"] = week
        at.switch_page("app_pages/schedule.py").run()
        self.assertFalse(at.exception)
        self.assertFalse(at.toggle(key="w_review_on").value)


if __name__ == "__main__":
    unittest.main()
