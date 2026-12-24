"""Sharing course ratings: the table, what leaves the browser, and that nothing breaks without a database.

The SQL runs here on SQLite, through a small stand-in for the Postgres driver. To run the same tests on a real
Postgres, set TEST_DATABASE_URL to an empty test database: its shared_course_ratings table is deleted.
"""
import json
import os
import re
import sqlite3
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import breadth, course_ratings, ge_likes, ge_picker, shared_ratings as shared
from planner_app import engine, likes, progress, sharing, state
from planner_app.engine import CATALOG
from tests.test_ge_add import SAMPLE, planned

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
URL = "postgresql://someone:secret@db.example.com/ratings"
REAL = os.environ.get("TEST_DATABASE_URL", "")
connect_for_real = shared.connect


class Lite:
    """A SQLite connection that takes the few psycopg calls the app makes."""

    def __init__(self, path):
        self.con = sqlite3.connect(path, timeout=10, check_same_thread=False)

    def execute(self, sql, values=()):
        if sql == shared.LISTED:
            sql = sql.replace("IF NOT EXISTS ", "")  # SQLite can't say that. It also fails here if the app adds the column twice.
        return self.con.execute(sql.replace("%s", "?"), values)

    def commit(self):
        self.con.commit()

    def rollback(self):
        self.con.rollback()

    def close(self):
        self.con.close()


class Table(unittest.TestCase):
    """A fresh, empty table for each test, and an app that starts knowing nothing about it."""

    def setUp(self):
        self.down = False
        if REAL:
            with connect_for_real(REAL) as con:
                con.execute("DROP TABLE IF EXISTS shared_course_ratings")
        else:
            keep = self.enterContext(__import__("tempfile").TemporaryDirectory())
            self.path = f"{keep}/ratings.sqlite3"
        self.opened = []
        for patch in (mock.patch.object(shared, "connect", self.open), mock.patch.dict(os.environ, {"APP_PASSWORD": "", sharing.NAME: URL})):
            patch.start()
            self.addCleanup(patch.stop)
        sharing.BOX.clear()
        self.addCleanup(sharing.BOX.clear)

    def open(self, url):
        self.opened.append(url)
        if self.down:
            raise OSError("The database is asleep.")
        con = connect_for_real(REAL) if REAL else Lite(self.path)
        self.addCleanup(con.close)
        return con

    def table(self):
        """{(class, rating, quarter)} and the codes, straight from the table."""
        con = self.open("test")
        try:
            shared.set_up(con)
            return con.execute("SELECT browser, course, score, term FROM shared_course_ratings ORDER BY course").fetchall()
        finally:
            con.close()

    def rows(self):
        return [tuple(r[1:]) for r in self.table()]

    def add(self, course, *scores, term="Fall 2025", listed=True):
        """Ratings from other students."""
        con = self.open("test")
        shared.set_up(con)
        for n, score in enumerate(scores):
            who = f"other-student-number-{n}"
            old = {c: [s, t] for b, c, s, t, _ in con.execute("SELECT * FROM shared_course_ratings").fetchall() if b == shared._code(who)}
            shared.save(con, who, {**old, course: [score, term]}, listed)
        con.close()


