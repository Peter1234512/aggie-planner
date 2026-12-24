"""The seat watch list: what's on it, which sections fit, and the calendar reminders to go look."""
import copy
import datetime as dt
import json
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

from dateutil import rrule
from streamlit.testing.v1 import AppTest

from backend import ics, watch
from backend.sections import REAL_OFFERINGS
from planner_app.engine import CATALOG, TERMS
from tests import department_times

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
WINTER = "Winter 2027"
D = dt.date


def rings(text):
    """Every time the reminders in a calendar file ring, as local date-times."""
    found = []
    for event in text.replace("\r\n ", "").split("BEGIN:VEVENT")[1:]:
        start = dt.datetime.strptime(re.search(r"DTSTART;TZID=America/Los_Angeles:(\S+)", event)[1], "%Y%m%dT%H%M%S")
        rule = re.search(r"RRULE:(\S+)", event)[1]
        until = dt.datetime.strptime(re.search(r"UNTIL=(\d{8}T\d{6})Z", rule)[1], "%Y%m%dT%H%M%S")
        rule = re.sub(r"UNTIL=\w+", f"UNTIL={until - dt.timedelta(hours=7):%Y%m%dT%H%M%S}", rule)
        found += list(rrule.rrulestr(rule, dtstart=start))
    return sorted(found)


class ListTest(unittest.TestCase):
    def test_put_changes_a_class_already_on_the_list(self):
        items = watch.put([], WINTER, "MAT 021B", ["27945", "27945", "39677"])
        self.assertEqual(items, [{"term": WINTER, "course": "MAT 021B", "crns": ["27945", "39677"]}])
        items = watch.put(watch.put(items, "Spring 2027", "MAT 021B"), WINTER, "MAT 021B")
        self.assertEqual([(i["term"], i["crns"]) for i in items], [(WINTER, []), ("Spring 2027", [])])
        self.assertEqual([i["term"] for i in watch.drop(items, WINTER, "MAT 021B")], ["Spring 2027"])

    def test_a_crn_is_five_digits(self):
        self.assertEqual(watch.crn(" 279 45 "), "27945")
        for wrong in ("2794", "279455", "A2794", "", None, "２７９４５"):
            self.assertIsNone(watch.crn(wrong), wrong)
        crns = [b["crn"] for rows in REAL_OFFERINGS.values() for found in rows.values() for b in found]
        self.assertTrue(all(watch.crn(n) == n for n in crns))

    def test_check_turns_away_lists_it_cant_use(self):
        ok = dict(items=[dict(term=WINTER, course="MAT 021B", crns=["27945"])], times=[720])
        self.assertIsNone(watch.check(ok, TERMS, CATALOG["courses"]))
        self.assertIsNone(watch.check(watch.DEFAULT, TERMS, CATALOG["courses"]))
        item = ok["items"][0]
        for bad in (None, [], {}, {**ok, "items": {}}, {**ok, "times": [721]}, {**ok, "times": [True]}, {**ok, "times": 5},
                    {**ok, "items": ["MAT 021B"]}, {**ok, "items": [item, item]},
                    {**ok, "items": [{**item, "term": "Winter 1999"}]}, {**ok, "items": [{**item, "term": []}]},
                    {**ok, "items": [{**item, "course": "NOPE 1"}]}, {**ok, "items": [{**item, "crns": ["<b>"]}]},
                    {**ok, "items": [{**item, "crns": [27945]}]}, {**ok, "items": [{**item, "crns": ["27945"] * 9}]},
                    {**ok, "times": [[]]}):
            self.assertIsNotNone(watch.check(bad, TERMS, CATALOG["courses"]), bad)
        many = [dict(term=WINTER, course=c, crns=[]) for c in list(CATALOG["courses"])[:watch.MOST + 1]]
        self.assertIn("up to 30", watch.check(dict(items=many, times=[]), TERMS, CATALOG["courses"]))

    def test_clashes_name_the_class_or_busy_time(self):
        section = {"meetings": [{"kind": "Lecture", "days": [0, 2], "start": 600, "end": 650}]}
        chosen = [{"course": "MAT 021B", "meetings": [{"kind": "Lecture", "days": [2], "start": 640, "end": 700}]},
                  {"course": "STA 035A", "meetings": [{"kind": "Lecture", "days": [1], "start": 600, "end": 650}]}]
        busy = [{"label": "Work", "days": [0], "start": 540, "end": 610}]
        self.assertEqual(watch.clashes("ECS 032B", section, chosen, busy), ["MAT 021B", "Work"])
        # Another section of the same class replaces yours, so it can't clash with it.
        self.assertEqual(watch.clashes("MAT 021B", section, chosen), [])


