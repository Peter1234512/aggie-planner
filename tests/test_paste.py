"""Class times a student copies from Class Search and pastes into Weekly schedule. Every class here is made up."""
import copy
import datetime as dt
import unittest
from unittest import mock

from backend import class_search, year
from backend.sections import CLASS_SEARCH, NO_ROOM, REAL_OFFERINGS
from planner_app import engine, paste, state

try:
    from tests import department_times
    from tests.test_phone import PhoneTest, button, messages, sample
except ModuleNotFoundError:  # Run from inside tests/.
    import department_times
    from test_phone import PhoneTest, button, messages, sample

TERM = "Winter 2027"
HOURS = {"ECS 036A": [("Lecture", 3.0), ("Discussion", 1.0)], "UWP 001": [("Lecture/Discussion", 4.0)]}


def row(crn, when, course="ECS 036A", section="A01", who="Roe, J"):
    """One line of the results, the way a browser copies it."""
    return f"{crn}\n{when}\t{course}\n{section}\n12/0\tA Made-Up: Title (v2)\nQL SE\t{who}\n4.0\tview\n{crn}\n"


def page(*rows, term="Winter Quarter 2027", count=None):
    return (f"Class Search Tool\nTerm:\n\n{term}\nCourse or CRN: (e.g., ASA, ASA 001 or 52970)\n"
            f"Search Results: {len(rows) if count is None else count} CRN's found.\nCRN\nTime/Days\tCourse\n" + "".join(rows))


LECTURE, FRIDAY = "9:00 - 9:50 AM, MWF", "1:10 - 2:00 PM, R"