class TableTest(Table):
    def test_save_replaces_and_deletes(self):
        con = self.open("test")
        shared.set_up(con)
        shared.set_up(con)  # Harmless the second time.
        me = "a-random-browser-id"
        shared.save(con, me, {"MAT 021A": [4, "Fall 2026"], "ECS 032A": [2, "Fall 2026"]})
        shared.save(con, me, {"MAT 021A": [3, "Fall 2026"]})
        self.assertEqual(self.rows(), [("MAT 021A", 3, "Fall 2026")])
        shared.save(con, "another-browser-id", {"MAT 021A": [5, "Fall 2025"]})
        shared.save(con, me, {})
        self.assertEqual(self.rows(), [("MAT 021A", 5, "Fall 2025")])
        con.close()

    def test_only_these_things_are_stored_and_not_the_id_itself(self):
        con = self.open("test")
        shared.set_up(con)
        shared.save(con, "a-random-browser-id", {"MAT 021A": [4, "Fall 2026"]})
        found = con.execute("SELECT * FROM shared_course_ratings")
        self.assertEqual([d[0] for d in found.description], ["browser", "course", "score", "term", "listed"])
        self.assertNotIn("a-random-browser-id", str(found.fetchall()))
        con.close()

    def test_the_table_refuses_a_wrong_rating(self):
        con = self.open("test")
        shared.set_up(con)
        with self.assertRaises(Exception):
            shared.save(con, "a-random-browser-id", {"MAT 021A": [6, "Fall 2026"]})
        con.close()
        self.assertEqual(self.rows(), [])

    def test_an_average_needs_five_students(self):
        self.add("MAT 021A", 5, 4, 4, 3)
        con = self.open("test")
        self.assertEqual(shared.averages(shared.everyone(con)), {})
        self.add("MAT 021A", 5, 4, 4, 3, 1)
        self.assertEqual(shared.averages(shared.everyone(con)), {"MAT 021A": (3.4, 5)})
        con.close()

    def test_a_table_from_before_keeps_its_ratings_unlisted(self):
        """Those students were told that others see only averages, so their ratings count there and nowhere else."""
        con = self.open("test")
        con.execute(shared.TABLE.replace("    listed BOOLEAN NOT NULL DEFAULT FALSE,\n", ""))
        for n in range(5):
            con.execute("INSERT INTO shared_course_ratings (browser, course, score, term) VALUES (%s, %s, %s, %s)", (f"b{n}", "MAT 021A", 4, "Fall 2025"))
        con.commit()
        shared.set_up(con)
        shared.set_up(con)
        rows = shared.everyone(con)
        self.assertEqual(rows, [("MAT 021A", "Fall 2025", 4, False, 5)])
        self.assertEqual((shared.averages(rows), shared.by_class(rows)), ({"MAT 021A": (4, 5)}, []))
        con.close()

    def test_everyone_never_says_which_ratings_go_together(self):
        self.add("MAT 021A", 5, 5)
        self.add("ECS 032A", 2)
        con = self.open("test")
        rows = shared.everyone(con)
        con.close()
        self.assertEqual(rows, [("ECS 032A", "Fall 2025", 2, True, 1), ("MAT 021A", "Fall 2025", 5, True, 2)])
        self.assertNotIn(shared._code("other-student-number-0"), str(rows))


class RulesTest(unittest.TestCase):
    def test_ratings_by_class(self):
        rows = [("ECS 032A", "Fall 2025", 2, True, 1), ("MAT 021A", "Fall 2025", 5, True, 2), ("MAT 021A", "Fall 2025", 1, False, 9),
                ("MAT 021A", "Spring 2026", 2, True, 1)]
        self.assertEqual(shared.by_class(rows), [
            dict(course="MAT 021A", count=3, average=4, ratings=[("Spring 2026", 2, 1), ("Fall 2025", 5, 2)]),
            dict(course="ECS 032A", count=1, average=2, ratings=[("Fall 2025", 2, 1)])])
        self.assertEqual(shared.by_class([]), [])

    def test_words(self):
        self.assertEqual([shared.label(n) for n in (1, 1.5, 2.49, 3.4, 4.5, 5)],
                         ["1.0 Very easy", "1.5 Easy", "2.5 Medium", "3.4 Medium", "4.5 Very hard", "5.0 Very hard"])

    def test_the_quarter_shared_is_a_finished_one(self):
        history = [dict(course="STA 035A", status="completed", grade="F", term="Fall 2026"),
                   dict(course="STA 035A", status="in_progress", grade=None, term="Winter 2027")]
        sent = shared.to_share(history, {"STA 035A": dict(score=5, on="2026-12-24")}, {"STA 035A"})
        self.assertEqual(sent, {"STA 035A": [5, "Fall 2026"]})

    def test_the_address_the_owner_pastes(self):
        neon = "postgresql://owner:abc@ep-x-pooler.us-west-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
        for pasted in (neon, f"  {neon}\n", f"psql '{neon}'", f'"{neon}"'):
            self.assertEqual(shared.address(pasted), neon)
        for wrong in ("", None, "neon.tech", "mysql://x"):
            self.assertEqual(shared.address(wrong), "")

    def test_the_connection_is_always_encrypted(self):
        with mock.patch("psycopg.connect") as opened:
            shared.connect("postgresql://a:b@db.example.com/x")
            self.assertEqual(opened.call_args.kwargs["sslmode"], "require")
            shared.connect("postgresql://a:b@db.example.com/x?sslmode=verify-full")
            self.assertEqual(opened.call_args.kwargs["sslmode"], "verify-full")
            shared.connect("postgresql://a:b@localhost/x")
            self.assertNotIn("sslmode", opened.call_args.kwargs)

    def test_only_finished_rated_catalog_classes_are_shared(self):
        row = lambda course, **more: dict(dict(course=course, status="completed", grade="A", term="Fall 2026"), **more)  # noqa: E731
        history = [row("MAT 021A"), row("ECS 032A", grade="W"), row("SOC 001", grade=None, status="in_progress"), row("MY OWN CLASS"),
                   row("STA 035A", term=None), row("CHE 002A")]
        ratings = {h["course"]: course_ratings.note(4) for h in history if h["course"] != "CHE 002A"}
        known = {"MAT 021A", "ECS 032A", "SOC 001", "STA 035A", "CHE 002A"}
        self.assertEqual(shared.to_share(history, ratings, known), {"MAT 021A": [4, "Fall 2026"]})

    def test_what_the_browser_kept_is_checked(self):
        good = dict(id="a-random-browser-id", on=True, sent={"MAT 021A": [4, "Fall 2026"]}, open=True, listed=True)
        self.assertEqual(shared.read(good), good)
        before = {k: good[k] for k in ("id", "on", "sent")}  # Kept by a browser before ratings were listed.
        self.assertEqual(shared.read(before), {**good, "open": False, "listed": False})
        self.assertFalse(shared.read({**good, "open": "yes"})["open"])
        for bad in (None, [], "x", {}, {**good, "id": "short"}, {**good, "id": "has spaces in it, which is wrong"}, {**good, "id": 5},
                    {**good, "on": 1}, {**good, "sent": []}, {**good, "sent": {"MAT 021A": 4}}, {**good, "sent": {"MAT 021A": [9, "Fall 2026"]}},
                    {**good, "sent": {"MAT 021A": [4, None]}}, {**good, "sent": {f"T {n}": [4, "Fall 2026"] for n in range(shared.MOST + 1)}}):
            self.assertIsNone(shared.read(bad), bad)


