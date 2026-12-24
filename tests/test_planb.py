"""Plan B: backup sections, reshuffles, stand-in classes and what waiting a quarter costs."""
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import planb
from tests import department_times

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def meeting(kind, days, start, end):
    return dict(kind=kind, section="S", days=days, start=start, end=end, location="TBA")


def section(course, key, *meetings, who="Ada Lane", crn=""):
    return dict(course=course, id=key, crn=crn, instructor=who, status="published", meetings=list(meetings))


LECTURE = meeting("Lecture", [0, 2, 4], 600, 650)
X = [section("XYZ 001", "A01", LECTURE, meeting("Discussion", [1], 540, 590), crn="1001"),
     section("XYZ 001", "A02", LECTURE, meeting("Discussion", [1], 840, 890), crn="1002"),
     section("XYZ 001", "A03", meeting("Lecture", [0, 2, 4], 780, 830), meeting("Discussion", [3], 540, 590),
             who="Bo Park"),
     section("XYZ 001", "A04", meeting("Lecture", [1, 3], 660, 735)),
     dict(section("XYZ 001", "A05", meeting("Lecture", [0], None, None)), status="incomplete"),
     section("XYZ 001", "A06", meeting("Lecture", [0, 2, 4], 780, 830), meeting("Discussion", [4], 900, 950),
             who="Bo Park")]
Y = [section("QRS 002", "B01", meeting("Lecture", [1, 3], 660, 735)),
     section("QRS 002", "B02", meeting("Lecture", [1, 3], 840, 915))]
BUSY = [dict(label="Work", days=[3], start=540, end=600)]


class BackupsTest(unittest.TestCase):
    def test_same_lecture_first_and_nothing_that_clashes(self):
        chosen = [X[0], Y[0]]
        top, fit, total = planb.backups("XYZ 001", chosen, X, BUSY)
        # A03 clashes with work on Thursday, A04 with QRS 002, and A05 has no times.
        self.assertEqual([f["id"] for f in top], ["A02", "A06"])
        self.assertEqual((fit, total), (2, 5))
        self.assertTrue(top[0]["same_lecture"] and top[0]["same_professor"])
        self.assertEqual([(m["kind"], m["start"]) for m in top[0]["changed"]], [("Discussion", 840)])
        self.assertFalse(top[1]["same_lecture"] or top[1]["same_professor"])

    def test_reshuffle_changes_as_few_classes_as_it_can(self):
        sections = {"XYZ 001": [X[0], X[3]], "QRS 002": Y}
        chosen = [X[0], Y[0]]
        self.assertEqual(planb.backups("XYZ 001", chosen, sections["XYZ 001"])[:2], ([], 0))
        moves = planb.reshuffle("XYZ 001", chosen, sections)
        self.assertEqual([(c, old, new["id"]) for c, old, new in moves],
                         [("XYZ 001", "A01", "A04"), ("QRS 002", "B01", "B02")])
        self.assertIsNone(planb.reshuffle("XYZ 001", chosen, {"XYZ 001": [X[0]], "QRS 002": Y}))

    def test_what_not_posted_means(self):
        available = {"Winter 2027": ["MAT 021A", "MAT 021B", "MAT 021C", "MAT 022A", "MAT 108", "ECS 189G"]}
        self.assertEqual(planb.offered(available, "MAT 021B", "Winter 2027"), "posted")
        self.assertEqual(planb.offered(available, "MAT 067", "Winter 2027"), "missing")  # Math's schedule is posted.
        self.assertEqual(planb.offered(available, "ECS 032B", "Winter 2027"), "unknown")  # One special topic only.
        self.assertEqual(planb.offered(available, "MAT 021B", "Spring 2027"), "unknown")


class SampleStudentTest(unittest.TestCase):
    def setUp(self):
        department_times.use(self)
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def test_stand_ins_and_moves(self):
        def script():
            import streamlit as st

            from planner_app import planb as checks
            from planner_app import state

            state.init()
            state.load_sample()
            plan, profile, meta = state.plan(), state.profile(), st.session_state.meta
            st.session_state.uwp = checks.stand_ins(plan, profile, meta, "UWP 007", "Winter 2027")
            st.session_state.retake = checks.retake(plan, "STA 035A"), checks.retake(plan, "MAT 021B")
            st.session_state.mat = checks.move(plan, profile, "MAT 021B", "Winter 2027")
            st.session_state.ecs = checks.move(plan, profile, "ECS 032B", "Winter 2027")
            st.session_state.sta = checks.move(plan, profile, "STA 035A", "Winter 2027")

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state.uwp, ([dict(course="UWP 007Y", posted=False),
                                                 dict(course="UWP 007V", posted=False)], 2))
        self.assertEqual(at.session_state.retake, (True, False))
        mat = at.session_state.mat
        self.assertEqual(mat["term"], "Spring 2027")  # Spring's Math schedule isn't posted, so it may run.
        self.assertEqual(mat["added"][0], ("MAT 021C", "Spring 2027"))  # Same quarter doesn't count.
        self.assertFalse(mat["worse"])
        self.assertEqual(at.session_state.ecs, dict(term="Spring 2027", added=[], worse=False))
        self.assertTrue(at.session_state.sta["worse"])

    def test_plan_b_card(self):
        at = AppTest.from_file(APP, default_timeout=120).run()
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.switch_page("app_pages/schedule.py").run()
        self.assertFalse(at.exception)
        lines = [m.value for m in at.markdown]
        self.assertIn(":material/priority_high: **Get these first:** MAT 021B and STA 035A. Other classes in "
                      "your plan wait on them.", lines)
        mat = next(v for v in lines if v.startswith("**MAT 021B** Calculus · your section **A01** (CRN 27944)"))
        self.assertIn("**A02** (CRN 27945): same lecture, Discussion Tue 5:10pm", mat)
        self.assertIn("waiting until Spring 2027 would hold up MAT 021C", mat)
        uwp = next(v for v in lines if v.startswith("**UWP 007**"))
        self.assertIn("**Stand-ins that keep your plan working:** UWP 007Y, UWP 007V.", uwp)
        self.assertIn("take it in Spring 2027 instead. Your plan still works.", uwp)
        text = at.code[-1].value
        self.assertTrue(text.startswith("Winter 2027 registration: Plan B\nGet these first: MAT 021B, STA 035A\n"))
        self.assertIn("MAT 021B section A01, CRN 27944\n  Backup sections: A02 CRN 27945;", text)


if __name__ == "__main__":
    unittest.main()
