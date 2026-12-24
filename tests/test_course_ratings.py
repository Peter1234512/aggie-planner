"""Course ratings: the student's own 1 to 5, saved in their plan, checked when a saved plan opens."""
import copy
import datetime as dt
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import breadth, course_ratings, ge_likes, ge_picker
from planner_app import engine, progress, state
from planner_app.engine import CATALOG

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")


def taken(course, grade="A", term="Fall 2026", status="completed"):
    return dict(course=course, status=status, grade=grade, term=term)


class RulesTest(unittest.TestCase):
    def test_words_not_stars(self):
        self.assertEqual([course_ratings.label(n) for n in range(1, 6)], ["1 Very easy", "2 Easy", "3 Medium", "4 Hard", "5 Very hard"])

    def test_one_row_a_class_newest_first(self):
        rows = course_ratings.classes([
            taken("MAT 021A", term="Fall 2025"), taken("STA 035A", "F"), taken("STA 035A", None, "Winter 2027", "in_progress"),
            taken("ECS 032A", None, "Winter 2027", "in_progress"), taken("SOC 001", "W", "Spring 2026")])
        self.assertEqual([(r["course"], r["state"]) for r in rows],
                         [("STA 035A", "done"), ("ECS 032A", "now"), ("SOC 001", "unfinished"), ("MAT 021A", "done")])

    def test_easiest_and_hardest(self):
        rows = course_ratings.classes([taken(c) for c in ("MAT 021A", "STA 035A", "ECS 032A", "SOC 001")])
        ratings = {"MAT 021A": course_ratings.note(4), "ECS 032A": course_ratings.note(2)}
        told = course_ratings.summary(rows, ratings)
        self.assertEqual((told["rated"], told["total"], told["easiest"], told["hardest"]), (2, 4, ["ECS 032A"], ["MAT 021A"]))
        same = course_ratings.summary(rows, {c: course_ratings.note(3) for c in ("MAT 021A", "ECS 032A")})
        self.assertEqual((same["rated"], same["easiest"], same["hardest"]), (2, [], []))
        self.assertEqual(course_ratings.summary([], {})["rated"], 0)

    def test_damaged_ratings_are_refused(self):
        day = dt.date(2026, 12, 24)
        self.assertEqual(course_ratings.note(4, day), {"score": 4, "on": "2026-12-24"})
        self.assertIsNone(course_ratings.check({}))
        self.assertIsNone(course_ratings.check({"MAT 021A": course_ratings.note(1)}))
        for bad in ([], None, {"MAT 021A": 4}, {"MAT 021A": {"score": 0, "on": "2026-12-24"}}, {"MAT 021A": {"score": 6, "on": "2026-12-24"}},
                    {"MAT 021A": {"score": 2.5, "on": "2026-12-24"}}, {"MAT 021A": {"score": True, "on": "2026-12-24"}},
                    {"MAT 021A": {"score": "4", "on": "2026-12-24"}}, {"MAT 021A": {"score": 4, "on": "soon"}}, {"MAT 021A": {"score": 4}},
                    {"": course_ratings.note(1)}, {f"T {n}": course_ratings.note(1) for n in range(course_ratings.MOST + 1)}):
            self.assertRegex(course_ratings.check(bad), r"^(That saved plan|Course ratings)", bad)