class AppCase(Table):
    def start(self, history=("MAT 021A", "ECS 032A"), kept=True):
        """The app for a student with their own classes, in a browser that can remember things."""
        self.at = AppTest.from_file(APP, default_timeout=120).run()
        ss = self.at.session_state
        ss["restored"], ss["share_kept"] = True, kept
        ss["profile"] = {**ss["profile"], "ready": True}
        ss["plan"] = {**ss["plan"], "history": [dict(course=c, status="completed", grade="A", term="Spring 2026") for c in history]}
        self.go("ratings")
        return self.at

    def go(self, page):
        self.at.switch_page(f"app_pages/{page}.py").run()
        self.assertFalse(self.at.exception)

    def rate(self, code, score):
        next(g for g in self.at.button_group if g.key == f"w_rate_{code}").set_value(score).run()
        self.assertFalse(self.at.exception)

    def toggle(self):
        return next((t for t in self.at.toggle if t.key == "w_share"), None)

    def share(self, on=True):
        self.toggle().set_value(on).run()
        self.assertFalse(self.at.exception)

    def press(self, label):
        next(b for b in self.at.button if b.label == label).click().run()
        self.assertFalse(self.at.exception)

    def said(self):
        return "\n".join(x.value for kind in (self.at.markdown, self.at.caption, self.at.warning) for x in kind)


