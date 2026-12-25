"""Pick GEs: which classes can be swapped, swaps that never open a gap, and the page itself."""
import json
import os
import random
import re
import unittest
from html import unescape
from pathlib import Path
from unittest import mock

import streamlit as st
from streamlit.testing.v1 import AppTest

from backend import ge_likes, majors, minors
from planner_app import engine, ge_change, likes, progress, state, words
from planner_app.engine import CATALOG

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
MAJORS = [*majors.REVIEWED, "neurobiology-bs", "managerial-economics-bs"]
FOUR = {"AAS 010": "AMS 059", "ASA 001": "ART 024", "HIS 017A": "DRA 055", "NAS 010": "AHI 001A"}  # Music, film, drama and art.
NEEDED = "Needs to also cover Writing Experience and American History & Institutions."


def facts(plan, profile):
    """What's open, straight from the plan check: rules, classes before one they need, units short, and the finish."""
    evaluation = engine.evaluate(plan, profile)
    done = progress.finish(plan, profile, evaluation)
    return ({r["id"] for r in evaluation["requirements"] if r["status"] == "remaining"},
            {(c["course"], c["term"]) for c in progress.problems(evaluation)}, max(0, evaluation["ledger"]["remaining"]), done["complete"], done["last"])


class Rules(unittest.TestCase):
    """The page's own code (ge_change), without drawing the page."""

    def setUp(self):
        st.session_state.clear()
        self.addCleanup(st.session_state.clear)
        state.init()
        self.random = random.Random(6)

    def plan_for(self, major, minor=None):
        self.assertIsNone(state.set_profile(major=major, minor=minor, ready=True, graduation="Spring 2030", load=16, decided=True))
        found = engine.make_routes(state.plan(), state.profile())
        self.assertIsNone(state.use_plan(found["routes"][0], found["start"]))

    def planned(self):
        return [c for q in state.plan()["quarters"].values() for c in q]

    def assert_nothing_opened(self, before, what):
        after = facts(state.plan(), state.profile())
        self.assertLessEqual(after[0], before[0], what)
        self.assertLessEqual(after[1], before[1], what)
        self.assertLessEqual(after[2], before[2], what)
        self.assertEqual(after[3:], before[3:], what)


EVERY = [c for c, row in CATALOG["courses"].items() if (row.get("units") or 0) >= 2 and row.get("undergraduate") is not False]


class TwentySwaps(Rules):
    """20 swaps in a plan for each major. Any class in the catalog can be tried; only ones that open nothing are saved."""

    def twenty(self, minor):
        for major in MAJORS:
            if minor and minors.blocked(CATALOG, minor, major):
                continue
            with self.subTest(major=major, minor=minor):
                state.reset()
                self.plan_for(major, minor)
                before, swaps = facts(state.plan(), state.profile()), 0
                for _ in range(200):
                    ge, free, _ = ge_change.classes(state.plan(), state.profile())
                    # A few new classes for each look at the plan, so the test stays quick.
                    for new in self.random.sample(EVERY, 20):
                        rows = [r for r in ge + free if state.planned_term(r["course"]) == r["term"]]
                        places = [] if new in self.planned() else ge_change.places(state.plan(), state.profile(), new,
                                                                                    self.random.sample(rows, min(4, len(rows))))
                        if places and swaps < 20:
                            old = self.random.choice(places)["course"]
                            self.assertIsNone(ge_change.save(old, new), (old, new))
                            self.assertNotIn(old, self.planned())
                            self.assert_nothing_opened(before, (old, new))
                            swaps += 1
                    if swaps == 20:
                        break
                self.assertEqual(swaps, 20)

    def test_with_no_minor(self):
        self.twenty(None)

    def test_with_the_mathematics_minor(self):
        self.twenty("mathematics")

    def test_with_the_business_minor(self):
        self.twenty("business")

    def test_with_the_economics_minor(self):
        self.twenty("economics")