class AppCase(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)
        self.at = AppTest.from_file(APP, default_timeout=120).run()

    def press(self, label=None, key=None):
        next(b for b in self.at.button if (b.key == key if key else b.label == label)).click().run()
        self.assertFalse(self.at.exception)

    def go(self, page):
        self.at.switch_page(f"app_pages/{page}.py").run()
        self.assertFalse(self.at.exception)

    def said(self):
        return "\n".join(x.value for kind in (self.at.markdown, self.at.success, self.at.caption, self.at.warning, self.at.info,
                                              self.at.error) for x in kind)

    def rate(self, code, score):
        next(g for g in self.at.button_group if g.key == f"w_rate_{code}").set_value(score).run()
        self.assertFalse(self.at.exception)

    def ratings(self):
        return {c: r["score"] for c, r in self.at.session_state["week"]["course_ratings"].items()}

    def reopen(self, text=None):
        """Save the plan, close the app, open it again somewhere new, and open the saved plan."""
        ss = self.at.session_state
        text = text or json.dumps({"app": state.APP, "version": state.VERSION, "profile": ss["profile"], "plan": ss["plan"], "kept": ss["kept"],
                                   "locks": ss["locks"], "week": ss["week"], "meta": ss["meta"], "due": ss["due"],
                                   "ge_likes": ss["ge_likes"], "before": ss["before"]})

        def script():
            import streamlit as st

            from planner_app import state
            state.init()
            st.session_state.error = state.import_text(st.session_state.text)
            st.session_state.text = state.export_text()

        new = AppTest.from_function(script)
        new.session_state["text"] = text
        return new.run()


class PageTest(AppCase):
    def test_the_page_follows_pick_ges_in_the_menu(self):
        text = Path(APP).read_text()
        order = [line.split('"')[1] for line in text.splitlines() if "st.Page(" in line]
        self.assertEqual(order[order.index("app_pages/ge.py") + 1], "app_pages/ratings.py")

    def test_nothing_taken_yet(self):
        self.go("ratings")
        self.assertIn("Your classes come from My grades.", self.said())

    def test_rate_change_and_clear(self):
        self.press("Try a sample student")
        self.assertEqual(self.ratings(), state.SAMPLE_RATINGS)
        self.go("ratings")
        self.assertIn("You've rated **3 of the 4 classes** you finished.", self.said())
        self.assertIn("Easiest", [h.value for h in self.at.subheader])
        self.rate("SOC 001", 1)
        self.assertEqual(self.ratings()["SOC 001"], 1)
        self.assertIn("You've rated **4 of the 4 classes** you finished.", self.said())
        self.assertIn("**SOC 001**", self.said())
        self.rate("SOC 001", 5)
        self.assertEqual(self.ratings()["SOC 001"], 5)
        self.press(key="rate_clear_SOC 001")
        self.assertNotIn("SOC 001", self.ratings())
        self.go("grades")
        table = self.at.dataframe[0].value
        self.assertEqual(dict(zip(table["Class"], table["How hard"])),
                         {"MAT 021A": "4 Hard", "STA 035A": "5 Very hard", "ECS 032A": "2 Easy", "SOC 001": ""})

    def test_a_class_in_progress_waits(self):
        self.press("Try a sample student")
        plan = self.at.session_state["plan"]
        self.at.session_state["plan"] = {**plan, "history": plan["history"] + [taken("ECS 032B", None, "Winter 2027", "in_progress")]}
        self.go("ratings")
        self.assertIn("Rate it when it's over.", self.said())
        self.assertNotIn("w_rate_ECS 032B", [g.key for g in self.at.button_group])
        self.assertTrue(self.said().index("**ECS 032B**") < self.said().index("**SOC 001**"))

    def test_look_up_shows_your_rating(self):
        self.press("Try a sample student")
        self.go("lookup")
        next(t for t in self.at.text_input if t.key == "w_lookup_class_query").set_value("MAT 21A").run()
        self.assertIn("You rated it **4 Hard**", self.said())

    def test_start_over_clears_ratings(self):
        def script():
            import streamlit as st

            from planner_app import state
            state.init()
            state.load_sample()
            st.session_state.had = dict(state.course_ratings())
            state.set_history([h for h in state.plan()["history"] if h["course"] != "MAT 021A"])
            st.session_state.fewer = dict(state.course_ratings())
            state.reset()

        at = AppTest.from_function(script, default_timeout=60).run()
        self.assertEqual(set(at.session_state["had"]), set(state.SAMPLE_RATINGS))
        self.assertEqual(set(at.session_state["fewer"]), {"STA 035A", "ECS 032A"})
        self.assertEqual(at.session_state["week"]["course_ratings"], {})

    def test_saved_plans(self):
        self.press("Try a sample student")
        new = self.reopen()
        self.assertIsNone(new.session_state["error"])
        saved = json.loads(new.session_state["text"])
        self.assertEqual({c: r["score"] for c, r in saved["week"]["course_ratings"].items()}, state.SAMPLE_RATINGS)
        old = copy.deepcopy(saved)
        del old["week"]["course_ratings"], old["ge_likes"]
        opened = self.reopen(json.dumps(old))  # Saved before ratings and likes existed.
        self.assertIsNone(opened.session_state["error"])
        self.assertEqual(opened.session_state["week"]["course_ratings"], {})
        saved["week"]["course_ratings"]["MAT 021A"] = {"score": 9, "on": "2026-12-24"}
        damaged = self.reopen(json.dumps(saved))
        self.assertEqual(damaged.session_state["error"], "Course ratings go from 1 (very easy) to 5 (very hard).")