class SharingTest(AppCase):
    def test_nothing_is_sent_until_the_student_turns_it_on(self):
        self.start()
        self.rate("MAT 021A", 4)
        self.assertFalse(self.toggle().value)
        self.assertEqual(self.rows(), [])
        self.assertIsNone(self.at.session_state["share"]["id"])
        self.assertIn("Nobody else sees them.", self.said())
        self.share()
        self.assertEqual(self.rows(), [("MAT 021A", 4, "Spring 2026")])
        self.assertIn("You're sharing 1 rating, without your name.", self.said())
        self.assertIn("Only the ratings you share are stored in our database.", self.said())

    def test_change_clear_and_stop(self):
        self.start()
        self.share()
        self.rate("MAT 021A", 4)
        self.rate("ECS 032A", 2)
        self.rate("MAT 021A", 5)
        self.assertEqual(self.rows(), [("ECS 032A", 2, "Spring 2026"), ("MAT 021A", 5, "Spring 2026")])
        self.assertEqual(len({r[0] for r in self.table()}), 1)
        next(b for b in self.at.button if b.key == "rate_clear_ECS 032A").click().run()
        self.assertEqual(self.rows(), [("MAT 021A", 5, "Spring 2026")])
        self.share(False)
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.at.session_state["share"], dict(id=None, **sharing.NOTHING))
        self.assertEqual(self.at.session_state["week"]["course_ratings"]["MAT 021A"]["score"], 5)  # The student's own stays.

    def test_the_saved_file_never_has_the_id(self):
        self.start()
        self.share()
        self.rate("MAT 021A", 4)
        ident = self.at.session_state["share"]["id"]
        self.assertGreaterEqual(len(ident), 20)
        ss = self.at.session_state
        saved = json.dumps([ss["profile"], ss["plan"], ss["week"], ss["meta"], ss["due"], ss["ge_likes"], ss["before"]])
        self.assertNotIn(ident, saved)
        self.assertNotIn("share", state.snapshot.__code__.co_consts)

    def test_an_unchanged_page_leaves_the_database_alone(self):
        self.start()
        self.share()
        self.rate("MAT 021A", 4)
        sharing.averages()
        before = len(self.opened)
        self.go("lookup")
        self.go("ratings")
        self.assertEqual(len(self.opened), before)

    def test_start_over_takes_shared_ratings_back(self):
        self.start()
        self.share()
        self.rate("MAT 021A", 4)
        next(b for b in self.at.button if b.key == "start_over_menu").click().run()
        self.assertIn("It also deletes the ratings you shared with other students.", self.said())
        self.press("Yes, start over")
        self.assertEqual(self.rows(), [])

    def test_the_sample_student_is_never_shared(self):
        self.start()
        self.share()
        self.rate("MAT 021A", 4)
        self.press("Try a sample student")
        self.press("Show the sample")
        self.go("ratings")
        self.assertIn("these ratings are never shared", self.said())
        self.rate("SOC 001", 1)
        self.assertEqual(self.rows(), [("MAT 021A", 4, "Spring 2026")])  # Still only the student's own.
        self.share(False)
        self.assertEqual(self.rows(), [])
        self.assertTrue(self.toggle().disabled)

    def test_an_old_sample_plan_is_still_the_sample(self):
        self.start()
        self.at.session_state["plan"] = {**self.at.session_state["plan"], "history": list(state.SAMPLE_HISTORY)}
        self.go("ratings")
        self.assertTrue(self.toggle().disabled)

    def test_a_browser_that_cannot_remember_cannot_share(self):
        self.start(kept=False)
        self.assertTrue(self.toggle().disabled)
        self.assertIn("Sharing is off here.", self.said())

    def test_a_lost_plan_does_not_delete_shared_ratings(self):
        self.start()
        self.share()
        self.rate("MAT 021A", 4)
        self.at.session_state["plan"] = state.empty_plan()
        self.at.session_state["week"] = {**self.at.session_state["week"], "course_ratings": {}}
        self.go("ratings")
        self.assertEqual(self.rows(), [("MAT 021A", 4, "Spring 2026")])
        self.share(False)  # The switch is still there to take them back.
        self.assertEqual(self.rows(), [])

    def test_one_browser_cannot_send_too_fast_but_can_always_stop(self):
        self.start()
        with mock.patch.object(sharing, "LIMIT", 2):
            self.share()
            for score in (1, 2, 3):
                self.rate("MAT 021A", score)
            self.assertEqual(self.rows(), [("MAT 021A", 2, "Spring 2026")])
            self.assertIn(sharing.SLOW, self.said())
            self.share(False)
            self.assertEqual(self.rows(), [])


