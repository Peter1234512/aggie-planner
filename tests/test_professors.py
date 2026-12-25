"""Your professors: who teaches your classes, who else does, and the difficulty a student typed in."""
import datetime as dt
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import professors
from backend.sections import REAL_OFFERINGS
from tests import department_times

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def section(course, key, who, days, start):
    return dict(course=course, id=key, crn="", instructor=who, status="published",
                meetings=[dict(kind="Lecture", section=key, days=days, start=start, end=start + 50, location="TBA")])


X = [section("XYZ 001", "A01", "Ada Lane", [0, 2], 600), section("XYZ 001", "B01", "Bo Park", [1, 3], 600),
     section("XYZ 001", "B02", "Bo Park", [0, 2], 780), section("XYZ 001", "C01", "Cy Abel", [1, 3], 600),
     section("XYZ 001", "D01", "TBA", [4], 600)]
Y = section("QRS 002", "A01", "Ada Lane", [1, 3], 610)


class RosterTest(unittest.TestCase):
    def test_one_entry_per_professor_and_unlisted_apart(self):
        found, unlisted = professors.roster([X[0], Y, section("LMN 003", "A01", "The Staff", [4], 700)])
        self.assertEqual([(r["name"], [b["course"] for b in r["sections"]]) for r in found],
                         [("Ada Lane", ["XYZ 001", "QRS 002"])])
        self.assertEqual([b["course"] for b in unlisted], ["LMN 003"])

    def test_others_count_the_sections_that_fit(self):
        rows = professors.others("XYZ 001", [X[0], Y], X)  # QRS 002 takes Tuesday and Thursday at 10:10.
        self.assertEqual(rows, [dict(name="Bo Park", sections=2, fit=1), dict(name="Cy Abel", sections=1, fit=0)])
        busy = [dict(label="Work", days=[0], start=780, end=840)]
        self.assertEqual([r["fit"] for r in professors.others("XYZ 001", [X[0], Y], X, busy)], [0, 0])

    def test_notes_put_your_class_first_and_mark_older_ones(self):
        record = dict(evidence=[dict(course="MAT 135B", term="Winter 2023"), dict(course="MAT 108", term="Fall 2022"),
                                dict(course="MAT 108", term="Winter 2027")])
        found = professors.notes(record, ["MAT 108"], "Winter 2027")
        self.assertEqual([(i["course"], i["term"], i["older"]) for i in found],
                         [("MAT 108", "Winter 2027", False), ("MAT 108", "Fall 2022", True), ("MAT 135B", "Winter 2023", True)])
        self.assertEqual(professors.notes(None, [], "Winter 2027"), [])

    def test_every_note_keeps_its_source(self):
        for name, record in json.loads((Path(APP).parent / "data/professors.v2.json").read_text())["evidence"].items():
            for item in record:
                self.assertTrue(item["source"].startswith("https://") and item["term"] and item["summary"], name)

    def test_lowest_needs_two_numbers(self):
        noted = {"Ada Lane": professors.note(3.4), "Bo Park": professors.note(2.84, dt.date(2026, 12, 23))}
        self.assertEqual(noted["Bo Park"], dict(score=2.8, on="2026-12-23"))
        self.assertEqual(professors.easiest(["Ada Lane", "Bo Park", "Cy Abel"], noted), ("Bo Park", 2.8))
        self.assertIsNone(professors.easiest(["Ada Lane", "Cy Abel"], noted))

    def test_check(self):
        good = professors.note(5)
        self.assertIsNone(professors.check({"Ada Lane": good}))
        for bad in ([], {"Ada Lane": 3}, {" ": good}, {"A" * 81: good}, {"Ada": dict(good, score=True)},
                    {"Ada": dict(good, score=5.1)}, {"Ada": dict(good, score="3")}, {"Ada": dict(good, on="soon")},
                    {"Ada": dict(good, quality=4)}, {f"P {i}": good for i in range(201)}):
            self.assertIsNotNone(professors.check(bad), str(bad)[:60])