class WalkthroughTest(AppCase):
    """Change request 5, "Done means": the whole thing with the sample student."""

    def finish(self):
        plan, profile = self.at.session_state["plan"], self.at.session_state["profile"]
        evaluation = engine.evaluate(plan, profile)
        done = progress.finish(plan, profile, evaluation)
        self.assertEqual((done["complete"], done["last"], done["on_time"]), (True, "Spring 2030", True))
        self.assertEqual(progress.problems(evaluation), [])
        counts = ge_picker.counters(evaluation)
        self.assertFalse([r["name"] for r in [counts["total"], *counts["areas"], *counts["skills"]] if r["need"]])
        self.assertLessEqual(max(sum(engine.course(c)["units"] for c in q) for q in plan["quarters"].values()), 16)
        return [c for q in plan["quarters"].values() for c in q]

    def test_the_whole_walk(self):
        self.press("Try a sample student")
        self.at.session_state["w_ge_counts_open"] = True
        self.go("ge")
        kinds = ["English Composition", *(name for name, _ in ge_picker.AREAS.values())]
        self.assertEqual(len(kinds), 12)
        cards = [h.proto.body for h in self.at.get("html") if 'class="unit unit-ge"' in h.proto.body]
        self.assertEqual(len(cards), 13)  # The 12 types, and the total of the three big areas.
        for card in cards:
            for word in ("done", "planned", "still needed"):
                self.assertIn(word, card)
        links = " ".join(e.proto.label for e in self.at.get("link_button"))
        for name in kinds:
            self.assertIn(name, links + " ".join(b.label for b in self.at.button))

        spots = list(self.at.session_state["meta"]["slots"])
        self.assertEqual(len(spots), 6)
        plan = self.at.session_state["plan"]
        self.at.session_state["plan"] = {**plan, "quarters": {t: [c for c in q if c not in spots] for t, q in plan["quarters"].items()}}
        self.at.run()
        self.press("Add my GEs to my plan")
        self.press("Use this plan")
        self.finish()

        next(p for p in self.at.button_group if p.key == "w_like_topics").set_value(["music", "film"]).run()
        self.press("Use what I like")
        self.press("Use this plan")
        planned = self.finish()
        self.assertTrue(set(planned) & set(breadth.HISTORY))  # American History & Institutions is still covered.
        liked = {c for t in ("music", "film") for c in ge_likes.matches(CATALOG, t)}
        self.assertGreaterEqual(len(liked & set(planned)), 4)

        term = next(t for t, q in self.at.session_state["plan"]["quarters"].items() if liked & set(q))
        mine = next(c for c in self.at.session_state["plan"]["quarters"][term] if c in liked)
        self.at.session_state["kept"] = [mine]
        self.go("plan")
        self.press("Remake my plan")
        self.press("Use this plan")
        self.finish()
        self.assertIn(mine, self.at.session_state["plan"]["quarters"][term])

        self.go("ratings")
        self.rate("SOC 001", 3)
        new = self.reopen()
        self.assertIsNone(new.session_state["error"])
        self.assertEqual(new.session_state["week"]["course_ratings"]["SOC 001"]["score"], 3)
        self.assertEqual(new.session_state["ge_likes"]["topics"], ["music", "film"])


if __name__ == "__main__":
    unittest.main()
