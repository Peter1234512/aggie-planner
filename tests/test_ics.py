"""Calendar files: weekly classes through the quarter, skipping holidays, in Pacific time."""
import datetime as dt
import os
import unittest
from pathlib import Path
from unittest import mock

from dateutil import rrule
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from backend import ics
from backend.api import app
from backend.sections import REAL_OFFERINGS

STAMP = dt.datetime(2026, 12, 22, tzinfo=dt.timezone.utc)
APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def section(days, start=600, end=650, kind="Lecture", location="WELLMN 2", course="MAT 021B"):
    return {"course": course, "id": "A01", "crn": "12345", "instructor": "Jordan Smith",
            "meetings": [{"kind": kind, "days": days, "start": start, "end": end, "location": location}]}


def events(text):
    """Each VEVENT as {name: value}, with folded lines joined back."""
    unfolded = text.replace("\r\n ", "")
    found = []
    for block in unfolded.split("BEGIN:VEVENT\r\n")[1:]:
        fields = {}
        for line in block.split("\r\nEND:VEVENT")[0].split("\r\n"):
            name, _, value = line.partition(":")
            fields[name] = value
        found.append(fields)
    return found


def occurrences(event):
    """Expand the weekly rule the way a calendar app would, minus the skipped days."""
    start = dt.datetime.strptime(event["DTSTART;TZID=America/Los_Angeles"], "%Y%m%dT%H%M%S")
    rule = event["RRULE"].replace("Z", "")
    until = dt.datetime.strptime(rule.split("UNTIL=")[1], "%Y%m%dT%H%M%S")
    rule = rule.split(";UNTIL=")[0]
    days = list(rrule.rrulestr(f"RRULE:{rule}", dtstart=start, ignoretz=True).between(start, until, inc=True))
    skipped = {dt.datetime.strptime(x, "%Y%m%dT%H%M%S")
               for x in event.get("EXDATE;TZID=America/Los_Angeles", "").split(",") if x}
    return [d for d in days if d not in skipped]


class QuarterDatesTest(unittest.TestCase):
    def test_dates_are_sourced_and_marked_for_review(self):
        self.assertEqual(ics.terms(), ["Fall 2026", "Winter 2027", "Spring 2027"])
        self.assertEqual(ics.SOURCE, "https://registrar.ucdavis.edu/calendar/master")
        self.assertEqual(ics.STATUS, "needs review")
        self.assertIsNone(ics.dates("Fall 2027"))

    def test_dates_fall_on_the_weekdays_the_registrar_lists(self):
        expected = {"Fall 2026": ("Wed", "Fri"), "Winter 2027": ("Mon", "Fri"), "Spring 2027": ("Mon", "Thu")}
        for term, (first, last) in expected.items():
            quarter = ics.dates(term)
            self.assertEqual((f"{quarter['begins']:%a}", f"{quarter['ends']:%a}"), (first, last), term)
            for day, name in quarter["holidays"]:
                self.assertTrue(quarter["begins"] <= day <= quarter["ends"], name)
                self.assertLess(day.weekday(), 5, name)