class ReminderTest(unittest.TestCase):
    early = dt.datetime(2026, 12, 1)

    def test_the_last_day_to_add_is_the_tenth_day_of_instruction(self):
        self.assertEqual(watch.last_add_day("Fall 2026"), D(2026, 10, 6))
        self.assertEqual(watch.last_add_day(WINTER), D(2027, 1, 15))
        self.assertEqual(watch.last_add_day("Spring 2027"), D(2027, 4, 9))
        self.assertIsNone(watch.last_add_day("Fall 2029"))

    def test_weekends_only_when_students_can_sign_up(self):
        for minutes in watch.TIMES:
            self.assertEqual(watch.every_day(minutes), 600 <= minutes < 1080, minutes)
        noon, night = watch.reminders(D(2027, 1, 2), D(2027, 1, 10), [1200, 720], at=self.early)  # Saturday to Sunday
        self.assertEqual((noon["weekdays"], noon["first"], noon["last"], noon["count"]),
                         (False, D(2027, 1, 2), D(2027, 1, 10), 9))
        self.assertEqual((night["weekdays"], night["first"], night["last"], night["count"]),
                         (True, D(2027, 1, 4), D(2027, 1, 8), 5))

    def test_times_already_gone_and_empty_ranges_are_left_out(self):
        at = dt.datetime(2027, 1, 4, 13, 0)  # Monday, 1pm
        noon, night = watch.reminders(D(2027, 1, 4), D(2027, 1, 5), [720, 1200], at=at)
        self.assertEqual((noon["first"], noon["count"], night["first"], night["count"]),
                         (D(2027, 1, 5), 1, D(2027, 1, 4), 2))
        self.assertEqual(watch.reminders(D(2027, 1, 9), D(2027, 1, 10), [1200], at=self.early), [])
        self.assertEqual(watch.reminders(D(2027, 1, 9), D(2027, 1, 5), [720], at=self.early), [])

    def test_the_calendar_file_rings_exactly_then(self):
        # Across the March clock change, so noon must stay noon.
        rows = watch.reminders(D(2027, 3, 12), D(2027, 3, 17), [720, 1200], at=self.early)
        items = [dict(term=WINTER, course=c, crns=[]) for c in ("MAT 021B", "STA 035A", "ECS 032B", "UWP 007")]
        text = watch.calendar(WINTER, items, rows, about=lambda i: f"{i['course']}: any section; or, ask")
        times = rings(text)
        self.assertEqual(len(times), sum(r["count"] for r in rows))
        self.assertEqual({t.hour for t in times if t.weekday() > 4}, {12})
        self.assertEqual((times[0], times[-1]), (dt.datetime(2027, 3, 12, 12), dt.datetime(2027, 3, 17, 20)))
        flat = text.replace("\r\n ", "")
        self.assertIn("SUMMARY:Check for open seats: MAT 021B\\, STA 035A\\, ECS 032B and 1 more", flat)
        self.assertIn("MAT 021B: any section\\; or\\, ask\\n", flat)
        self.assertEqual(flat.count("BEGIN:VALARM"), 2)
        self.assertEqual(flat.count("TRANSP:TRANSPARENT"), 2)
        self.assertEqual(len(set(re.findall(r"UID:(\S+)", flat))), 2)
        self.assertTrue(all(len(line.encode()) <= 75 for line in text.split("\r\n")))
        self.assertIn(watch.CLASS_SEARCH, flat)
        self.assertIn(watch.SCHEDULE_BUILDER, flat)

    def test_no_days_left_is_a_plain_message(self):
        with self.assertRaisesRegex(ValueError, "no days left"):
            ics.build_reminders([], name="x")


@mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
class PageTest(unittest.TestCase):
    """The card on Weekly schedule, on a fixed day so the reminder dates never run out."""

    def setUp(self):
        department_times.use(self)
        self.at = AppTest.from_file(APP, default_timeout=60).run()
        self.on(dt.datetime(2026, 12, 28, 9, 0))  # A Monday.
        self.press("Try a sample student")
        self.at.switch_page("app_pages/schedule.py").run()
        self.assertFalse(self.at.exception)

    def on(self, moment):
        fixed = mock.patch.object(sys.modules["backend.watch"], "now", return_value=moment)  # The app's own copy.
        fixed.start()
        self.addCleanup(fixed.stop)

    def press(self, label, key=None):
        next(b for b in self.at.button if b.label == label and (key is None or b.key == key)).click().run()
        self.assertFalse(self.at.exception)

    def items(self):
        return self.at.session_state.week["watch"]["items"]

    def text(self):
        return "\n".join(m.value for m in [*self.at.markdown, *self.at.caption])

    def test_the_sample_student_watches_a_section_and_a_class(self):
        self.assertEqual([(i["course"], len(i["crns"])) for i in self.items()], [("MAT 021B", 1), ("STA 035A", 0)])
        text = self.text()
        self.assertIn("This app can't see open seats, so it won't message you.", text)
        self.assertRegex(text, r"\*\*A02 \(CRN 27945\):\*\* Lecture Mon, Wed, Fri 3:10pm, Discussion Tue 5:10pm\. It fits your week\.")
        self.assertIn("**If it stays full, try:** A03 (CRN", text)
        self.assertEqual(text.count(f"[Schedule Builder ↗]({watch.SCHEDULE_BUILDER})"), 2)
        self.assertIn("Noon every day and 8pm on weekdays, from Mon Dec 28 to Fri Jan 15: 34 reminders.", text)
        self.assertIn("needs review", text)
        self.assertIn(f"[Coursicle ↗]({watch.COURSICLE}) is another company", text)
        self.assertIn("We haven't tested it, and it may cost money.", text)

    def test_watch_a_section_then_stop(self):
        self.at.selectbox(key=f"w_watch_class_{WINTER}").select("ECS 032B").run()
        self.at.text_input(key=f"w_watch_crn_{WINTER}_ECS 032B").input("1234").run()
        self.press("Watch it")
        self.assertIn("A CRN has 5 digits, like 12345.", [e.value for e in self.at.error])
        self.assertEqual(len(self.items()), 2)
        self.at.text_input(key=f"w_watch_crn_{WINTER}_ECS 032B").input("12345").run()
        self.press("Watch it")
        self.assertEqual(self.items()[-1], dict(term=WINTER, course="ECS 032B", crns=["12345"]))
        self.assertIn("**CRN 12345.** We don't have its times.", self.text())
        self.press("Stop watching", f"w_watch_stop_{WINTER}_ECS 032B")
        self.assertEqual([i["course"] for i in self.items()], ["MAT 021B", "STA 035A"])

    def test_changing_sections_keeps_one_row(self):
        picker = self.at.multiselect(key=f"w_watch_sections_{WINTER}_MAT 021B")
        self.assertEqual(picker.value, ["27945"])
        picker.set_value([]).run()
        self.press("Watch it")
        self.assertEqual(self.items()[0], dict(term=WINTER, course="MAT 021B", crns=[]))
        self.assertIn("**Any section.** These fit your week: ", self.text())

    def test_a_class_outside_the_plan(self):
        self.at.selectbox(key=f"w_watch_class_{WINTER}").select("Another class").run()
        self.at.text_input(key=f"w_watch_find_{WINTER}_query").input("MAT 22A").run()
        self.press("Watch it")
        self.assertEqual(self.items()[-1]["course"], "MAT 022A")
        self.assertIn(f"It isn't in your {WINTER} plan.", self.text())

    def test_reminder_times_are_saved_and_can_run_out(self):
        self.at.button_group(key="w_watch_times").set_value([]).run()
        self.assertIn("Pick at least one time.", self.text())
        self.at.button_group(key="w_watch_times").set_value([1320]).run()
        self.assertEqual(self.at.session_state.week["watch"]["times"], [1320])
        self.assertIn("10pm on weekdays, from Mon Dec 28", self.text())
        self.at.date_input(key=f"w_watch_first_{WINTER}").set_value(D(2027, 1, 9)).run()
        self.at.date_input(key=f"w_watch_last_{WINTER}").set_value(D(2027, 1, 10)).run()
        self.assertIn("No reminders fit between those days.", self.text())

    def test_after_the_last_day_to_add(self):
        self.on(dt.datetime(2027, 1, 16, 9, 0))
        self.at.run()
        self.assertFalse(self.at.exception)
        self.assertIn("The last day to add a Winter 2027 class was Fri Jan 15", self.text())

    def test_other_quarters_and_an_empty_one(self):
        from planner_app import state
        with mock.patch("streamlit.session_state", self.at.session_state):
            saved = json.loads(state.export_text())
        self.at.segmented_control(key="w_week_term_Fall 2026").set_value("Spring 2027").run()
        self.assertFalse(self.at.exception)
        self.assertIn("You aren't watching any Spring 2027 classes.", self.text())
        self.assertIn("Also watching: MAT 021B (Winter 2027), STA 035A (Winter 2027).", self.text())
        self.at.session_state.plan["quarters"][WINTER] = []
        self.at.segmented_control(key="w_week_term_Fall 2026").set_value(WINTER).run()
        self.assertFalse(self.at.exception)
        self.assertIn("**MAT 021B** Calculus", self.text())
        self.assertEqual(saved["week"]["watch"]["items"][0]["crns"], ["27945"])


