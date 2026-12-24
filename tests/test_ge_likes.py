"""Replace a GE, and "What do you like?": every check before saving, fixes that work, and likes in new plans."""
import copy
import json
import os
import time
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import breadth, ge_likes
from backend.sections import REAL_OFFERINGS
from planner_app import engine, likes, progress, state
from planner_app.engine import CATALOG
from tests.test_ge_add import SAMPLE, everything, planned, uncovered, units

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
AHI = "**American History & Institutions** wouldn't be covered."


def like(*topics, **more):
    return {**ge_likes.DEFAULT, "topics": list(topics), **more}


def matching(liked, plan):
    """Planned classes that match a like."""
    found = {c for t in [*liked["topics"], *liked["words"]] for c in ge_likes.matches(CATALOG, t)}
    return [c for c in everything(plan) if c in found]


class SampleCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.empty = {**state.empty_plan(), "history": copy.deepcopy(state.SAMPLE_HISTORY)}
        cls.route = engine.make_routes(cls.empty, SAMPLE)["routes"][0]
        cls.plan = planned(cls.empty, cls.route)
        cls.spots = list(cls.route["slots"])

    def complete(self, plan, profile=SAMPLE):
        done = progress.finish(plan, profile, engine.evaluate(plan, profile))
        self.assertTrue(done["complete"], [r["label"] for r in done["missing"]])
        self.assertEqual((done["last"], done["on_time"]), ("Spring 2030", True))
        self.assertEqual(uncovered(plan, profile), [])
        self.assertEqual(progress.problems(engine.evaluate(plan, profile)), [])


class LikesTest(SampleCase):
    def test_the_744_classes_are_searched(self):
        self.assertEqual(len(ge_likes.pool(CATALOG, state.empty_plan(), {})), 744)
        for code in ge_likes.pool(CATALOG, state.empty_plan(), {}):
            row = CATALOG["courses"][code]
            self.assertIn(row["units"], (3, 4, 5))
            self.assertFalse(row.get("prereq") or row.get("prerequisiteText") or row.get("creditLimit"), code)

    def test_every_topic_finds_classes(self):
        found, _ = ge_likes.counts(CATALOG, state.empty_plan(), like())
        self.assertEqual(set(found), set(ge_likes.TOPICS))
        for topic, count in found.items():
            self.assertGreaterEqual(count, 2, topic)
        self.assertIn("MUS 010", ge_likes.matches(CATALOG, "music"))
        self.assertIn("CDM 001", ge_likes.matches(CATALOG, "film"))

    def test_filters(self):
        plan = state.empty_plan()
        self.assertTrue(all(int(c.split()[1][:3]) < 100 for c in ge_likes.pool(CATALOG, plan, like(intro=True))))
        more = set(ge_likes.pool(CATALOG, plan, like(easy=False)))
        self.assertGreater(len(more), 1500)
        self.assertLess(set(ge_likes.pool(CATALOG, plan, like())), more)

    def test_typed_words(self):
        self.assertEqual(ge_likes.split(" dance, Vietnam  war ,, dance"), ["dance", "Vietnam war"])
        self.assertIn("HIS 020", ge_likes.matches(CATALOG, "Vietnam war"))
        _, own = ge_likes.counts(CATALOG, state.empty_plan(), like(words=["dance", "xyzzy"]))
        self.assertGreater(own["dance"], 3)
        self.assertEqual(own["xyzzy"], 0)

    def test_skipped_and_taken_classes_never_come_back(self):
        plan = {**self.plan, "skipped": ["MUS 010"]}
        pool = ge_likes.pool(CATALOG, plan, like("music"))
        self.assertNotIn("MUS 010", pool)
        self.assertFalse(set(pool) & set(everything(plan)))
        # The online version of a planned class is the same class.
        self.assertNotIn("MUS 011V", ge_likes.pool(CATALOG, likes.swapped(self.plan, "NAS 010", "MUS 011"), like("music")))

    def test_bad_likes_are_refused(self):
        self.assertIsNone(ge_likes.check(ge_likes.DEFAULT))
        self.assertIsNone(ge_likes.check({}))
        for bad in ([], {"topics": ["nope"]}, {"topics": "music"}, {"words": [3]}, {"words": ["x" * 60]}, {"words": ["a"] * 11},
                    {"intro": 1}, {"other": []}):
            self.assertIsInstance(ge_likes.check(bad), str, bad)


