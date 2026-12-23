"""The advisor prep sheet: what goes on it, in what order, and that it saves with the plan."""
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import advising

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
CAT = "https://catalog.ucdavis.edu/courses-subject-code/sta/"
RULES = "https://catalog.ucdavis.edu/undergraduate-education/university-degree-requirements/"
TERMS = ["Winter 2027", "Spring 2027", "Fall 2027", "Winter 2028"]


def check(term, course, status, message, source=CAT):
    return dict(term=term, course=course, status=status, message=message, source=source)


EVALUATION = {
    "checks": [check("Winter 2027", "STA 035A", "review", "Retake after F. Retake after F. Use a letter grade."),
               check("Winter 2027", "MAT 021B", "met", "Completed MAT 021A with B+."),
               check("Spring 2027", "STA 035B", "conditional", "Depends on completing MAT 021B."),
               check("Fall 2027", "STA 035C", "review", "Resolve the prerequisite issue for STA 035B.",
                     source="javascript:alert(1)")],
    "requirements": [dict(id="university", label="University requirements", status="review",
                          detail="Check general education.", source=RULES),
                     dict(id="major-1", label="Core", status="planned", detail="", source=CAT)],
    "breadth": {"rows": [dict(id="university", label="University requirements", status="review",
                              detail="Check general education.", source=RULES),
                         dict(id="ls-residence", label="Upper division in residence", status="review",
                              detail="Confirm college registration.", source=RULES)]},
    "ledger": {"entries": [dict(category="exam", name="Calculus BC", score=5, status="expected",
                                detail="Confirm it posts to your record with an advisor."),
                           dict(category="exam", name="Biology", score=2, status="excluded", detail="No credit."),
                           dict(category="ucd", name="MAT 021A", status="earned", detail="")]},
}
TROUBLE = [dict(course="STA 035A", term="Fall 2026", grade="F", label="Failed", state="planned",
                detail="Retake planned for Winter 2027."),
           dict(course="CHE 002A", term="Fall 2026", grade="D", label="Low grade", state="retaken",
                detail="You retook it in Winter 2027 and got B.")]
OFFERINGS = {"Winter 2027": {"STA 035A": "missing", "MAT 021B": "posted", "UWP 007": "missing"},
             "Winter 2028": {"STA 108": "missing", "ECS 116": "unposted"}}
ON_TIME = dict(complete=True, on_time=True, last="Spring 2030", missing=[])


def gather(done=ON_TIME, own=()):
    return advising.gather(EVALUATION, TROUBLE, OFFERINGS, done, goal="Spring 2030", terms=TERMS, own=own)


class GatherTest(unittest.TestCase):
    def test_ask_first_timing_retakes_and_own_questions(self):
        first = gather(own=["Can I study abroad?"])["first"]
        self.assertEqual([i["title"] for i in first], ["Graduating on time", "STA 035A", "My question"])
        self.assertEqual(first[1]["text"], "I got an F in Fall 2026. Retake planned for Winter 2027. "
                                           "Is that my best next step?")
        self.assertEqual(first[2]["text"], "Can I study abroad?")  # A retaken class isn't asked about.

    def test_timing_question(self):
        self.assertIn("my goal. Does it look right", advising.timing(ON_TIME, "Spring 2030"))
        late = dict(complete=True, on_time=False, last="Fall 2030", missing=[])
        self.assertEqual(advising.timing(late, "Spring 2030"),
                         "My plan finishes in Fall 2030, after my goal of Spring 2030. How can I finish on time?")
        gaps = dict(complete=False, missing=[dict(label=x) for x in "ABCD"])
        self.assertEqual(advising.timing(gaps, "Spring 2030"),
                         "My plan is still missing A, B, C and more. Which classes should fill those?")

    def test_soonest_quarters_first_and_later_ones_apart(self):
        sheet = gather()
        self.assertEqual([(t, [i["title"] for i in items]) for t, items in sheet["soon"]],
                         [("Winter 2027", ["STA 035A", "UWP 007"])])
        self.assertEqual([(t, [i["title"] for i in items]) for t, items in sheet["later"]],
                         [("Fall 2027", ["STA 035C"]), ("Winter 2028", ["STA 108"])])
        sta = sheet["soon"][0][1][0]
        # A repeated sentence is said once, and a missing offering joins the same class's item.
        self.assertEqual(sta["text"], "Retake after F. Use a letter grade. Not in the posted Winter 2027 "
                                      "sections. Is it offered then, or should I move it?")
        self.assertEqual(sta["source"], CAT)
        self.assertIsNone(sheet["later"][0][1][0]["source"])  # Only https links are kept.

    def test_credit_and_rules(self):
        sheet = gather()
        self.assertEqual([i["title"] for i in sheet["credit"]], ["AP Calculus BC, score 5"])
        self.assertEqual([i["title"] for i in sheet["rules"]],
                         ["University requirements", "Upper division in residence"])  # Each rule once.
        self.assertEqual(advising.count(sheet), 1 + 1 + 2 + 2 + 2 + 1)

    def test_own_questions(self):
        self.assertEqual(advising.own_questions("  One   question \n\n Two\n"), ["One question", "Two"])
        self.assertIsNone(advising.check_questions("A?\nB?"))
        self.assertIsNotNone(advising.check_questions("\n".join("Q?" for _ in range(advising.QUESTION_LINES + 1))))
        self.assertIsNotNone(advising.check_questions("x" * (advising.QUESTION_CHARS + 1)))
        self.assertIsNotNone(advising.check_questions(5))


