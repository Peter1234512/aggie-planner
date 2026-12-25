"""Sections read from a saved Class Search page. The page here is made up, in the real one's layout."""
import json
import os
import unittest
from copy import deepcopy
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import ics, planb, sections
from backend.solver import solve
from scripts import import_activities
from scripts import import_class_search as search
from scripts.import_sections import CLASS_SEARCH, keep_class_search

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def row(crn, when, course="STA 013", section="A01", name="Roe, J"):
    cells = [f"<strong>{crn}</strong> <br> <em style='x'> {when} </em>", f"{course}<br>", f"{section} <br> <em> 3/0 </em>",
             "Statistics &amp; Data<br> <acronym>QL</acronym>", f"{name} <br> <em> 4.0 </em>", f"<a>view<br>{crn}</a>"]
    first, *rest = cells
    click = f"onclick=\"javascript:viewCourse('{crn}');\""
    return f'<tr bgcolor="#EBEFF5"><th {click}>{first}</th>' + "".join(f"<td {click}>{c}</td>" for c in rest) + "</tr>"


def page(*rows, count=None):
    return ("<select><option value='STA'> Statistics (STA) </option><option>-</option></select>"
            f"Search Results: {count or len(rows)} CRN's found.<table><tr><th>CRN</th></tr>{''.join(rows)}</table>")


TWO = page(row("10001", "8:00 - 8:50 AM, MWF"), row("10001", "11:00 - 11:50 AM, T"),
           row("10002", "12:10 - 1:00 PM, T", section="A02"), row("10002", "8:00 - 8:50 AM, MWF", section="A02"))
WEEKLY = [("Lecture", 3.0), ("Discussion", 1.0)]


class Reading(unittest.TestCase):
    def test_times_print_the_half_of_day_once(self):
        self.assertEqual(search.times("11:00 - 12:20 PM, TR"), ([1, 3], 660, 740))
        self.assertEqual(search.times("12:10 - 1:30 PM, TR"), ([1, 3], 730, 810))
        self.assertEqual(search.times("9:00 - 10:20 AM, MWF"), ([0, 2, 4], 540, 620))
        self.assertEqual(search.times("6:10 - 9:00 PM, W"), ([2], 1090, 1260))
        self.assertEqual(search.times("TBA"), ([], None, None))
        self.assertEqual(search.times("9:00 - 9:50 AM, S"), ([], None, None))  # No Saturday in the app's week.
        for wrong in ("13:00 - 2:00 PM, M", "9:00 - 9:00 AM, M", "9 - 10 AM, M", "8:00 - 7:00 AM, M"):
            with self.subTest(wrong), self.assertRaises(ValueError):
                search.times(wrong)

    def test_two_rows_with_one_crn_are_one_section(self):
        courses, private = search.parse(TWO)
        self.assertEqual((list(courses), private), (["STA 013"], []))
        first, second = courses["STA 013"]
        self.assertEqual((first["crn"], first["id"], first["instructor"], first["status"]), ("10001", "A01", "J. Roe", "published"))
        self.assertEqual([m["days"] for m in second["meetings"]], [[1], [0, 2, 4]])
        self.assertEqual(solve(["STA 013"], courses, [], {})["found"], 2)

    def test_missing_crns_times_letters_and_teachers(self):
        courses, private = search.parse(page(row("@", "TBA", "STA 199", "-", "The Staff"), row("10003", "TBA", "STA 141B", "001"),
                                             row("10004", "9:00 - 9:50 AM, M", "STA 194HA", "-", "The Staff")))
        self.assertEqual(private, ["STA 199"])
        self.assertEqual(courses["STA 141B"][0]["status"], "incomplete")
        self.assertEqual([courses["STA 194HA"][0][k] for k in ("id", "instructor")], ["CRN 10004", "TBA"])

    def test_a_page_that_is_cut_short_or_something_else_is_refused(self):
        with self.assertRaisesRegex(ValueError, "Save the whole page"):
            search.parse(page(row("10001", "TBA"), count=2))
        with self.assertRaisesRegex(ValueError, "isn't a Class Search"):
            search.parse("<html>Schedule Builder</html>")

    def test_names_and_subjects(self):
        self.assertEqual([search.teacher(n) for n in ("Roe Diaz, J", "The Staff", "", "Roe, Jane", "Roe")],
                         ["J. Roe Diaz", "TBA", "TBA", "Jane Roe", "Roe"])
        self.assertEqual(search.subjects(TWO), {"STA": "Statistics"})