class TradesTest(SampleCase):
    def run_likes(self, liked, plan=None, mine=(), profile=SAMPLE):
        plan = plan or self.plan
        picks = likes.app_picks(plan, profile, self.route["reasons"], set(mine))
        quarters, traded, stays = likes.trades(plan, profile, picks, liked, state.DEFAULT_WEEK)
        return dict(plan, quarters=quarters), traded, stays

    def test_music_and_film(self):
        new, traded, stays = self.run_likes(like("music", "film"))
        self.assertGreaterEqual(len(matching(like("music", "film"), new)), 4)
        self.complete(new)
        self.assertGreaterEqual(engine.evaluate(new, SAMPLE)["ledger"]["earned"] + engine.evaluate(new, SAMPLE)["ledger"]["planned"], 180)
        self.assertLessEqual(max(units(new).values()), 16)
        # One class that covers American History & Institutions stays, and the page says why.
        self.assertIn("American History & Institutions", " ".join(likes.why_stays(why) for why in stays.values()))

    def test_every_topic_keeps_the_plan_whole(self):
        for topic in ge_likes.TOPICS:
            with self.subTest(topic):
                new, traded, stays = self.run_likes(like(topic))
                self.assertTrue(traded)
                self.complete(new)
                self.assertEqual(len(traded) + len(stays), 9)
                for term, codes in new["quarters"].items():
                    for code in codes:
                        if code in traded.values():
                            self.assertTrue(term not in REAL_OFFERINGS or code in REAL_OFFERINGS[term])

    def test_classes_with_prerequisites_only_when_they_are_met(self):
        new, traded, _ = self.run_likes(like("music", "film", easy=False))
        status = {c["course"]: c["status"] for c in engine.evaluate(new, SAMPLE)["checks"]}
        self.assertLessEqual({status[c] for c in traded.values()}, {"met", "conditional"})

    def test_own_picks_never_change(self):
        new, traded, _ = self.run_likes(like("music", "film"), mine=self.spots[:3])
        self.assertFalse(set(self.spots[:3]) & set(traded))
        self.assertLessEqual(set(self.spots[:3]), set(everything(new)))

    def test_nothing_happens_without_likes(self):
        self.assertEqual(self.run_likes(like(intro=True)), (self.plan, {}, {}))

    def test_making_a_plan_uses_likes_and_stays_fast(self):
        liked = like("music", "film")
        with mock.patch.object(engine.st, "cache_data"):
            began = time.perf_counter()
            route = likes.on_route(self.route, self.empty, SAMPLE, liked, (), state.DEFAULT_WEEK)
            self.assertLess(time.perf_counter() - began, 1)
        new = planned(self.empty, route)
        self.complete(new)
        self.assertGreaterEqual(len(matching(liked, new)), 4)
        self.assertFalse(set(route["slots"]) & set(matching(liked, new)))
        self.assertEqual(route["units"], {t: units(new)[t] for t in route["units"]})

    def test_a_full_quarter_never_grows(self):
        plan = {**self.plan, "quarters": {t: list(q) for t, q in self.plan["quarters"].items()}}
        new, traded, _ = self.run_likes(like("history", "stories", "art"), plan)
        self.assertTrue(traded)
        for term, total in units(new).items():
            self.assertLessEqual(total, max(16, units(plan)[term]))