class SavedPlanTest(unittest.TestCase):
    """Saved plans: the list comes back, older plans still open, and damaged lists are turned away."""

    def setUp(self):
        with mock.patch.dict(os.environ, {"APP_PASSWORD": ""}):
            self.at = AppTest.from_file(APP, default_timeout=60).run()
            next(b for b in self.at.button if b.label == "Try a sample student").click().run()

    def load(self, change=lambda week: None):
        from planner_app import state
        with mock.patch("streamlit.session_state", self.at.session_state):
            saved = json.loads(state.export_text())
            change(saved["week"])
            return state.import_text(json.dumps(saved)), copy.deepcopy(self.at.session_state.week["watch"])

    def test_round_trip(self):
        before = copy.deepcopy(self.at.session_state.week["watch"])
        self.assertEqual(self.load(), (None, before))

    def test_a_plan_saved_before_the_watch_list(self):
        self.assertEqual(self.load(lambda week: week.pop("watch")), (None, watch.DEFAULT))
        self.at.session_state.week["watch"]["items"].append("x")
        self.assertEqual(watch.DEFAULT["items"], [])  # The shared default is never changed.

    def test_a_damaged_list(self):
        error, _ = self.load(lambda week: week["watch"]["items"].append({"term": WINTER, "course": "MAT 021B", "crns": 5}))
        self.assertIn("watch list", error)


if __name__ == "__main__":
    unittest.main()