class EveryoneTest(AppCase):
    """The page with everyone's ratings."""

    def everyone(self):
        """The page as a visitor with nothing set up sees it."""
        self.at = AppTest.from_file(APP, default_timeout=120).run()
        self.go("everyone")

    def lists(self):
        """[each list on the page: [the words of each class]]."""
        found = [h.proto.body for h in self.at.get("html") if 'class="rated"' in h.proto.body]
        return [[re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c)).strip() for c in body.split('<p class="rated-name">')[1:]] for body in found]

    def heads(self):
        """The page's own headings, without the one inside the bell."""
        return [h.value for h in self.at.header if h.value != "Save your plan and get reminders"]

    def test_every_rating_shows_from_the_first_one(self):
        self.add("MAT 021A", 4)
        self.add("ECS 032A", 2, 2, 5)
        self.everyone()
        self.assertIn("**4 ratings** of 2 classes, from students who use this app.", self.said())
        self.assertEqual(self.lists(), [["ECS 032A Introduction to Programming Average 3.0 Medium · 3 ratings 5 Very hard Fall 2025 2 Easy Fall 2025 × 2",
                                         "MAT 021A Calculus 1 rating 4 Hard Fall 2025"]])
        self.assertIn("so there are no names", self.said())

    def test_a_new_rating_shows_right_away_to_everyone(self):
        self.everyone()
        self.assertIn("No ratings here yet.", self.at.info[0].value)
        visitor, drawn = self.at, sharing.stamp()
        self.start()
        self.share()
        self.rate("MAT 021A", 4)
        self.assertNotEqual(sharing.stamp(), drawn)  # What makes an open page draw itself again.
        opened = len(self.opened)
        self.at = visitor.run()
        self.assertFalse(self.at.exception)
        self.assertEqual(self.heads(), ["Just in", "Every class"])
        self.assertEqual(self.lists()[0], ["MAT 021A Calculus 4 Hard Spring 2026"])
        self.assertEqual([t.value for t in self.at.toast], ["New: **MAT 021A** is 4 Hard."])
        self.at.run()
        self.assertFalse(self.at.toast)  # Said once.
        self.assertEqual(len(self.opened), opened)  # Looking doesn't wake the database.

    def test_a_changed_or_deleted_rating_goes_away(self):
        self.goes_away()

    def test_it_goes_away_when_someone_else_said_the_same(self):
        self.add("MAT 021A", 2, term="Spring 2026")
        same = ["MAT 021A Calculus 1 rating 2 Easy Spring 2026"]
        self.goes_away(["MAT 021A Calculus Average 2.0 Easy · 2 ratings 2 Easy Spring 2026 × 2"], [same], ["Every class"])

    def goes_away(self, listed=("MAT 021A Calculus 1 rating 2 Easy Spring 2026",), after=(), heads=()):
        self.everyone()
        visitor = self.at
        student = self.start()
        self.share()
        self.rate("MAT 021A", 4)
        visitor.run()
        self.rate("MAT 021A", 2)
        self.at = visitor.run()
        self.assertEqual(self.lists(), [["MAT 021A Calculus 2 Easy Spring 2026"], list(listed)])
        self.at = student
        self.share(False)
        self.at = visitor.run()
        self.assertEqual((self.lists(), self.heads()), (list(after), list(heads)))

    def test_order_and_search(self):
        self.add("MAT 021A", 5, 4)
        self.add("ECS 032A", 1)
        self.add("STA 035A", 3)
        self.everyone()
        self.assertNotIn("w_all_query", [t.key for t in self.at.text_input])  # Three classes need no search.
        for course in ("ART 010", "MUS 010", "PHI 001"):
            self.add(course, 3)
        sharing.BOX.clear()
        self.at.run()
        codes = lambda: [c for c in (" ".join(c.split()[:2]) for c in self.lists()[-1]) if c[:3] in ("MAT", "ECS", "STA")]  # noqa: E731
        self.assertEqual(codes(), ["MAT 021A", "ECS 032A", "STA 035A"])
        order = lambda name: self.at.selectbox(key="w_all_order").set_value(name).run()  # noqa: E731
        order("Easiest")
        self.assertEqual(codes(), ["ECS 032A", "STA 035A", "MAT 021A"])
        order("Hardest")
        self.assertEqual(codes(), ["MAT 021A", "STA 035A", "ECS 032A"])
        self.at.text_input(key="w_all_query").set_value("sta 35a").run()
        self.assertEqual(codes(), ["STA 035A"])
        self.at.text_input(key="w_all_query").set_value("calculus").run()
        self.assertEqual(codes(), ["MAT 021A"])
        self.at.text_input(key="w_all_query").set_value("wine").run()
        self.assertIn("Nobody has rated a class like that yet.", self.said())

    def test_long_lists_fold(self):
        some = [c for c in CATALOG["courses"]][:23]
        for n, course in enumerate(some):
            self.add(course, 3)
        for year in range(2010, 2024):
            con = self.open("test")
            shared.save(con, f"student-from-{year}-x", {some[0]: [3, f"Fall {year}"]}, True)
            con.close()
        self.everyone()
        self.assertEqual(len(self.lists()[0]), 20)
        self.assertIn("Show 3 more", self.lists()[0][0])  # 15 ratings under one class.
        self.press("Show 3 more")
        self.assertEqual(len(self.lists()[0]), 23)

    def test_ratings_from_before_wait_for_the_student(self):
        self.start()
        self.share()
        self.at.session_state["share"] = {k: v for k, v in self.at.session_state["share"].items() if k in ("id", "on", "sent")}  # An old tab.
        self.rate("MAT 021A", 4)
        self.assertIn("Other students see only the average", self.said())
        student = self.at
        self.everyone()
        self.assertEqual(self.lists(), [])
        self.assertIn("1 older rating isn't listed", self.said())
        self.at = student
        self.press("List my ratings too")
        self.assertIn("Other students see each rating you share, but not your name.", self.said())
        self.assertNotIn("share_open", [b.key for b in self.at.button])
        self.everyone()
        self.assertEqual(self.lists(), [["MAT 021A Calculus 1 rating 4 Hard Spring 2026"]])
        self.assertNotIn("older rating", self.said())

    def test_listing_that_fails_is_tried_again_and_can_still_be_taken_back(self):
        self.start()
        self.share()
        self.at.session_state["share"] = {**self.at.session_state["share"], "open": False}
        self.rate("MAT 021A", 4)
        self.down = True
        self.press("List my ratings too")
        self.assertIn(sharing.DOWN, self.said())
        self.down, sharing.BOX.down_until = False, 0
        self.go("ratings")
        self.assertTrue(self.table()[0][-1])
        self.share(False)
        self.assertEqual(self.rows(), [])

    def test_the_switch_says_it_first(self):
        self.start()
        self.assertIn("everyone can see each rating on **Everyone's ratings**", self.said())
        self.assertIn("See everyone's ratings", [p.proto.label for p in self.at.get("page_link")])

    def test_while_the_database_is_down(self):
        self.down = True
        self.everyone()
        self.at.run()
        self.assertIn("This page tries again by itself.", self.at.warning[0].value)
        self.down = False
        sharing.BOX.down_until = 0
        self.add("MAT 021A", 4)
        self.at.run()
        self.assertEqual(len(self.lists()[0]), 1)
        self.assertEqual(self.heads(), ["Every class"])  # Not "Just in": they were there before.

    def test_look_up_links_to_a_class(self):
        self.add("ECS 032A", 1, 1)
        self.start()
        self.go("lookup")
        next(t for t in self.at.text_input if t.key == "w_lookup_class_query").set_value("ECS 32A").run()
        self.assertIn("See all 2 ratings so far", [p.proto.label for p in self.at.get("page_link")])
        self.add("MAT 021A", 3)
        sharing.BOX.clear()
        self.at.query_params["class"] = "ECS 032A"
        self.go("everyone")
        self.assertEqual([c[:8] for c in self.lists()[0]], ["ECS 032A"])

    def test_without_a_database_there_is_no_page(self):
        with mock.patch.dict(os.environ, {sharing.NAME: ""}):
            self.start()
            self.assertNotIn("See everyone's ratings", [p.proto.label for p in self.at.get("page_link")])
        self.assertEqual(self.opened, [])