class CheckTest(SampleCase):
    def replace_all(self, codes):
        """Replace the six spots one at a time, like a student would. What each check said."""
        plan, said = self.plan, []
        for old, new in zip(self.spots, codes):
            said.append(likes.check(plan, SAMPLE, old, new))
            plan = likes.swapped(plan, old, new)
        return plan, said

    def row(self, topic, key=lambda c: 0):
        """Six classes of one kind, in the search's order."""
        return sorted(ge_likes.matches(CATALOG, topic), key=key)

    def assert_warned(self, codes, *expected):
        plan, said = self.replace_all(codes)
        lines = " ".join(p for s in said for p in s["problems"])
        for text in expected:
            self.assertIn(text, lines)
        done = progress.finish(plan, SAMPLE, engine.evaluate(plan, SAMPLE))
        self.assertFalse(done["complete"])
        # Whatever is broken at the end was said before it was saved.
        for row in done["missing"]:
            if row["id"] != "units":
                self.assertIn(likes.NAMES[row["id"]] if row["id"] != "ge-topical" else "big GE areas", lines)

    def fresh(self, topic, keep=lambda c: True):
        pool = set(ge_likes.pool(CATALOG, self.plan, like(topic)))
        return [c for c in ge_likes.matches(CATALOG, topic) if c in pool and c not in breadth.HISTORY and keep(c)]

    def test_music_row(self):
        self.assert_warned(self.fresh("music"), AHI)

    def test_film_row(self):
        self.assert_warned(self.fresh("film"), AHI)

    def test_food_row_is_also_short_of_180(self):
        three = [c for c in ge_likes.matches(CATALOG, "food") if c in breadth.COURSES and engine.course(c)["units"] == 3][:4]
        self.assert_warned(three + self.fresh("food"), AHI, "short of 180")

    def test_art_row(self):
        art = [c for c in self.fresh("art") if not {"WE", "WC"} & set(breadth.designations(c, "Fall 2027"))]
        self.assert_warned(art, AHI, "**Writing Experience**", "**World Cultures**")

    def test_a_history_row_can_be_fine(self):
        plan, said = self.replace_all(["HIS 017B", "HIS 010A", "HIS 010B", "HIS 010C", "HIS 072A", "HIS 072B"])
        self.assertEqual([p for s in said for p in s["problems"]], [])
        self.complete(plan)

    def test_every_check_is_said(self):
        found = likes.check(self.plan, SAMPLE, "NAS 010", "STA 141C")
        term = next(t for t, codes in self.plan["quarters"].items() if "NAS 010" in codes)
        self.assertIn(f"STA 141C** in {term}: needs STA 141B", " ".join(found["problems"]))
        self.assertEqual((found["was_complete"], found["complete"]), (True, False))
        big = next(c for c in ge_likes.pool(CATALOG, self.plan, {}) if engine.course(c)["units"] == 5)
        self.assertEqual(likes.check(self.plan, SAMPLE, "NAS 010", big)["limits"],
                         [dict(term=term, before=16, after=17, over=True)])
        fine = likes.check(self.plan, SAMPLE, "NAS 010", "AHI 001A")
        self.assertEqual((fine["problems"], fine["complete"], fine["last"], fine["on_time"]), ([], True, "Spring 2030", True))
        self.assertIn("MUS 003A", " ".join(likes.check(self.plan, SAMPLE, "NAS 010", "MUS 003B")["ask"]))

    def test_upper_division_units(self):
        lower = iter([c for c in ge_likes.pool(CATALOG, self.plan, like(intro=True)) if engine.course(c)["units"] == 4])
        plan, said, had = self.plan, [], 1000
        for code in [c for c in everything(plan) if breadth._upper(c)]:
            new = next(lower)
            found = " ".join(likes.check(plan, SAMPLE, code, new)["problems"])
            plan = likes.swapped(plan, code, new)
            # It's said on every swap that drops the plan under 64 or further, and on no other.
            left = {r["id"]: r for r in engine.evaluate(plan, SAMPLE)["requirements"]}["college-upper"]
            self.assertEqual("upper-division units (classes numbered 100 and up)" in found, left["planned"] < min(64, had), code)
            had = left["planned"]
            said += [found] * ("You need 64." in found)
        self.assertGreater(len(said), 5)

    def test_fixes_work(self):
        for old, new in (("CHI 010", "MUS 010"), ("AAS 010", "ART 008"), ("EDU 119", "ITA 040Y")):
            plan = self.plan
            for spot, other in (("AAS 010", "MUS 011"), ("HIS 017A", "MUS 106"), ("NAS 010", "MUS 118")):
                if spot != old:
                    plan = likes.swapped(plan, spot, other)
            found = likes.check(plan, SAMPLE, old, new)
            if not found["problems"]:
                continue
            with self.subTest(old=old, new=new):
                extra = likes.extra_class(plan, SAMPLE, old, new)
                self.assertIsNotNone(extra)
                fixed = likes.check(plan, SAMPLE, old, new, extra)
                self.assertEqual(fixed["problems"], [])
                self.assertFalse(any(row["over"] for row in fixed["limits"] if row["term"] == extra[1]))
                good, _, _ = likes.options(plan, SAMPLE, old)
                self.assertTrue(good)
                for row in good:
                    self.assertEqual(likes.check(plan, SAMPLE, old, row["course"])["problems"], [])

    def test_the_list_puts_safe_and_liked_classes_first(self):
        good, rest, _ = likes.options(self.plan, SAMPLE, "CHI 010", "", like("film"))
        self.assertEqual(rest, [])
        self.assertTrue(good[0]["like"])
        good, rest, taken = likes.options(self.plan, SAMPLE, "CHI 010", "STA")
        self.assertTrue(rest and all(r["opens"] for r in rest))
        self.assertTrue(all(r["status"] for r in taken))
        only, none, _ = likes.options(self.plan, SAMPLE, "CHI 010", "STA", only=True)
        self.assertEqual(none, [])
        self.assertLessEqual({r["course"] for r in only}, {r["course"] for r in good})


class PageTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.dict(os.environ, {"APP_PASSWORD": ""})
        patch.start()
        self.addCleanup(patch.stop)
        self.at = AppTest.from_file(APP, default_timeout=120).run()
        self.press("Try a sample student")
        self.at.switch_page("app_pages/ge.py").run()

    def press(self, label=None, key=None):
        next(b for b in self.at.button if (b.key == key if key else b.label == label)).click().run()
        self.assertFalse(self.at.exception)

    def said(self):
        return "\n".join(x.value for kind in (self.at.markdown, self.at.success, self.at.caption, self.at.warning) for x in kind)

    def pills(self):
        return next(p for p in self.at.button_group if p.key == "w_like_topics")

    def complete(self):
        ss = self.at.session_state
        done = progress.finish(ss["plan"], ss["profile"], engine.evaluate(ss["plan"], ss["profile"]))
        self.assertEqual((done["complete"], done["last"]), (True, "Spring 2030"))

    def test_pick_topics_press_one_button_and_undo(self):
        self.assertIn("Music · 15", self.pills().options)
        before = copy.deepcopy(self.at.session_state["plan"]["quarters"])
        self.pills().set_value(["music", "film"]).run()
        self.press("Use what I like")
        said = self.said()
        self.assertIn("classes you like. Everything is still covered, and you'd finish in **Spring 2030**, on time.", said)
        self.assertIn("**These stay:**", said)
        self.assertIn("American History & Institutions", said)
        self.assertEqual(self.at.session_state["plan"]["quarters"], before)
        self.press("Use this plan")
        self.assertGreaterEqual(len(matching(like("music", "film"), self.at.session_state["plan"])), 4)
        self.complete()
        # They're still our picks, so a new plan can change them.
        self.assertEqual(list(self.at.session_state["kept"]), [])
        self.press("Undo it")
        self.assertEqual(self.at.session_state["plan"]["quarters"], before)
        self.assertEqual(self.at.session_state["ge_likes"]["topics"], ["music", "film"])

    def test_likes_are_saved_reopened_and_cleared(self):
        self.pills().set_value(["food"]).run()
        next(t for t in self.at.text_input if t.key == "w_like_words").set_value("dance, insects").run()
        next(t for t in self.at.toggle if t.key == "w_like_intro").set_value(True).run()
        self.assertRegex(self.said(), r"dance: \d class")

        def script():
            import streamlit as st

            from planner_app import state
            state.init()
            if st.session_state.get("text"):
                st.session_state.error = state.import_text(st.session_state.text)
                st.session_state.saved = state.export_text()

        saved = {"app": state.APP, "version": 1, "profile": dict(self.at.session_state["profile"]), "plan": {"history": [], "quarters": {}}}
        for likes_saved, error, expected in (
                (dict(self.at.session_state["ge_likes"]), None, dict(topics=["food"], words=["dance", "insects"], intro=True, easy=True, easiest=False)),
                ({"topics": ["food"], "easy": False}, None, {**ge_likes.DEFAULT, "topics": ["food"], "easy": False}),  # Before Easiest first.
                (None, None, ge_likes.DEFAULT),
                ({"topics": ["nope"]}, "That saved plan has GE likes this app doesn't understand.", ge_likes.DEFAULT)):
            with self.subTest(likes_saved):
                at = AppTest.from_function(script)
                at.session_state["text"] = json.dumps(saved if likes_saved is None else {**saved, "ge_likes": likes_saved})
                at.run()
                self.assertEqual(at.session_state["error"], error)
                self.assertEqual(at.session_state["ge_likes"], expected)
                self.assertEqual(json.loads(at.session_state["saved"])["ge_likes"], expected)

    def open_board(self, code):
        """Press a class on Graduation plan, where a student can still break a rule on purpose."""
        def script(code):
            from planner_app import ge_replace, state, ui

            state.init()
            ui.flash()
            if state.planned_term(code):
                ge_replace.body(code, state.planned_term(code))

        saved = {k: self.at.session_state[k] for k in ("plan", "profile", "kept", "locks", "meta", "ge_likes")}
        self.at = AppTest.from_function(script, default_timeout=60, kwargs=dict(code=code))
        for key, value in saved.items():
            self.at.session_state[key] = value
        self.at.run()
        self.assertFalse(self.at.exception)

    def test_replace_shows_warnings_then_a_fix(self):
        self.pills().set_value(["music", "film"]).run()
        self.press("Use what I like")
        stays = next(m.value for m in self.at.markdown if m.value.startswith("**These stay:**")).split("**")[3]
        self.press("Use this plan")
        self.open_board(stays)
        self.assertIn("Your plan needs it for **American History & Institutions", self.said())
        next(t for t in self.at.text_input if t.key == f"w_rep_query_{stays}").set_value("music").run()
        radio = next(r for r in self.at.radio if (r.key or "").startswith(f"w_rep_pick_{stays}"))
        radio.set_value(radio.options[-1].split("**")[1]).run()
        self.assertIn(AHI, self.said())
        self.assertIn("You couldn't finish in **Spring 2030** until this is fixed.", self.said())
        self.assertIn("Replace anyway", [b.label for b in self.at.button])
        next(c for c in self.at.checkbox if "class too" in c.label).check().run()
        self.assertIn("Everything stays covered", self.said())
        use = next(b for b in self.at.button if b.key == f"rep_use_{stays}")
        self.assertTrue(use.label.startswith("Use "))
        use.click().run()
        self.assertFalse(self.at.exception)
        self.assertNotIn(stays, everything(self.at.session_state["plan"]))
        self.complete()
        self.assertEqual(len(self.at.session_state["kept"]), 1)

    def test_replace_anyway(self):
        slot = "CHI 010"
        self.open_board(slot)
        next(t for t in self.at.text_input if t.key == f"w_rep_query_{slot}").set_value("ITA 40Y").run()
        radio = next(r for r in self.at.radio if (r.key or "").startswith(f"w_rep_pick_{slot}"))
        radio.set_value("ITA 040Y").run()
        self.press(key=f"rep_use_{slot}")
        self.assertIn("ITA 040Y", everything(self.at.session_state["plan"]))
        self.assertIn("ITA 040Y", self.at.session_state["kept"])

    def test_new_plans_use_likes_and_keep_own_picks(self):
        self.at.session_state["ge_likes"] = like("music", "film")
        self.at.session_state["kept"] = ["CHI 010"]
        self.at.switch_page("app_pages/plan.py").run()
        self.press("Remake my plan")
        self.press("Use this plan")
        plan = self.at.session_state["plan"]
        self.assertIn("CHI 010", everything(plan))
        self.assertGreaterEqual(len(matching(like("music", "film"), plan)), 4)
        self.complete()

    def test_add_my_ges_uses_likes(self):
        self.at.session_state["ge_likes"] = like("music", "film")
        slots = self.at.session_state["meta"]["slots"]
        plan = self.at.session_state["plan"]
        self.at.session_state["plan"] = {**plan, "quarters": {t: [c for c in q if c not in slots] for t, q in plan["quarters"].items()}}
        self.at.session_state["meta"]["slots"] = {}
        self.at.run()
        self.press("Add my GEs to my plan")
        self.press("Use this plan")
        self.assertGreaterEqual(len(matching(like("music", "film"), self.at.session_state["plan"])), 4)
        self.complete()


if __name__ == "__main__":
    unittest.main()