class TagTest(Rules):
    def try_ten(self):
        """Every class tagged Swap for anything, with 10 classes in its place: big enough, with prerequisites met."""
        plan, profile = state.plan(), state.profile()
        ge, free, _ = ge_change.classes(plan, profile)
        rows = [r for r in ge + free if r["tag"] == ge_change.ANYTHING]
        earned = {e["course"]: e["units"] for e in engine.evaluate(plan, profile)["ledger"]["entries"] if e.get("course")}
        for row in rows:
            tried = 0
            for new in self.random.sample(EVERY, len(EVERY)):
                if tried == 10:
                    break
                if words.units(new) < row["least"] or new in self.planned():
                    continue
                evaluation = engine.evaluate(likes.swapped(plan, row["course"], new), profile)
                # Big enough means units that count: a class that repeats one the student has earns fewer, or takes that one's units.
                credit = {e["course"]: e["units"] for e in evaluation["ledger"]["entries"] if e.get("course")}
                lost = any(units > credit.get(c, 0) for c, units in earned.items() if c != row["course"])
                if credit.get(new, 0) < row["least"] or lost or any(c["course"] == new for c in progress.problems(evaluation)):
                    continue
                self.assertEqual(likes.check(plan, profile, row["course"], new)["problems"], [], (row["course"], new))
                tried += 1
            self.assertEqual(tried, 10, row["course"])
        return len(rows)

    def test_swap_for_anything_is_true_in_the_sample_plan(self):
        state.load_sample()
        self.assertEqual(self.try_ten(), 14)

    def test_swap_for_anything_is_true_for_every_major(self):
        tagged = 0
        for major in MAJORS:
            with self.subTest(major):
                state.reset()
                self.plan_for(major)
                tagged += self.try_ten()
        self.assertGreater(tagged, 10)

    def test_the_sample_plan(self):
        state.load_sample()
        ge, free, fixed = ge_change.classes(state.plan(), state.profile())
        self.assertEqual((len(ge), len(free)), (9, 5))
        self.assertEqual({(r["tag"], r["least"]) for r in ge + free}, {(ge_change.ANYTHING, 3)})
        self.assertEqual(ge_change.rule(ge[0]), "Any class with at least 3 units works.")
        why = {r["course"]: r["why"] for r in fixed}
        self.assertEqual(why["STA 035B"], "For your major and Visual Literacy.")
        self.assertIn("For English Composition.", why["UWP 001"])
        self.assertFalse(set(why) & {r["course"] for r in ge + free})

    def test_tags_and_sizes_change_as_you_swap(self):
        state.load_sample()
        ge_change.classes(state.plan(), state.profile())  # The page shows the lists before anything can change.
        for old, new in FOUR.items():
            self.assertIsNone(ge_change.save(old, new))
        rows = {r["course"]: r for r in ge_change.classes(state.plan(), state.profile())[0]}
        self.assertEqual((rows["CHI 010"]["tag"], ge_change.rule(rows["CHI 010"])), (ge_change.SIMILAR, NEEDED))
        self.assertEqual(rows["AMS 059"]["tag"], ge_change.YOURS)
        self.assertEqual(len(rows), 9)
        self.assertIsNone(ge_change.save("EDU 119", "VEN 003"))  # The 1 unit to spare.
        rows = ge_change.classes(state.plan(), state.profile())[0]
        self.assertEqual({r["least"] for r in rows if r["units"] == 4}, {4})
        self.assertEqual({r["least"] for r in rows if r["units"] == 3}, {3})
        self.assertIn("1 unit short of 180", ge_change.save("EDU 100", "ENG 008"))

    def test_a_locked_class_never_changes(self):
        state.load_sample()
        state.set_lock("CHI 010", True)
        row = next(r for r in ge_change.classes(state.plan(), state.profile())[0] if r["course"] == "CHI 010")
        self.assertEqual((row["tag"], ge_change.can_remove(row)), (ge_change.LOCKED, False))
        self.assertEqual(ge_change.save("CHI 010", "MUS 010"), "You locked CHI 010. Unlock it first.")
        self.assertNotIn("CHI 010", [r["course"] for r in ge_change.places(state.plan(), state.profile(), "MUS 010", [row])])

    def test_a_class_stays_in_its_list(self):
        state.load_sample()
        first = [[r["course"] for r in rows] for rows in ge_change.classes(state.plan(), state.profile())[:2]]
        for old, new in FOUR.items():
            ge_change.save(old, new)
        ge, free, _ = ge_change.classes(state.plan(), state.profile())
        self.assertTrue(any(r["fills"] for r in free))  # One fills a GE now, and it's still where it was.
        self.assertEqual([r["course"] for r in ge], [FOUR.get(c, c) for c in first[0]])
        self.assertEqual([r["course"] for r in free], first[1])
        self.assertIsNone(ge_change.save("EDU 100", "MAT 111"))  # No GE label, and it counts for the minor now.
        self.assertIn("MAT 111", [r["course"] for r in ge_change.classes(state.plan(), state.profile())[0]])

    def test_a_class_another_one_needs_cannot_be_swapped(self):
        state.load_sample()
        plan = likes.swapped(likes.swapped(state.plan(), "EDU 100", "MUS 003A"), "EDU 120", "MUS 003B")
        self.assertIsNone(state.set_plan(plan))
        row = next((r for r in ge_change.classes(plan, state.profile())[2] if r["course"] == "MUS 003A"), None)
        self.assertEqual(row and row["why"], "MUS\u00a0003B needs it first.")
        # On Graduation plan the list and the warning use the same rule.
        self.assertTrue(likes.check(plan, state.profile(), "MUS 003A", "MUS 010")["problems"])
        self.assertNotIn("MUS 010", [o["course"] for o in likes.options(plan, state.profile(), "MUS 003A", "MUS 10", state.ge_likes(),
                                                                        only=True)[0]])

    def test_a_class_that_repeats_credit_says_so(self):
        state.load_sample()
        said = " ".join(likes.check(state.plan(), state.profile(), "NAS 010", "MAT 067")["problems"])
        self.assertIn("MAT 067 doesn't get all its units.", said)
        self.assertIn("MAT 022A", said)

    def test_a_good_place_comes_first(self):
        state.load_sample()
        ge, free, _ = ge_change.classes(state.plan(), state.profile())
        self.assertEqual([r["course"] for r in ge_change.places(state.plan(), state.profile(), "MUS 010", ge + free)][0], "AAS 010")
        five = next(c for c in ge_likes.pool(CATALOG, state.plan(), {}) if words.units(c) == 5)
        places = ge_change.places(state.plan(), state.profile(), five, ge + free)
        self.assertEqual(len(places), 14)
        ge_change.save("AAS 010", "MUS 010")  # The student's own pick isn't the first one offered anymore.
        ge, free, _ = ge_change.classes(state.plan(), state.profile())
        self.assertEqual([r["course"] for r in ge_change.places(state.plan(), state.profile(), "MUS 011", ge + free)][-1], "MUS 010")

    def test_adding_only_where_there_is_room(self):
        state.load_sample()
        self.assertEqual(ge_change.rooms(state.plan(), state.profile(), "MUS 010"), ["Spring 2030"])
        self.assertIsNone(ge_change.save(extra=("MUS 010", "Spring 2030")))
        self.assertEqual(state.planned_term("MUS 010"), "Spring 2030")
        self.assertIn("so we didn't save it", ge_change.save(extra=("MUS 011", "Fall 2030")))  # A later finish.