class PageTest(unittest.TestCase):
    def setUp(self):
        department_times.use(self)
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def open(self, page):
        at = AppTest.from_file(APP, default_timeout=120).run()
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.switch_page(f"app_pages/{page}.py").run()
        self.assertFalse(at.exception)
        return at

    def test_weekly_schedule_shows_only_your_professors(self):
        at = self.open("schedule")
        self.assertEqual(at.session_state.week["difficulty"], {})  # No made-up ratings of real people.
        text = "\n".join(m.value for m in at.markdown)
        everyone = {b["instructor"] for b in REAL_OFFERINGS["Winter 2027"]["MAT 021B"]}
        keys = {b.key for b in at.button}
        mine = next(n for n in everyone if f"expert_mine_MAT_{n}" in keys)  # The name is a button.
        self.assertIn(":gray[Mathematics]", text)
        self.assertIn("section A01 (CRN 27944)", text)
        self.assertIn("**We don't know who teaches STA 035A, ECS 032B and UWP 007.**", text)
        links = {b.proto.label: b.proto.url for b in at.get("link_button")}
        self.assertEqual(set(links), {f"See {n.split()[-1]} on RateMyProfessors" for n in everyone})
        self.assertTrue(all(u.startswith("https://www.ratemyprofessors.com/") for u in links.values()))
        # Someone who only teaches other classes isn't listed.
        self.assertNotIn("Dowman Varn", text)

        box = f"w_difficulty_mine_{mine}"
        at.number_input(key=box).set_value(3.4).run()
        self.assertEqual(at.session_state.week["difficulty"][mine]["score"], 3.4)
        self.assertTrue(any(c.value.startswith("You entered 3.4 from RateMyProfessors on ") for c in at.caption))
        other = next(k.key for k in at.number_input if k.key.startswith("w_difficulty_MAT 021B_"))
        at.number_input(key=other).set_value(2.5).run()
        self.assertTrue(any("Lowest difficulty you've noted for MAT 021B: **" + other.split("_")[-1] in m.value
                            for m in at.markdown))
        at.number_input(key=box).set_value(None).run()
        self.assertNotIn(mine, at.session_state.week["difficulty"])

    def test_look_up_opens_with_your_professors(self):
        at = self.open("lookup")
        next(g for g in at.get("button_group") if g.key == "w_lookup_kind").set_value("Professors").run()
        self.assertFalse(at.exception)
        self.assertIn("Your professors", [h.value for h in at.subheader])
        at.text_input(key="w_lookup_prof_query").set_value("morris").run()
        self.assertFalse(at.exception)
        self.assertNotIn("Your professors", [h.value for h in at.subheader])
        self.assertIsNotNone(at.number_input(key="w_difficulty_lookup_Benjamin Morris"))

    def test_no_picked_schedule_and_nobody_listed(self):
        def script():
            from planner_app import professors, state
            from tests.test_professors import X

            state.init()
            professors.card("Winter 2027", ["XYZ 001"], [], {"XYZ 001": X}, [], "Winter 2027")

        def unlisted():
            from planner_app import professors, state
            from tests.test_professors import X

            state.init()
            professors.card("Winter 2027", ["XYZ 001"], [X[4]], {"XYZ 001": X[4:]}, [], "Winter 2027")

        at = AppTest.from_function(script, default_timeout=60).run()
        self.assertFalse(at.exception)
        self.assertEqual([e.label for e in at.expander], ["Who teaches XYZ 001? 3 professors"])
        self.assertIn("A search, not a checked profile", at.expander[0].caption[0].value)
        self.assertFalse(any("fit your week" in m.value for m in at.markdown))
        at = AppTest.from_function(unlisted, default_timeout=60).run()
        self.assertFalse(at.exception)
        self.assertEqual([m.value for m in at.markdown], ["**Not announced yet:** XYZ 001 section D01."])

    def test_saved_with_the_plan_and_checked(self):
        def script():
            import json

            import streamlit as st

            from planner_app import state

            state.init()
            state.load_sample()
            st.session_state.errors = [state.set_difficulty("Ada Lane", 3.25), state.set_difficulty("Bo Park", 9)]
            text = state.export_text()
            state.reset()
            st.session_state.empty = dict(state.difficulty())
            st.session_state.opened = state.import_text(text)
            st.session_state.back = dict(state.difficulty())
            data = json.loads(text)
            data["week"]["difficulty"] = {"Ada Lane": {"score": 11, "on": "2026-12-23"}}
            st.session_state.bad = state.import_text(json.dumps(data))
            del data["week"]["difficulty"]
            st.session_state.old = state.import_text(json.dumps(data))
            st.session_state.none = dict(state.difficulty())

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        ss = at.session_state
        self.assertEqual(ss.errors[0], None)
        self.assertIn("from 1 (easy) to 5 (hard)", ss.errors[1])
        self.assertEqual((ss.empty, ss.none), ({}, {}))
        self.assertEqual((ss.opened, ss.old), (None, None))
        self.assertAlmostEqual(ss.back["Ada Lane"]["score"], 3.2)
        self.assertIn("Difficulty goes from", ss.bad)


if __name__ == "__main__":
    unittest.main()