class StampTest(Table):
    def test_a_slow_read_never_replaces_something_newer(self):
        old, new = [("MAT 021A", "Fall 2025", 4, True, 1)], [("MAT 021A", "Fall 2025", 5, True, 1)]
        started = sharing.BOX.version
        sharing.BOX.keep(new)
        sharing.BOX.keep(old, started)
        self.assertEqual(sharing.BOX.rows, new)
        version = sharing.BOX.version
        sharing.BOX.keep(list(new), version)
        self.assertEqual(sharing.BOX.version, version)  # Nothing new, so open pages stay as they are.


class DownTest(AppCase):
    def test_a_database_that_is_down_changes_nothing_else(self):
        self.down = True
        self.start()
        self.share()
        self.rate("MAT 021A", 4)
        self.assertIn(sharing.DOWN, self.said())
        self.assertEqual(self.at.session_state["week"]["course_ratings"]["MAT 021A"]["score"], 4)
        tries = len(self.opened)
        self.go("lookup")
        self.assertEqual(len(self.opened), tries)  # Not asked again on every page.
        self.down = False
        sharing.BOX.down_until = 0
        self.go("ratings")
        self.assertEqual(self.rows(), [("MAT 021A", 4, "Spring 2026")])
        self.assertNotIn(sharing.DOWN, self.said())

    def test_stopping_while_it_is_down_finishes_later(self):
        self.start()
        self.share()
        self.rate("MAT 021A", 4)
        self.down = True
        self.share(False)
        self.assertIn(sharing.DOWN, self.said())
        self.assertTrue(self.at.session_state["share"]["id"])  # Still needed, to delete them later.
        self.down = False
        sharing.BOX.down_until = 0
        self.go("home")
        self.assertEqual(self.rows(), [])
        self.assertIsNone(self.at.session_state["share"]["id"])

    def test_with_no_database_the_page_is_as_before(self):
        with mock.patch.dict(os.environ, {sharing.NAME: ""}):
            self.start()
            self.assertIsNone(self.toggle())
            self.rate("MAT 021A", 4)
            self.assertIn("Your ratings are saved only with your plan. Nobody else sees them.", self.said())
            self.go("lookup")
            next(t for t in self.at.text_input if t.key == "w_lookup_class_query").set_value("MAT 21A").run()
            self.assertNotIn("students say", self.said())
        self.assertEqual(self.opened, [])