class UndoTest(Rules):
    def test_every_kind_of_change_can_be_undone(self):
        state.load_sample()
        term = state.planned_term("EDU 185")
        self.assertTrue(term)
        for args, change in ((("CHI 010", "MUS 010"), ["swap", "CHI 010", "MUS 010"]), ((None, None, ("MUS 010", "Spring 2030")), ["add", "MUS 010"])):
            before = json.dumps(state.plan(), sort_keys=True)
            self.assertIsNone(ge_change.save(*args))
            self.assertEqual(st.session_state.before["change"], change)
            self.assertIsNone(state.undo_switch())
            self.assertEqual((json.dumps(state.plan(), sort_keys=True), st.session_state.before), (before, None))
        ge_change.save(extra=("MUS 010", "Spring 2030"))
        self.assertIsNone(ge_change.save("EDU 185"))  # There are units to spare now.
        self.assertIsNone(state.undo_switch())
        self.assertEqual(state.planned_term("EDU 185"), term)

    def test_a_major_switch_can_still_be_undone_after_a_swap(self):
        state.load_sample()
        self.assertIsNone(state.switch_major("statistics-bs"))
        term = state.planned_term("ASA 001")
        self.assertTrue(term)
        for old, new in list(FOUR.items())[:2]:
            self.assertIsNone(state.with_undo(["swap", old, new], state.replace_ge, old, new))
        text = state.export_text()
        self.assertIsNone(state.import_text(text))  # It's saved with the plan too.
        self.assertEqual(st.session_state.before["change"], ["swap", "ASA 001", "ART 024"])
        self.assertIsNone(state.undo_switch())
        self.assertEqual((state.planned_term("ASA 001"), state.profile()["major"]), (term, "statistics-bs"))
        self.assertIsNone(state.undo_switch())
        self.assertEqual((state.profile()["major"], st.session_state.before), ("data-science-bs", None))

    def test_a_damaged_undo_still_opens(self):
        state.load_sample()
        ge_change.save("CHI 010", "MUS 010")
        saved = json.loads(state.export_text())
        for bad in ("swap", ["swap"], ["<b>", "CHI 010"], ["swap", "NOPE 1"], ["swap", 3], None):
            with self.subTest(bad):
                self.assertIsNone(state.import_text(json.dumps({**saved, "before": {**saved["before"], "change": bad}})))
                self.assertNotIn("change", st.session_state.before)