class Types(unittest.TestCase):
    def kinds(self, listed, *rows):
        courses, _ = search.parse(page(*rows))
        search.label(courses["STA 013"], listed)
        return [[m["kind"] for m in b["meetings"]] for b in courses["STA 013"]]

    def test_hours_name_the_lecture_whichever_row_it_is_in(self):
        courses, _ = search.parse(TWO)
        search.label(courses["STA 013"], WEEKLY)
        self.assertEqual([[m["kind"] for m in b["meetings"]] for b in courses["STA 013"]],
                         [["Lecture", "Discussion"]] * 2)
        self.assertEqual([b["meetings"][0]["days"] for b in courses["STA 013"]], [[0, 2, 4]] * 2)
        self.assertEqual(self.kinds(WEEKLY, row("10001", "5:10 - 6:00 PM, R"), row("10001", "9:00 - 10:20 AM, TR")), [["Lecture", "Discussion"]])

    def test_a_tie_needs_a_meeting_the_sections_share(self):
        tie = [("Lecture", 3.0), ("Lab", 3.0)]
        lecture, labs = "9:00 - 9:50 AM, MWF", ("1:10 - 4:00 PM, T", "1:10 - 4:00 PM, R")
        self.assertEqual(self.kinds(tie, row("10001", lecture), row("10001", labs[0])), [["Class", "Class"]])
        self.assertEqual(self.kinds(tie, row("10001", lecture), row("10001", labs[0]), row("10002", labs[1], section="A02"),
                                    row("10002", lecture, section="A02")), [["Lecture", "Lab"]] * 2)

    def test_nothing_is_guessed(self):
        rows = row("10001", "9:00 - 9:50 AM, MWF"), row("10001", "1:10 - 4:00 PM, T")
        for listed in (None, [("Lecture", 3.0)], WEEKLY):  # Not in the catalog, one short, and the wrong hours.
            self.assertEqual(self.kinds(listed, *rows), [["Class", "Class"]])

    def test_catalog_activities(self):
        def block(code, text):
            return (f'<div class="courseblock"><span class="text detail-code x"><b>{code}</b></span><ul><li><span class="label">'
                    f"<em>Learning Activities:</em></span> {text}</li></ul></div>")
        found = import_activities.activities(block("STA 013", "Lecture 3 hour(s), Discussion/Laboratory 1 hour(s).")
                                  + block("STA 014", "Lecture 3 hour(s) or Seminar 3 hour(s).")
                                  + block("STA 015", "Lecture 3 hour(s), Laboratory 1.5 hour(s)."))
        self.assertEqual(found, {"STA 013": [("Lecture", 3.0), ("Discussion/lab", 1.0)],
                                 "STA 015": [("Lecture", 3.0), ("Lab", 1.5)]})


class Joining(unittest.TestCase):
    def test_a_department_entry_stays_when_its_times_match(self):
        new = search.parse(TWO)[0]
        known = deepcopy(new["STA 013"][0])
        known.update(instructor="Jane Roe", source="https://www.math.ucdavis.edu/")
        gone = {**deepcopy(known), "crn": "10009"}
        moved = deepcopy(new["STA 013"][1])
        moved["meetings"][0]["start"] -= 60
        merged, said = search.merge({"STA 013": [known, moved, gone], "MAT 021A": []}, new)
        self.assertEqual([b["instructor"] for b in merged["STA 013"]], ["Jane Roe", "J. Roe"])
        self.assertEqual(said, ["STA 013 CRN 10002: times changed", "STA 013 CRN 10009: no longer listed"])
        self.assertIn("MAT 021A", merged)

    def test_a_rebuild_from_the_departments_keeps_them(self):
        old = json.loads((sections.DATA / "sections.v2.json").read_text(encoding="utf-8"))
        new = keep_class_search(old, dict(version=2, terms={t: {} for t in old["terms"]}))
        self.assertEqual(new["terms"]["Winter 2027"]["STA 035B"], old["terms"]["Winter 2027"]["STA 035B"])
        self.assertEqual((new["classSearch"], new["subjects"]), (old["classSearch"], old["subjects"]))
        self.assertNotIn("MAT 021B", new["terms"]["Winter 2027"])


