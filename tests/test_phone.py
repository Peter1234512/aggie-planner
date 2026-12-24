"""What a student meets on a phone: errors where they're looking, clock times, tables, and the most-used button in reach."""
import datetime as dt
import os
import re
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from planner_app import calendar
from tests import department_times

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "streamlit_app.py")
CSS = (ROOT / "planner_app" / "phone.css").read_text(encoding="utf-8")
PAGES = ["home", "grades", "switch", "plan", "ge", "ratings", "everyone", "schedule", "due", "advisor", "lookup"]


def start():
    return AppTest.from_file(APP, default_timeout=120).run()


def button(at, label):
    return next(b for b in at.button if b.label == label)


def sample(page):
    """The made-up sample student, on one page."""
    at = start()
    button(at, "Try a sample student").click().run()
    return at.switch_page(f"app_pages/{page}.py").run()


def new_student(page):
    """Setup is done and nothing else is filled in."""
    at = start()
    at.selectbox(key="w_goal_major_start").select("data-science-bs").run()
    at.segmented_control(key="w_goal_decided_start").set_value(True).run()
    button(at, "Let's go").click().run()
    return at.switch_page(f"app_pages/{page}.py").run()


def messages(kind):
    return [m.value for m in kind]


class PhoneTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)


class ClassTimesTest(PhoneTest):
    """"Add class times yourself" is at the very bottom of Weekly schedule."""

    def setUp(self):
        department_times.use(self)
        super().setUp()
        self.at = sample("schedule")
        self.term = "Winter 2027"

    def add(self, begins, ends, days=(0,)):
        at = self.at
        at.button_group(key=f"w_custom_days_{self.term}_Lecture").set_value(list(days))
        at.time_input(key=f"w_custom_start_{self.term}_Lecture").set_value(begins)
        at.time_input(key=f"w_custom_end_{self.term}_Lecture").set_value(ends)
        button(at, "Add these times").click().run()
        self.assertFalse(at.exception)

    def saved(self):
        return self.at.session_state.week["custom"].get(self.term, {})

    def form_errors(self):
        """Errors shown inside the form's own section, not at the top of the page."""
        section = next(e for e in self.at.expander if e.label == "Add class times yourself")
        return messages(section.error)

    def test_a_missing_day_is_said_in_the_form(self):
        self.add(dt.time(10, 0), dt.time(10, 50), days=())
        self.assertEqual(self.form_errors(), ["Pick at least one day for the lecture."])
        self.assertEqual(self.saved(), {})

    def test_a_class_that_ends_before_it_starts_is_said_in_the_form(self):
        self.add(dt.time(11, 0), dt.time(10, 0))
        self.assertEqual(self.form_errors(), ["A class must end after it starts."])
        self.assertEqual(self.saved(), {})

    def test_a_time_left_on_am_is_caught(self):
        self.add(dt.time(3, 10), dt.time(4, 0))
        self.assertIn("The lecture starts at 3:10am. Did you mean 3:10pm?", self.form_errors()[0])
        self.assertEqual(self.saved(), {})
        self.add(dt.time(15, 10), dt.time(16, 0))
        self.assertEqual(self.form_errors(), [])
        self.assertEqual(self.saved()["STA 035A"][0]["meetings"][0]["start"], 15 * 60 + 10)

    def test_times_are_asked_for_the_way_schedule_builder_shows_them(self):
        self.assertGreaterEqual(len(self.at.time_input), 6)  # Busy times, lecture and discussion.
        source = (ROOT / "app_pages" / "schedule.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("time_input("), source.count('format="12h"'))

    def test_a_busy_time_with_no_name_is_said_in_its_menu(self):
        button(self.at, "Add busy time").click().run()
        self.assertEqual(self.at.session_state.week["blocked"], [])
        self.assertEqual(messages(self.at.error), ["Give it a name, pick days, and make sure it ends after it starts."])
        kinds = [e.type for e in self.at.main]
        self.assertLess(kinds.index("title"), kinds.index("error"))  # Not above the page, which closed the menu.
        labels = [getattr(e, "label", None) for e in self.at.main]
        self.assertLess(kinds.index("error"), labels.index("Add busy time"))  # Below it is off a phone's screen.

    def test_the_busy_time_form_is_empty_after_adding_one(self):
        name = lambda: next(t for t in self.at.text_input if t.label == "What is it?")
        name().input("Work")
        next(g for g in self.at.button_group if g.label == "Which days?").set_value([0])
        button(self.at, "Add busy time").click().run()
        self.assertEqual([b["label"] for b in self.at.session_state.week["blocked"]], ["Work"])
        self.assertEqual(name().value, "")


class ScheduleTest(PhoneTest):
    def test_with_no_plan_it_opens_on_the_next_quarter(self):
        at = new_student("grades")
        at.text_input(key="w_add_history_query").input("mat 21a").run()
        button(at, "Add class").click().run()
        at.switch_page("app_pages/schedule.py").run()
        self.assertFalse(at.exception)
        self.assertTrue(any("Nothing is planned for **Winter 2027**" in m.value for m in at.markdown))

    def test_day_names_follow_the_calendars_own_width(self):
        # parentElement is a shadow root with no width, so every phone got "WednesdayThursday".
        self.assertIn("host.clientWidth < 640", calendar._JS)
        self.assertNotIn("parentElement.clientWidth", calendar._JS)


class GradesTest(PhoneTest):
    def test_the_grade_is_in_the_first_columns(self):
        at = sample("grades")
        history, guesses = (list(d.proto.column_order) for d in at.dataframe)
        self.assertIn("Grade", history[:3])
        self.assertIn("My guess", guesses[:2])

    def test_the_search_is_empty_again_after_adding_a_class(self):
        at = new_student("grades")
        at.text_input(key="w_add_history_query").input("mat 21a").run()
        button(at, "Add class").click().run()
        self.assertEqual([h["course"] for h in at.session_state.plan["history"]], ["MAT 021A"])
        self.assertEqual(at.text_input(key="w_add_history_query").value, "")

    def test_adding_the_same_class_twice_says_what_to_do(self):
        at = sample("grades")
        at.text_input(key="w_add_history_query").input("mat 21a").run()
        button(at, "Add class").click().run()
        self.assertEqual(messages(at.error), ["You already added MAT 021A for Fall 2026. Change its grade in the table, "
                                              "or pick the other quarter you took it."])
        self.assertEqual(len(at.session_state.plan["history"]), 4)
        self.assertFalse(at.toast)  # It's in the form; a pop-up would cover the button.

    def test_no_empty_ap_heading(self):
        at = new_student("grades")
        self.assertNotIn("AP exam credit", messages(at.header))
        self.assertTrue(button(at, "Add AP exam credit"))

    def test_searching_ap_exams_never_offers_all_of_them(self):
        at = sample("grades")
        button(at, "Add AP exam credit").click().run()
        self.assertEqual(at.multiselect(key="w_ap_names").proto.select_all, 0)


class LookUpTest(PhoneTest):
    def look_up(self, text):
        at = sample("lookup")
        at.text_input(key="w_lookup_class_query").input(text).run()
        self.assertFalse(at.exception)
        return at

    def test_add_to_my_plan_comes_before_the_sections(self):
        at = self.look_up("mat 17a")
        labels = [getattr(e, "label", None) for e in at.main]
        first = next(e.label for e in at.expander)
        self.assertRegex(first, r"^Fall 2026: \d+ sections$")
        self.assertLess(labels.index("Add to my plan"), labels.index(first))
        button(at, "Add to my plan").click().run()
        self.assertIn("MAT 017A", at.session_state.plan["quarters"]["Winter 2027"])

    def test_a_long_list_of_sections_starts_closed(self):
        many = {e.label: e.proto.expanded for e in self.look_up("mat 21b").expander}
        few = {e.label: e.proto.expanded for e in self.look_up("mat 108").expander}
        self.assertTrue(many and not any(many.values()), many)
        self.assertEqual(few, {"Fall 2026: 4 sections": True, "Winter 2027: 6 sections": True})


class PageTest(PhoneTest):
    def test_every_page_loads_the_phone_styles(self):
        for page in PAGES:
            source = (ROOT / "app_pages" / f"{page}.py").read_text(encoding="utf-8")
            self.assertIn("ui.begin()", source, page)
            self.assertNotIn("ui.flash()", source, page)

    def test_a_message_also_pops_up(self):
        # The top of the page can be thousands of pixels away.
        at = sample("grades")
        at.session_state.flash = "That didn't work."
        at.session_state.flash_ok = "This did."
        at.run()
        self.assertEqual((messages(at.error), messages(at.success)), (["That didn't work."], ["This did."]))
        self.assertEqual(messages(at.toast), ["That didn't work.", "This did."])

    def test_adding_a_due_date_keeps_the_students_place(self):
        at = new_student("due")
        self.assertFalse(any("on the left" in c.value for c in at.caption))
        next(t for t in at.text_input if t.label == "What's due?").input("Midterm 1")
        button(at, "Add").click().run()
        self.assertEqual([i["title"] for i in at.session_state.due["items"]], ["Midterm 1"])
        self.assertEqual((messages(at.toast), messages(at.success)), (["Added Midterm 1."], []))

    def test_every_rating_shows_without_swiping(self):
        at = sample("ratings")
        rows = [g for g in at.button_group if g.key and g.key.startswith("w_rate_")]
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(g.proto.wrap for g in rows))


class PhoneStylesTest(unittest.TestCase):
    def test_iphones_dont_zoom_in_on_a_box(self):
        rule = re.search(r"body :is\(input:not[^{]+\{([^}]+)\}", CSS)
        self.assertGreaterEqual(int(re.search(r"font-size: (\d+)px", rule[1])[1]), 16)

    def test_things_to_press_are_44_pixels(self):
        rule = re.search(r"/\* Big enough to press\. \*/([^{]+)\{([^}]+)\}", CSS)
        self.assertIn("min-height: 44px", rule[2])
        for name in ("stBaseButton-", "stPopoverButton", "stButtonGroup", "stPageLink-NavLink", "stSidebarNavLink", "stExpander",
                     "stExpandSidebarButton", "stSidebarCollapseButton"):
            self.assertIn(name, rule[1])


if __name__ == "__main__":
    unittest.main()