class PageCase(unittest.TestCase):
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

    def html(self):
        return [unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h.proto.body))).strip() for h in self.at.get("html")]

    def row(self, code):
        return next(t for t in self.html() if t.startswith(code))

    def said(self):
        return "\n".join(x.value for kind in (self.at.markdown, self.at.success, self.at.caption, self.at.warning, self.at.info, self.at.error)
                         for x in kind)

    def labels(self):
        return [b.label for b in self.at.button]

    def planned(self):
        return [c for q in self.at.session_state["plan"]["quarters"].values() for c in q]

    def term(self, code):
        return next(t for t, q in self.at.session_state["plan"]["quarters"].items() if code in q)

    def pick(self, code, new, search=True):
        """In the swap dialog: search for a class and choose it."""
        if search:
            self.at.text_input(key=f"w_rep_query_{code}").set_value(new).run()
        radio = next(r for r in self.at.radio if (r.key or "").startswith(f"w_rep_pick_{code}"))
        radio.set_value(new).run()
        self.assertFalse(self.at.exception)

    def swap(self, code, new):
        self.press(key=f"ge_swap_{code}")
        self.pick(code, new)
        self.assertIn("Everything stays covered", self.said())
        self.press(f"Use {new}")
        self.assertIn(new, self.planned())
        self.assertNotIn(code, self.planned())

    def assert_complete(self):
        ss = self.at.session_state
        done = progress.finish(ss["plan"], ss["profile"], engine.evaluate(ss["plan"], ss["profile"]))
        self.assertTrue(done["complete"], [r["label"] for r in done["missing"]])