class InTheApp(unittest.TestCase):
    def test_statistics_in_winter(self):
        winter = sections.REAL_OFFERINGS["Winter 2027"]
        found = {c: x for c, x in winter.items() if c.startswith("STA ")}
        self.assertEqual((len(found), sum(map(len, found.values()))), (22, 77))
        for course, bundles in found.items():
            for b in bundles:
                with self.subTest(course=course, section=b["id"]):
                    self.assertEqual((b["source"], b["status"]), (CLASS_SEARCH, "published"))
                    self.assertEqual(sorted(m["kind"] == "Lecture" for m in b["meetings"]), [False, True])
                    self.assertEqual(b["meetings"][0]["kind"], "Lecture")
        self.assertEqual(sections.PROFESSORS["A. Farris"]["department"], "Statistics")
        self.assertEqual(sections.SAVED["Winter 2027"]["STA"], "2026-12-24")
        # A data science student's winter now fits together.
        self.assertTrue(solve(["STA 035B", "MAT 021B"], winter, [], {})["schedules"])

    def test_independent_study_is_not_called_missing(self):
        listed = {t: set(rows) for t, rows in sections.REAL_OFFERINGS.items()}
        self.assertEqual(planb.offered(listed, "STA 199", "Winter 2027"), "unknown")  # Listed without a CRN.
        self.assertEqual(planb.offered(listed, "STA 141A", "Winter 2027"), "posted")
        self.assertEqual(planb.offered(listed, "STA 142B", "Winter 2027"), "missing")

    def test_the_weekly_schedule_places_them(self):
        with mock.patch.dict(os.environ, {"APP_PASSWORD": ""}):
            at = AppTest.from_file(APP, default_timeout=120).run()
            next(b for b in at.button if b.label == "Try a sample student").click().run()
            at.switch_page("app_pages/schedule.py").run()
        self.assertFalse(at.exception)
        text = "\n".join(e.value for e in [*at.markdown, *at.caption])
        self.assertIn("**STA 035A**", text)
        self.assertRegex(text, r"Section 001 · .*Lecture Tue, Thu 12:10pm–1:30pm")
        self.assertEqual(at.button(key="expert_week_STA 035A_STA_X. Tai").label, "X. Tai")  # A name opens their research.
        self.assertIn("[Search RateMyProfessors ↗](https://www.ratemyprofessors.com/search/professors/", text)
        self.assertIn(f"[Class Search]({CLASS_SEARCH}), saved Dec 24, 2026", text)

    def test_a_name_in_two_departments_may_be_two_people(self):
        raw = json.loads((sections.DATA / "sections.v2.json").read_text(encoding="utf-8"))
        raw["terms"]["Winter 2027"]["ECS 036A"] = [{**raw["terms"]["Winter 2027"]["STA 130A"][0], "crn": "10001"}]
        read = type(sections.DATA).read_text
        with mock.patch.object(type(sections.DATA), "read_text", lambda self, **k: json.dumps(raw) if self.name == "sections.v2.json" else read(self, **k)):
            people = sections.load()[1]
        self.assertEqual(people["X. Li"]["department"], "Statistics or Computer Science")
        self.assertEqual((people["X. Li"]["match"], people["X. Li"]["link"]["status"], people["X. Li"]["rmp"]), ("uncertain", "search", None))

    def test_a_room_we_do_not_have_stays_out_of_the_calendar_file(self):
        bundle = {**sections.REAL_OFFERINGS["Winter 2027"]["STA 035B"][0], "course": "STA 035B"}
        text = ics.build("Winter 2027", [bundle])
        self.assertIn("SUMMARY:STA 035B Lecture", text)
        self.assertNotIn("LOCATION", text)


if __name__ == "__main__":
    unittest.main()