class ShownTest(AppCase):
    def test_look_up_and_course_ratings(self):
        self.add("MAT 021A", 5, 4, 4, 3, 1)
        self.add("ECS 032A", 1, 1, 1, 1)
        self.start()
        self.assertIn("Students say 3.4 Medium (5 ratings)", self.said())
        self.assertIn("not from UC Davis", self.said())
        self.assertNotIn("1.0", self.said())
        self.go("lookup")
        box = next(t for t in self.at.text_input if t.key == "w_lookup_class_query")
        box.set_value("MAT 21A").run()
        self.assertIn("How hard students say it is: **3.4 Medium (5 ratings)**", self.said())
        next(t for t in self.at.text_input if t.key == "w_lookup_class_query").set_value("ECS 32A").run()
        self.assertIn("**Not enough ratings yet**", self.said())


class EasiestTest(unittest.TestCase):
    """Easiest first, with made-up averages. No database needed."""

    @classmethod
    def setUpClass(cls):
        empty = {**state.empty_plan(), "history": list(state.SAMPLE_HISTORY)}
        cls.route = engine.make_routes(empty, SAMPLE)["routes"][0]
        cls.plan = planned(empty, cls.route)
        cls.spots = [(t, c) for t, q in cls.plan["quarters"].items() for c in q if c in cls.route["slots"]]

    def say(self, **averages):
        """MUS_010=1.4 -> what the app knows when 5 students rated it."""
        known = {c.replace("_", " "): (a, 5) for c, a in averages.items()}
        patch = mock.patch.object(sharing, "averages", lambda: known)
        patch.start()
        self.addCleanup(patch.stop)
        return {c: a for c, (a, _) in known.items()}

    def test_the_order(self):
        rated = self.say(A=4.5, B=1.2, C=3.0, D=2.9)
        self.assertEqual(sorted("ABCDE", key=lambda c: shared.ease(rated, c)), ["B", "D", "E", "C", "A"])
        self.assertEqual(shared.easy(rated), ["B", "D"])

    def test_likes_with_easiest(self):
        alone = {**ge_likes.DEFAULT, "easiest": True}
        self.assertIsNone(ge_likes.check(alone))
        self.assertIsInstance(ge_likes.check({"easiest": "yes"}), str)
        self.assertFalse(ge_likes.active(alone))  # Nothing is rated yet, so there's nothing to look for.
        pool = ge_likes.pool(CATALOG, state.empty_plan(), alone)
        good, best, hard = pool[0], pool[9], pool[5]
        rated = {good: 2.0, best: 1.4, hard: 4.0, "MAT 021A": 1.0}  # MAT 021A has prerequisites, so it isn't in the list.
        self.assertTrue(ge_likes.active(alone, rated))
        self.assertEqual(list(ge_likes.chosen(CATALOG, alone, pool, rated)), [best, good])
        music = {**alone, "topics": ["music"]}
        plain = list(ge_likes.chosen(CATALOG, {**music, "easiest": False}, pool, rated))
        last = plain[-1]
        found = list(ge_likes.chosen(CATALOG, music, pool, {last: 1.5, plain[0]: 4.5}))
        self.assertEqual((found[0], found[-1], set(found)), (last, plain[0], set(plain)))

    def test_pick_ges_lists_the_easiest_first(self):
        evaluation = engine.evaluate(self.plan, SAMPLE)
        rated = {"RST 001": 1.3, "ART 010": 2.2}
        find = lambda **more: [o["course"] for o in ge_picker.options(CATALOG, self.plan, evaluation, "AH", "Fall 2027", limit=None, **more)[  # noqa: E731
            "options"]]
        plain, easiest = find(), find(rated=rated)
        there = [c for c in ("RST 001", "ART 010") if c in plain]
        self.assertTrue(there)
        self.assertEqual(easiest[:len(there)], there)
        self.assertEqual([c for c in plain if c not in there], easiest[len(there):])

    def test_trading_for_easy_classes_loses_nothing(self):
        rated = self.say(**{c.replace(" ", "_"): 1.5 for c in ge_likes.matches(CATALOG, "food")[:30] if c in breadth.COURSES})
        self.assertTrue(rated)
        liked = {**ge_likes.DEFAULT, "easiest": True}
        quarters, traded, _ = likes.trades(self.plan, SAMPLE, self.spots, liked)
        self.assertTrue(traded)
        self.assertLessEqual(set(traded.values()), set(rated))
        new = {**self.plan, "quarters": quarters}
        done = progress.finish(new, SAMPLE, engine.evaluate(new, SAMPLE))
        self.assertEqual((done["complete"], done["last"], done["on_time"]), (True, "Spring 2030", True))
        off = likes.trades(self.plan, SAMPLE, self.spots, ge_likes.DEFAULT)
        self.assertEqual(off, (self.plan["quarters"], {}, {}))

    def test_replace_puts_easy_classes_first_only_when_asked(self):
        old = self.spots[0][1]
        plain = [r["course"] for r in likes.options(self.plan, SAMPLE, old, "", ge_likes.DEFAULT)[0]]
        easy = plain[-1]
        self.say(**{easy.replace(" ", "_"): 1.1, plain[0].replace(" ", "_"): 4.8})
        self.assertEqual([r["course"] for r in likes.options(self.plan, SAMPLE, old, "", ge_likes.DEFAULT)[0]], plain)
        found = [r["course"] for r in likes.options(self.plan, SAMPLE, old, "", {**ge_likes.DEFAULT, "easiest": True})[0]]
        self.assertEqual(found[0], easy)
        self.assertNotEqual(found[1], plain[0])