class PageTest(PageCase):
    def setUp(self):
        super().setUp()
        self.press("Try a sample student")
        self.go("ge")

    def test_the_order_and_the_first_line(self):
        self.assertIn("**Every GE is covered.** You can swap any of these 9 classes.", self.said())
        self.assertEqual([h.value for h in self.at.header], ["Where you stand", "Your GE classes", "What do you like?", "Find a class"])
        checks = next(h.proto.body for h in self.at.get("html") if "ge-checks" in h.proto.body)
        self.assertEqual(checks.count("✓"), 12)
        self.assertEqual(self.row("ASA 001"), f"ASA 001 Historical Experience of Asian Americans {self.term('ASA 001')} · 4 units Swap for anything "
                                              "Any class with at least 3 units works. It fills Arts & Humanities now.")
        self.assertEqual([e.label for e in self.at.expander][:3], ["Units and classes for each type", "Free choice: 5 classes you can swap too",
                                                                   "Can't be swapped: 7 classes"])
        self.assertFalse(self.at.dataframe)
        self.assertIn("GE labels after Summer 2027 are a guess", self.said())

    def test_missing_types_say_so(self):
        plan = self.at.session_state["plan"]
        gone = list(self.at.session_state["meta"]["slots"])
        self.at.session_state["plan"] = {**plan, "quarters": {t: [c for c in q if c not in gone] for t, q in plan["quarters"].items()}}
        self.at.run()
        text = " ".join(self.html())
        self.assertRegex(text, r"○ World Cultures 3 units to go")
        self.assertIn("**American History & Institutions** is still open.", self.said())
        self.assertIn("Add my GEs to my plan", self.labels())

    def test_a_gap_is_fixed_by_the_main_button(self):
        for old, new in FOUR.items():
            self.swap(old, new)
        self.assertIn(f"Swap for something similar {NEEDED}", self.row("CHI 010"))
        self.press(key="ge_swap_CHI 010")
        good = next(r for r in self.at.radio if r.key.startswith("w_rep_pick_CHI 010")).options
        self.assertTrue(good)
        self.pick("CHI 010", "MUS 011")
        self.assertIn("On its own, MUS 011 would leave a gap:", self.said())
        self.assertIn("**American History & Institutions** wouldn't be covered.", self.said())
        self.assertNotIn("Replace anyway", self.labels())
        self.press("Use MUS 011 and add AAS 010 in Spring 2030")
        self.assertIn("MUS 011", self.planned())
        self.assertIn("AAS 010", self.planned())
        self.assert_complete()
        self.assertIn("**You swapped CHI 010 for MUS 011** and added AAS 010.", self.said())
        self.press("Undo the swap")
        self.assertIn("CHI 010", self.planned())
        self.assertNotIn("AAS 010", self.planned())

    def test_when_nothing_fixes_it_classes_that_work_are_one_press_away(self):
        term = self.term("NAS 010")
        self.press(key="ge_swap_NAS 010")
        self.pick("NAS 010", "STA 141C")  # It needs STA 141B, which comes later.
        self.assertIn(f"**STA 141C** in {term}: needs STA 141B or", self.said())
        self.assertNotIn("short of 180", self.said())
        self.assertIn("**These work instead:**", self.said())
        self.assertTrue(next(b for b in self.at.button if b.key == "rep_use_NAS 010").disabled)
        other = next(b for b in self.at.button if (b.key or "").startswith("rep_works_NAS 010"))
        self.press(key=other.key)
        self.press("Use " + other.key.removeprefix("rep_works_NAS 010_"))
        self.assertNotIn("NAS 010", self.planned())
        self.assert_complete()

    def test_remove_says_why_and_opens_swap(self):
        before = self.planned()
        self.press(key="ge_remove_CHI 010")
        self.assertIn("You can't just remove CHI 010: you'd be 3 units short of 180.", self.said())
        self.assertIn("w_rep_query_CHI 010", [t.key for t in self.at.text_input])
        self.assertEqual(self.planned(), before)

    def test_remove_works_when_everything_stays_covered(self):
        self.press(key="ge_use_EDU 001")
        self.at.radio(key="w_use_EDU 001").set_value("").run()  # Add as an extra class.
        self.press("Add EDU 001 to Spring 2030")
        self.assertIn("**You added EDU 001**.", self.said())
        self.press(key="ge_remove_EDU 120")
        self.assertNotIn("EDU 120", self.planned())
        self.assert_complete()
        self.press("Undo it")
        self.assertIn("EDU 120", self.planned())

    def test_a_locked_class_has_to_be_unlocked_first(self):
        self.at.session_state["locks"] = ["CHI 010"]
        self.at.run()
        self.assertIn("You can swap 8 of these 9 classes.", self.said())
        self.assertIn("Locked Unlock it first to swap it.", self.row("CHI 010"))
        self.press(key="ge_swap_CHI 010")
        self.assertIn("You locked this class", self.said())
        self.press("Unlock it")
        self.assertEqual(list(self.at.session_state["locks"]), [])

    def test_find_a_class_and_use_it(self):
        self.at.text_input(key="w_ge_query").set_value("wine").run()
        self.assertIn("✓ Can replace any of your 14 classes", self.row("VEN 003"))
        self.press(key="ge_use_VEN 003")
        spots = self.at.radio(key="w_use_VEN 003")
        self.assertTrue(spots.options[0].startswith("Instead of **AAS 010**"))  # The best place is already picked.
        self.assertEqual((len(spots.options), spots.options[-1]), (5, "**Add as an extra class**"))
        self.assertIn("Everything stays covered", self.said())
        self.press("Use it instead of AAS 010")
        self.assertIn("VEN 003", self.planned())
        self.assert_complete()
        self.assertIn("In your plan for Fall 2027", " ".join(self.html()))
        self.assertNotIn("ge_use_VEN 003", [b.key for b in self.at.button])

    def test_a_class_that_fits_nowhere_offers_ones_that_do(self):
        self.at.text_input(key="w_ge_query").set_value("PHY 9B").run()
        self.assertIn("Doesn't fit on its own. Press to see why", self.row("PHY 009B"))
        self.press(key="ge_use_PHY 009B")
        self.assertIn("**PHY 009B can't take the place of any class in your plan.**", self.said())
        self.assertIn("needs PHY 009A", self.said())
        other = next(b for b in self.at.button if (b.key or "").startswith("ge_works_"))
        self.press(key=other.key)
        self.press("Use it instead of AAS 010")
        self.assertIn(other.key.removeprefix("ge_works_"), self.planned())
        self.assert_complete()

    def test_types_filters_and_more(self):
        self.assertEqual(sum(b.label == "Use this class" for b in self.at.button), 3)
        self.press("Show 5 more")
        self.assertEqual(sum(b.label == "Use this class" for b in self.at.button), 8)
        self.at.selectbox(key="w_ge_area").set_value("WC").run()
        found = [t for t in self.html() if "Can replace" in t]
        self.assertEqual(len(found), 5)
        self.assertTrue(all("World Cultures" in t for t in found))
        self.at.text_input(key="w_ge_query").set_value("xyzzy").run()
        self.assertIn("No GE classes match.", self.said())

    def test_other_students(self):
        """No plan, a major the app can't plan yet, and GE covered by a transfer certificate."""
        profile, plan = self.at.session_state["profile"], self.at.session_state["plan"]
        empty = {**state.empty_plan(), "history": plan["history"]}
        self.at.session_state["plan"] = empty
        self.at.run()
        self.assertFalse(self.at.exception)
        self.assertIn("**Add my GEs to my plan** or find one below.", self.said())
        self.press(key=next(b.key for b in self.at.button if b.key and b.key.startswith("ge_use_")))
        self.assertTrue(any(b.label.startswith("Add ") and " to " in b.label and not b.disabled for b in self.at.button))
        other = next(m for m in words.major_ids() if not engine.modeled(m))
        self.at.session_state["profile"] = {**profile, "major": other, "minor": None}
        self.at.run()
        self.assertFalse(self.at.exception)
        self.assertIn("so we can't place your GEs for you", self.said())