class SheetTest(unittest.TestCase):
    def setUp(self):
        self.sheet = gather(own=["Is <b>this</b> & that okay?"])
        self.facts = [("Major", "Data Science B.S."), ("Goal", "Graduate in Spring 2030")]
        self.plan = [("Fall 2026", "done", ["MAT 021A (B+)", "STA 035A (F)"]),
                     ("Winter 2027", "planned", ["MAT 021B", "STA 035A"])]

    def test_print_page(self):
        page = advising.page(self.sheet, self.facts, self.plan, made="Tue Dec 22, 2026")
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn("Is &lt;b&gt;this&lt;/b&gt; &amp; that okay?", page)  # The student's text is escaped.
        self.assertNotIn("javascript:", page)
        # The meeting part, then the plan and notes, then the rest for reference, then sources.
        order = ["Ask first", "Coming up: Winter 2027", "My plan", "Notes and next steps", "For reference",
                 "Exam credit to confirm", "Degree rules the app can&#x27;t check", "Later quarters", "Sources"]
        found = [page.index(f"<h2>{h}") for h in order]
        self.assertEqual(found, sorted(found))
        # Each source is listed once and numbered in order of first use.
        self.assertEqual(page.count(f'<a href="{CAT}">'), 1)
        self.assertIn(f'<li id="source-1"><a href="{CAT}">', page)
        self.assertIn(f'<li id="source-2"><a href="{RULES}">', page)
        self.assertIn("<th scope=\"row\">Fall 2026</th><td>done</td><td>MAT 021A (B+), STA 035A (F)</td>", page)
        self.assertIn("This is not an official degree audit. Every item here needs review", page)

    def test_plain_text(self):
        text = advising.text(self.sheet, self.facts, self.plan, made="Tue Dec 22, 2026")
        self.assertTrue(text.startswith("Questions for my advising meeting (Tue Dec 22, 2026)\n\nMajor: "))
        self.assertIn("- STA 035A: Retake after F. Use a letter grade.", text)
        self.assertIn(f"[1] {CAT}", text)
        self.assertIn("Winter 2027 (planned): MAT 021B, STA 035A", text)
        self.assertLess(text.index("ASK FIRST"), text.index("DEGREE RULES"))


class AdvisorPageTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def test_sample_student_sheet(self):
        at = AppTest.from_file(APP, default_timeout=120).run()
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.switch_page("app_pages/advisor.py").run()
        self.assertFalse(at.exception)
        self.assertEqual([t.value for t in at.title], ["Get ready for your advisor"])
        lines = [m.value for m in at.markdown]
        self.assertIn("1. **Graduating on time**: My plan finishes in Spring 2030, my goal. Does it look right "
                      "to you?", lines)
        self.assertIn("2. **STA 035A**: I got an F in Fall 2026. Retake planned for Winter 2027. Is that my "
                      "best next step?", lines)
        self.assertIn("3. **My question**: Is 16 units a quarter too much while I retake STA 035A?", lines)
        self.assertTrue(any(e.label.startswith("Degree rules the app can't check") for e in at.expander))
        self.assertIn("Download my sheet", [d.proto.label for d in at.get("download_button")])
        self.assertTrue(at.code[0].value.startswith("Questions for my advising meeting"))

        at.text_area(key="w_advisor_questions").input("Can I study abroad?\n\n  Should I   add a minor? ").run()
        self.assertEqual(at.session_state.meta["questions"], "Can I study abroad?\nShould I add a minor?")
        self.assertIn("4. **My question**: Should I add a minor?", [m.value for m in at.markdown])

        at.text_area(key="w_advisor_questions").input("\n".join(f"Q{n}?" for n in range(9))).run()
        self.assertTrue(at.error)  # Too many questions: nothing saved.
        self.assertEqual(at.session_state.meta["questions"], "Can I study abroad?\nShould I add a minor?")
        self.assertFalse(at.exception)

    def test_remaking_the_plan_keeps_your_questions(self):
        def script():
            import streamlit as st

            from planner_app import engine, state

            state.init()
            state.load_sample()
            found = engine.make_routes(state.plan(), state.profile())
            st.session_state.error = state.apply_route(found["routes"][0], found["start"])
            st.session_state.after = state.questions()

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state.error)
        self.assertEqual(at.session_state.after, "Is 16 units a quarter too much while I retake STA 035A?")

    def test_questions_round_trip_and_older_saves(self):
        def script():
            import json

            import streamlit as st

            from planner_app import state

            state.init()
            state.load_sample()
            text = state.export_text()
            state.reset()
            st.session_state.error = state.import_text(text)
            st.session_state.saved_questions = state.questions()
            data = json.loads(text)
            data["meta"]["questions"] = "\n".join(["Why?"] * 9)
            st.session_state.bad = state.import_text(json.dumps(data))
            del data["meta"]["questions"]
            st.session_state.old = state.import_text(json.dumps(data))
            st.session_state.old_questions = state.questions()

        at = AppTest.from_function(script, default_timeout=120).run()
        self.assertFalse(at.exception)
        self.assertIsNone(at.session_state.error)
        self.assertEqual(at.session_state.saved_questions, "Is 16 units a quarter too much while I retake STA 035A?")
        self.assertIn("advisor questions", at.session_state.bad)
        self.assertIsNone(at.session_state.old)
        self.assertEqual(at.session_state.old_questions, "")


if __name__ == "__main__":
    unittest.main()