class Reading(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(class_search, "activities", return_value=HOURS)
        patch.start()
        self.addCleanup(patch.stop)

    def read(self, *rows, **extra):
        return class_search.read_copy(page(*rows, **extra))

    def test_sections_teachers_and_types(self):
        found = self.read(row("10001", FRIDAY), row("10001", LECTURE), row("10002", LECTURE, section="A02", who="The Staff"))
        self.assertEqual((found["term"], found["rows"], found["listed"]), (TERM, 3, 3))
        first, second = found["courses"]["ECS 036A"]
        self.assertEqual((first["id"], first["crn"], first["instructor"]), ("A01", "10001", "J. Roe"))
        self.assertEqual([(m["kind"], m["days"], m["start"], m["end"]) for m in first["meetings"]],
                         [("Lecture", [0, 2, 4], 540, 590), ("Discussion", [3], 790, 840)])
        self.assertNotIn("instructor", second)

    def test_rows_that_cannot_be_used_are_told_apart(self):
        found = self.read(row("10001", LECTURE), row("10001", "TBA"), row("10002", "TBA", "UWP 001"), row("10003", "9:00 - 9:50 AM, S", "UWP 001"),
                          row("@", "TBA", "ECS 099", "-"), row("10004", "1:00 - 11:50 PM, M", "ECS 020"))
        self.assertTrue(found["courses"]["ECS 036A"][0]["gap"])
        self.assertEqual((found["untimed"], found["arranged"], found["unread"]), (["UWP 001"], ["ECS 099"], ["ECS 020"]))
        self.assertEqual(list(found["courses"]), ["ECS 036A"])

    def test_the_same_section_name_twice(self):
        found = self.read(row("10001", LECTURE), row("10002", FRIDAY), row("10001", LECTURE), row("10003", LECTURE, section="-"))
        self.assertEqual([s["id"] for s in found["courses"]["ECS 036A"]], ["A01", "A01 (10002)", "CRN 10003"])
        self.assertEqual(len(found["courses"]["ECS 036A"][0]["meetings"]), 1)

    def test_spaces_or_new_lines_between_cells(self):
        text = page(row("10001", LECTURE), row("10001", FRIDAY))
        self.assertEqual(class_search.read_copy(text.replace("\n", "\r\n"))["courses"], class_search.read_copy(text)["courses"])
        self.assertEqual(class_search.read_copy(text.replace("\n", "\t"))["courses"], class_search.read_copy(text)["courses"])

    def test_a_copied_menu_of_quarters_says_nothing(self):
        self.assertIsNone(self.read(row("10001", LECTURE), term="Winter Quarter 2027\nFall Quarter 2026\nSpring Quarter 2027")["term"])
        self.assertIsNone(class_search.read_copy("Something else")["term"])


class Adding(unittest.TestCase):
    def found(self, *rows, **extra):
        return class_search.read_copy(page(*rows, **extra))

    def test_why_a_paste_cannot_be_used(self):
        self.assertIn("couldn't find any classes", paste.problem(class_search.read_copy("hello"), TERM))
        self.assertIn("Those are Fall 2026 classes", paste.problem(self.found(row("10001", LECTURE), term="Fall Quarter 2026"), TERM))
        self.assertIsNone(paste.problem(self.found(row("10001", LECTURE)), TERM))

    def test_the_summary_names_every_class(self):
        found = self.found(row("10001", LECTURE), row("10002", "TBA", "UWP 001"), row("@", "TBA", "ECS 099", "-"), count=9, term="")
        wanted = ["ECS 036A", "UWP 001", "ECS 099", "ECS 020"]
        added = {"ECS 036A": found["courses"]["ECS 036A"]}
        said = paste.summary(found, added, wanted, TERM)
        for part in ("Added ECS 036A (1 section).", "UWP 001 was listed without a weekday time.", "ECS 099 was listed without a CRN.",
                     "ECS 020 wasn't on that page.", "We read 3 of the page's 9 rows.", "check that it was Winter Quarter 2027"):
            self.assertIn(part, said)

    def test_a_pasted_section_keeps_its_crn_day_and_source(self):
        found = self.found(row("10001", LECTURE), row("10001", "TBA"))
        saved = paste.entries(found, ["ECS 036A", "ECS 020"], dt.date(2026, 12, 24))
        week = {**copy.deepcopy(state.DEFAULT_WEEK), "custom": {TERM: saved}}
        self.assertIsNone(engine.check_week(week))
        bundle, = year.merged(TERM, {}, week["custom"])["ECS 036A"]
        self.assertEqual((bundle["crn"], bundle["copied"], bundle["source"], bundle["gap"]), ("10001", "2026-12-24", CLASS_SEARCH, True))
        self.assertEqual(bundle["meetings"][0]["location"], NO_ROOM)
        option = year.quarter(TERM, ["ECS 036A"], {}, week["custom"], [], engine.preferences([]), None)["options"][0]
        self.assertTrue(option["bundles"][0]["gap"])

    def test_a_known_section_keeps_its_room_and_full_name(self):
        known = {"ECS 036A": [dict(id="A01", crn="10001", instructor="Jane Roe", meetings=[
            dict(kind="Lecture", days=[0, 2, 4], start=540, end=590, location="YOUNG 198"),
            dict(kind="Discussion", days=[1], start=600, end=650, location=NO_ROOM)])]}
        found = self.found(row("10001", LECTURE), row("10001", FRIDAY), row("10002", LECTURE, section="A02"))
        first, second = paste.entries(found, ["ECS 036A"], dt.date(2026, 12, 24), known)["ECS 036A"]
        self.assertEqual((first["instructor"], second["instructor"]), ("Jane Roe", "J. Roe"))
        self.assertEqual([m.get("location") for m in first["meetings"] + second["meetings"]], ["YOUNG 198", None, None])

    def test_newer_sections_keep_the_ones_the_student_typed_in(self):
        typed = dict(id="Mine 1", meetings=[dict(kind="Lecture", days=[0], start=540, end=590)])
        old = {"ECS 036A": [typed, dict(typed, id="A01"), dict(typed, id="A09", copied="2026-12-01", crn="10009")], "UWP 001": [typed]}
        new = paste.together(old, {"ECS 036A": [dict(typed, id="A01", copied="2026-12-24", crn="10001")]})
        self.assertEqual([(s["id"], s.get("crn")) for s in new["ECS 036A"]], [("A01", "10001"), ("Mine 1", None)])
        self.assertEqual(new["UWP 001"], [typed])

    def test_a_class_with_very_many_sections_fits(self):
        rows = [row(str(20000 + n), FRIDAY, section=f"A{n:02}") for n in range(120)]
        week = {**copy.deepcopy(state.DEFAULT_WEEK), "custom": {TERM: self.found(*rows)["courses"]}}
        self.assertIsNone(engine.check_week(week))
        self.assertEqual(year.quarter(TERM, ["ECS 036A"], {}, week["custom"], [], engine.preferences([]), None)["status"], "complete")

    def test_a_plan_file_with_a_bad_pasted_section_is_refused(self):
        good = dict(id="A01", crn="10001", copied="2026-12-24", meetings=[dict(kind="Lecture", days=[0], start=540, end=590)])
        for change, fine in (({}, True), (dict(crn=None), False), (dict(crn="1"), False), (dict(copied="yesterday"), False),
                             (dict(copied="20261224"), False), (dict(meetings=[{**good["meetings"][0], "kind": "<b>Lab</b>"}]), False)):
            with self.subTest(change=change):
                week = {**copy.deepcopy(state.DEFAULT_WEEK), "custom": {TERM: {"ECS 036A": [{**good, **change}]}}}
                self.assertEqual(engine.check_week(week) is None, fine)


class OnThePage(PhoneTest):
    def setUp(self):
        department_times.use(self)
        super().setUp()
        self.at = sample("schedule")
        self.planned = self.at.session_state.plan["quarters"][TERM]
        self.box = self.find()
        self.course = next(c for c in self.planned if c not in REAL_OFFERINGS[TERM])
        self.timed = next(c for c in self.planned if c in REAL_OFFERINGS[TERM])

    def find(self):
        return next(e for e in self.at.expander if e.label.startswith("Get class times for "))

    def paste(self, text):
        next(t for t in self.at.text_area if t.label == "The copied page").input(text)
        button(self.at, "Add class times").click().run()
        self.assertFalse(self.at.exception)

    def saved(self):
        return self.at.session_state.week["custom"].get(TERM, {})

    def test_the_list_has_every_class_in_the_quarter(self):
        self.assertEqual(self.box.code[0].value.split(", "), list(self.planned))
        for code in self.planned:
            self.assertIn(code, self.box.label)
        self.assertIn(f"We already have times for {self.timed}", self.box.caption[0].value)
        self.assertTrue(self.box.proto.expanded)

    def test_newer_times_replace_the_ones_we_had(self):
        self.paste(page(row("10001", LECTURE, self.course), row("10002", LECTURE, self.timed)))
        self.assertEqual(set(self.saved()), {self.course, self.timed})
        self.paste(page(row("10003", FRIDAY, self.timed)))
        self.assertEqual([s["crn"] for s in self.saved()[self.timed]], ["10003"])
        self.assertIn(f"{self.course} keeps the times we already had.", messages(self.at.success)[0].replace(" keep ", " keeps "))

    def test_the_box_stays_closed_once_every_class_has_times(self):
        self.paste(page(*(row(str(10001 + n), when, c) for n, (c, when) in enumerate(
            zip(self.planned, ("8:00 - 8:50 AM, MWF", LECTURE, "10:00 - 10:50 AM, MWF", "11:00 - 11:50 AM, MWF", "12:10 - 1:00 PM, MWF"))))))
        self.assertEqual(set(self.saved()), set(self.planned))
        self.assertFalse(self.find().proto.expanded)
        self.assertEqual(self.find().code[0].value.split(", "), list(self.planned))

    def test_paste_then_remove(self):
        self.paste(page(row("10001", LECTURE, self.course), row("10002", LECTURE, "MUS 010")))
        self.assertEqual(list(self.saved()), [self.course])  # Only classes in the plan.
        self.assertIn(f"Added {self.course} (1 section).", messages(self.at.success)[0])
        self.assertTrue(any("copied" in c.value and "Class Search" in c.value for c in self.at.caption))
        self.assertIn("J. Roe", [b.label for b in self.at.button])  # A name opens their research.
        self.at.button(key=f"pasted_remove_{TERM}_{self.course}").click().run()
        self.assertEqual(self.saved(), {})

    def test_the_wrong_quarter_and_the_wrong_page_are_said_in_the_box(self):
        for text, said in ((page(row("10001", LECTURE, self.course), term="Fall Quarter 2026"), "Those are Fall 2026 classes"),
                           ("nothing useful", "couldn't find any classes"), (page(row("10001", LECTURE, "MUS 010")), "on that page")):
            with self.subTest(said=said):
                self.paste(text)
                box = self.find()
                self.assertIn(said, messages(box.error)[0])
                self.assertEqual(self.saved(), {})


if __name__ == "__main__":
    unittest.main()