class WholeWalkTest(PageCase):
    """A new student switches before the first plan, swaps GEs, and every requirement stays covered."""

    def bar(self):
        return next(t for t in self.html() if t.startswith(("With this plan Major", "Your units Major")))

    def test_the_walk(self):
        at = self.at
        at.selectbox(key="w_goal_major_start").select("data-science-bs").run()
        at.segmented_control(key="w_goal_decided_start").set_value(False).run()  # Yes or maybe.
        self.press("Let's go")
        at.selectbox(key="w_switch_target").select("computer-science-bs").run()
        self.press("Make a plan for this major")
        self.press("Compare plan styles")
        self.go("plan")
        self.assertTrue(self.bar().startswith("With this plan Major"))
        self.press("Use this plan")
        self.assertTrue(self.bar().startswith("Your units Major"))
        self.assertEqual(at.session_state["profile"]["major"], "computer-science-bs")
        self.assert_complete()

        self.go("ge")
        self.assertIn("**Every GE is covered.** You can swap any of these 12 classes.", self.said())
        swaps = [b.key for b in at.button if (b.key or "").startswith("ge_swap_")]
        self.press("Show 4 more you can swap")
        self.assertEqual(len([b for b in at.button if (b.key or "").startswith("ge_swap_")]), len(swaps) + 4)
        self.assertNotIn("ge_mine_more", [b.key for b in at.button])
        at.text_input(key="w_ge_query").set_value("music").run()
        found = next(b for b in at.button if b.label == "Use this class")
        music = found.key.removeprefix("ge_use_")
        self.press(key=found.key)
        old = at.radio(key=f"w_use_{music}").value
        self.press(f"Use it instead of {old}")
        self.assertIn(music, self.planned())
        self.assertIn("You picked this", self.row(music))
        tags = {c: self.row(c) for c in self.planned() if any(b.key == f"ge_swap_{c}" for b in at.button)}
        done = 0
        for code in list(tags):
            if done == 4 or code == music:
                continue
            self.press(key=f"ge_swap_{code}")
            new = next(r for r in at.radio if r.key.startswith(f"w_rep_pick_{code}")).options[done].split("**")[1]
            self.pick(code, new, search=False)
            self.press(f"Use {new}")
            self.assert_complete()
            done += 1
        self.assertEqual(done, 4)
        self.assertNotEqual({c: self.row(c) for c in tags if c in self.planned()}, tags)  # The tags changed.

        needed = next(c for c in self.planned() if any(b.key == f"ge_remove_{c}" for b in at.button))
        self.press(key=f"ge_remove_{needed}")
        self.assertIn(f"You can't just remove {needed}:", self.said())
        self.assertIn(needed, self.planned())
        self.go("plan")
        self.assertIn(music, self.planned())
        self.assertTrue(self.bar().startswith("Your units Major"))
        self.assertNotIn("still open", self.bar())
        self.assert_complete()


if __name__ == "__main__":
    unittest.main()