class GePagesTest(AppCase):
    def sample(self, page="ge"):
        self.at = AppTest.from_file(APP, default_timeout=120).run()
        self.press("Try a sample student")
        self.go(page)

    def found(self):
        """The classes in Find a class: [their words]."""
        return [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h.proto.body)).strip() for h in self.at.get("html") if "Can replace" in h.proto.body]

    def like_toggle(self):
        return next((t for t in self.at.toggle if t.key == "w_like_easiest"), None)

    def test_with_no_database_nothing_shows(self):
        with mock.patch.dict(os.environ, {sharing.NAME: ""}):
            self.sample()
            self.assertIsNone(self.like_toggle())
            self.assertTrue(self.found())
            self.assertNotIn("students say", " ".join(self.found()))

    def test_before_enough_ratings(self):
        self.add("MUS 010", 1, 1, 1, 1)
        self.sample()
        self.assertTrue(self.like_toggle().disabled)
        self.assertNotIn("students say", " ".join(self.found()))
        self.assertNotIn("w_ge_easiest", [t.key for t in self.at.toggle])

    def test_the_rating_the_order_and_the_like(self):
        self.sample()
        row = " ".join(self.found()[2].split()[:2])
        sharing.BOX.clear()
        self.add(row, 1, 1, 2, 1, 1)
        self.go("ge")
        self.assertIn("students say 1.2 Very easy (5 ratings)", self.found()[2])
        self.assertNotIn("students say", self.found()[0])
        self.assertIn("not from UC Davis", self.said())
        next(t for t in self.at.toggle if t.key == "w_ge_easiest").set_value(True).run()
        self.assertTrue(self.found()[0].startswith(row))
        self.assertFalse(self.like_toggle().disabled)
        self.like_toggle().set_value(True).run()
        self.assertFalse(self.at.exception)
        self.assertTrue(self.at.session_state["ge_likes"]["easiest"])
        self.press("Use what I like")
        self.assertFalse(self.at.exception)


if __name__ == "__main__":
    unittest.main()