class CalendarFileTest(unittest.TestCase):
    def test_file_is_valid_ics(self):
        text = ics.build("Winter 2027", [section([0, 2, 4])], stamp=STAMP)
        self.assertTrue(text.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"))
        self.assertTrue(text.endswith("END:VCALENDAR\r\n"))
        self.assertNotIn("\n", text.replace("\r\n", ""))
        self.assertIn("BEGIN:VTIMEZONE\r\nTZID:America/Los_Angeles", text)
        self.assertLessEqual(max(len(line.encode()) for line in text.split("\r\n")), 75)

    def test_winter_mwf_class_meets_28_times(self):
        (event,) = events(ics.build("Winter 2027", [section([0, 2, 4])], stamp=STAMP))
        days = occurrences(event)
        self.assertEqual(len(days), 30 - 2)  # Ten weeks, minus MLK Day and Presidents' Day (both Mondays).
        self.assertEqual(days[0], dt.datetime(2027, 1, 4, 10, 0))
        self.assertEqual(days[-1], dt.datetime(2027, 3, 12, 10, 0))
        self.assertNotIn(dt.datetime(2027, 1, 18, 10, 0), days)
        self.assertNotIn(dt.datetime(2027, 2, 15, 10, 0), days)
        self.assertEqual(event["DTEND;TZID=America/Los_Angeles"], "20270104T105000")
        self.assertEqual(event["SUMMARY"], "MAT 021B Lecture")
        self.assertEqual(event["LOCATION"], "WELLMN 2")

    def test_fall_starts_on_wednesday_and_skips_holidays(self):
        monday, wednesday, thursday = events(ics.build(
            "Fall 2026", [section([0]), section([2], kind="Discussion"), section([3, 4], kind="Lab")], stamp=STAMP))
        self.assertEqual(occurrences(monday)[0], dt.datetime(2026, 9, 28, 10, 0))  # Instruction begins Wed 9/23.
        self.assertEqual(occurrences(wednesday)[0], dt.datetime(2026, 9, 23, 10, 0))
        self.assertNotIn(dt.datetime(2026, 11, 11, 10, 0), occurrences(wednesday))  # Veterans Day.
        self.assertNotIn(dt.datetime(2026, 11, 26, 10, 0), occurrences(thursday))  # Thanksgiving.
        self.assertNotIn(dt.datetime(2026, 11, 27, 10, 0), occurrences(thursday))
        self.assertEqual(occurrences(thursday)[-1], dt.datetime(2026, 12, 4, 10, 0))
        self.assertNotIn("EXDATE;TZID=America/Los_Angeles", monday)

    def test_last_day_counts_in_pacific_time(self):
        # Fall ends in standard time (UTC-8), spring in daylight time (UTC-7): a 9 pm class still counts.
        (fall,) = events(ics.build("Fall 2026", [section([4], start=21 * 60, end=22 * 60)], stamp=STAMP))
        (spring,) = events(ics.build("Spring 2027", [section([3], start=21 * 60, end=22 * 60)], stamp=STAMP))
        self.assertTrue(fall["RRULE"].endswith("UNTIL=20261205T075959Z"))
        self.assertTrue(spring["RRULE"].endswith("UNTIL=20270604T065959Z"))
        self.assertEqual(occurrences(spring)[-1], dt.datetime(2027, 6, 3, 21, 0))

    def test_text_is_escaped_and_describes_the_section(self):
        (event,) = events(ics.build("Winter 2027", [section([1], location="Hall, Room 3; east")],
                                    title=lambda code: "Calculus, part 2", stamp=STAMP))
        self.assertEqual(event["LOCATION"], "Hall\\, Room 3\\; east")
        self.assertIn("Calculus\\, part 2\\nSection A01 · CRN 12345\\nInstructor: Jordan Smith", event["DESCRIPTION"])
        self.assertIn("need review", event["DESCRIPTION"])

    def test_same_section_gets_the_same_id(self):
        first = events(ics.build("Winter 2027", [section([0])], stamp=STAMP))[0]["UID"]
        again = events(ics.build("Winter 2027", [section([0])]))[0]["UID"]
        other = events(ics.build("Winter 2027", [section([1])], stamp=STAMP))[0]["UID"]
        self.assertEqual(first, again)
        self.assertNotEqual(first, other)

    def test_untimed_or_unknown_quarters_are_refused(self):
        with self.assertRaisesRegex(ValueError, "Fall 2027"):
            ics.build("Fall 2027", [section([0])])
        with self.assertRaisesRegex(ValueError, "meeting times"):
            ics.build("Winter 2027", [section([], start=0, end=0)])

    def test_real_sections_export(self):
        bundle = {**REAL_OFFERINGS["Winter 2027"]["MAT 021B"][0], "course": "MAT 021B"}
        found = events(ics.build("Winter 2027", [bundle], stamp=STAMP))
        self.assertEqual(len(found), len(bundle["meetings"]))
        self.assertEqual(ics.file_name("Winter 2027", 2), "uc-davis-classes-winter-2027-option-2.ics")


class CalendarApiTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_api_returns_a_file(self):
        response = self.client.post("/api/calendar", json={"term": "Spring 2027", "option": 1,
                                                           "sections": [section([0, 2])]})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["content-type"].startswith("text/calendar"))
        self.assertIn('filename="uc-davis-classes-spring-2027-option-1.ics"',
                      response.headers["content-disposition"])
        self.assertEqual(len(events(response.text)), 1)

    def test_api_refuses_unknown_quarters_and_bad_days(self):
        self.assertEqual(self.client.post("/api/calendar", json={
            "term": "Fall 2027", "sections": [section([0])]}).status_code, 404)
        self.assertEqual(self.client.post("/api/calendar", json={
            "term": "Winter 2027", "sections": [section([9])]}).status_code, 422)
        self.assertEqual(self.client.post("/api/calendar", json={
            "term": "Winter 2027", "sections": [{**section([0]), "extra": 1}]}).status_code, 422)


class StreamlitCalendarTest(unittest.TestCase):
    def test_schedule_page_offers_the_file(self):
        with mock.patch.dict(os.environ, {"APP_PASSWORD": ""}):
            at = AppTest.from_file(APP, default_timeout=120).run()
            next(b for b in at.button if b.label == "Try a sample student").click().run()
            at.switch_page("app_pages/schedule.py").run()
            self.assertFalse(at.exception)
            labels = [d.proto.label for d in at.get("download_button")]
            self.assertIn("Add to my calendar", labels)
            self.assertTrue(any("registrar's calendar" in c.value for c in at.caption))


if __name__ == "__main__":
    unittest.main()
