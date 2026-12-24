"""Get back on time: every option really ends the plan by the goal, and one press uses it. All students here are made up."""
import copy
import json
import unittest

from backend import fouryear, offerings, ontime, search
from backend.degree import term_rank
from planner_app import engine, on_time, state
from planner_app.engine import CATALOG, DS, TERMS

try:
    from tests.test_phone import PhoneTest, button, messages, sample, start
except ModuleNotFoundError:  # Run from inside tests/.
    from test_phone import PhoneTest, button, messages, sample, start

CS = "computer-science-bs"
TAKEN = [dict(course=c, status="completed", grade="A", term="Fall 2026") for c in ("MAT 021A", "ECS 032A")]
# In Data Science, planning to switch to Computer Science, with a 24-unit minor. It ends a quarter late.
SWITCHING = dict(state.DEFAULT_PROFILE, major=CS, now=DS, minor="business", ready=True, decided=True)


def built(profile, history=TAKEN):
    """The plan the app makes for these goals, saved as it is."""
    empty = {**state.empty_plan(), "history": copy.deepcopy(history)}
    route = engine.make_routes(empty, profile)["routes"][0]
    return dict(empty, quarters={t: list(route["quarters"].get(t, [])) for t in TERMS})


def units(plan):
    return {t: sum(engine.course(c)["units"] for c in q) for t, q in plan["quarters"].items() if q}


def where(plan):
    return {c: t for t, q in plan["quarters"].items() for c in q}


def look(plan, profile):
    return engine.four_year(plan, profile)["outlook"]


class Options(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = built(SWITCHING)
        cls.found = engine.on_time(cls.plan, SWITCHING)
        cls.moves = [o for o in cls.found["options"] if o["kind"] == "move"]

    def test_the_plan_is_late_without_help(self):
        self.assertFalse(look(self.plan, SWITCHING)["onTime"])
        self.assertIn("1 quarter after your Spring 2030 goal", look(self.plan, SWITCHING)["reasons"][0])

    def test_every_option_ends_the_plan_on_time(self):
        self.assertGreaterEqual(len(self.found["options"]), 4)
        for option in self.found["options"]:
            with self.subTest(on_time.label(option, SWITCHING)):
                after = dict(self.plan, quarters=option["quarters"])
                now = look(after, {**SWITCHING, **option["change"]})
                self.assertTrue(now["onTime"], now["reasons"])
                self.assertFalse([n for n in now["notes"] if "over your" in n])

    def test_a_move_only_moves_what_it_says_and_only_earlier(self):
        old = where(self.plan)
        self.assertTrue(self.moves)
        for option in self.moves:
            new = where(option)
            self.assertEqual(old.keys(), new.keys())
            self.assertEqual({(c, old[c], new[c]) for c in old if old[c] != new[c]}, set(option["moved"]))
            for code, was, now in option["moved"]:
                self.assertLess(term_rank(now), term_rank(was))
                self.assertTrue(offerings.fits(CATALOG["courses"], code, now), (code, now))
            for term, (before, after) in option["units"].items():
                self.assertEqual((before, after), (units(self.plan).get(term, 0), units(option)[term]))
                self.assertLessEqual(after, ontime.SUMMER if term.startswith("Summer") else ontime.MOST)

    def test_extra_units_in_named_quarters_come_first(self):
        first = self.moves[0]
        self.assertFalse(first["summers"])
        self.assertEqual(first["change"]["heavier"], {t: n for t, (_, n) in first["units"].items() if n > 16})
        for option in self.moves:
            said = on_time.label(option, SWITCHING)
            self.assertTrue(said.startswith("Take "), said)
            for term in option["change"].get("heavier", {}) if len(option["change"].get("heavier", {})) < 3 else ():
                self.assertIn(term, said)

    def test_a_new_plan_keeps_the_extra_units_and_stays_on_time(self):
        for option in self.moves:
            with self.subTest(on_time.label(option, SWITCHING)):
                kept = [c for c, _, t in option["moved"] if t.startswith("Summer")]
                again = engine.make_routes(dict(self.plan, quarters=option["quarters"]), {**SWITCHING, **option["change"]}, kept)
                self.assertTrue(again["routes"], again["messages"])
                self.assertTrue(again["routes"][0]["meetsTarget"])
                limits = option["change"].get("heavier", {})
                for term, total in again["routes"][0]["units"].items():
                    self.assertLessEqual(total, max(16, limits.get(term, 0)))

    def test_the_students_own_classes_stay(self):
        late = [c for _, c in ontime.after_goal(self.plan, "Spring 2030")]
        mine = [c for c in where(self.plan) if c not in late]
        for option in engine.on_time(self.plan, SWITCHING, mine)["options"]:
            self.assertFalse(set(mine) & {c for c in mine if where(option)[c] != where(self.plan)[c]}, on_time.label(option, SWITCHING))

    def test_a_locked_class_after_the_goal_is_named(self):
        late = [c for _, c in ontime.after_goal(self.plan, "Spring 2030")]
        found = engine.on_time(self.plan, SWITCHING, late[:1], late[:1])
        self.assertEqual((found["options"], found["stuck"]), ([], late[:1]))

    def test_a_goal_too_soon_only_offers_a_later_one(self):
        soon = dict(SWITCHING, graduation="Spring 2028")
        option, = engine.on_time(self.plan, soon)["options"]
        self.assertEqual((option["kind"], option["change"]), ("goal", dict(graduation="Fall 2030")))
        self.assertTrue(look(self.plan, {**soon, **option["change"]})["onTime"])

    def test_nothing_to_offer_when_the_plan_is_on_time(self):
        fine = dict(SWITCHING, graduation="Fall 2030")
        self.assertEqual(engine.on_time(self.plan, fine)["options"], [])


class Remade(unittest.TestCase):
    """Too much is late to move class by class, so the whole plan is made again."""

    def test_more_units_every_quarter(self):
        slow = dict(SWITCHING, minor=None, load=13)
        plan = built(slow)
        found = engine.on_time(plan, slow)["options"]
        more = next(o for o in found if o.get("how") == "units")
        self.assertEqual(more["change"], dict(load=16))  # 15 isn't enough: most classes are 4 units.
        self.assertIsNone(next((o for o in found if o.get("how") == "units" and o["change"]["load"] < 16), None))

    def test_a_goal_two_quarters_sooner_names_the_heavy_quarters(self):
        soon = dict(state.DEFAULT_PROFILE, major=CS, ready=True, graduation="Winter 2030")
        plan = built(dict(soon, graduation="Spring 2030"))
        for option in (found := engine.on_time(plan, soon)["options"]):
            after = {**soon, **option["change"]}
            self.assertTrue(look(dict(plan, quarters=option["quarters"]), after)["onTime"])
        heavy = next(o for o in found if o.get("how") == "heavy")
        self.assertEqual(heavy["change"]["heavier"], {t: n for t, n in units(heavy).items() if n > 16})
        self.assertLessEqual(max(units(heavy).values()), ontime.HEAVY)

    def test_no_two_buttons_say_the_same(self):
        profile = dict(state.DEFAULT_PROFILE, major="economics-ab", minor="communication", ready=True, decided=True)
        found = engine.on_time(built(profile, TAKEN[:1]), profile)["options"]
        said = [on_time.label(o, profile) for o in found]
        self.assertGreater(len(said), len(set(said)))  # Two answers differ only in which quarters are heavier.
        self.assertEqual([on_time.label(o, profile) for o in on_time.different(found, profile)], list(dict.fromkeys(said)))

    def test_a_plan_with_a_gap_is_filled(self):
        profile = dict(SWITCHING, minor=None)
        plan = built(profile)
        self.assertTrue(look(plan, profile)["onTime"])
        plan["quarters"]["Fall 2027"] = []
        first = engine.on_time(plan, profile)["options"][0]
        self.assertEqual((first["how"], first["change"]), ("same", {}))
        self.assertTrue(look(dict(plan, quarters=first["quarters"]), profile)["onTime"])


class Limits(unittest.TestCase):
    def test_one_quarter_can_hold_more(self):
        loads = {c: 4 for c in "abcdefghi"}
        ready = lambda c, t, earlier, present: True  # noqa: E731
        rows, _ = search.schedule(["1", "2"], loads, 16, ready)
        self.assertIsNone(rows)
        rows, info = search.schedule(["1", "2"], loads, 16, ready, caps={"2": 20})
        self.assertEqual([len(rows[t]) for t in ("1", "2")], [4, 5])

    def test_a_summer_class_the_student_added_does_not_stop_a_new_plan(self):
        profile = dict(state.DEFAULT_PROFILE, major=CS, ready=True)
        plan = built(profile)
        plan["quarters"]["Summer 2028"] = ["COM 001"]
        found = engine.make_routes(plan, profile, ["COM 001"])
        self.assertTrue(found["routes"], found["messages"])
        self.assertEqual({t: q for t, q in found["routes"][0]["quarters"].items() if t.startswith("Summer") and q}, {"Summer 2028": ["COM 001"]})

    def test_the_limit_is_higher_only_where_the_student_said_so(self):
        profile = dict(state.DEFAULT_PROFILE, heavier={"Winter 2029": 20})
        self.assertEqual((engine.limit(profile, "Winter 2029"), engine.limit(profile, "Fall 2028")), (20, 16))
        plan = built(dict(SWITCHING, minor=None))
        term = next(t for t, n in units(plan).items() if n == 16)
        notes = lambda heavier: " ".join(look(plan, dict(SWITCHING, minor=None, load=15, heavier=heavier))["notes"])  # noqa: E731
        self.assertIn(f"{term} has 16 units, over your 15-unit limit", notes({}))
        self.assertIn(f"{term} has 16 units, more than your usual 15. You picked that to graduate on time.", notes({term: 16}))

    def test_no_advice_the_app_cannot_follow(self):
        plan = built(SWITCHING)
        said = " ".join(look(plan, dict(SWITCHING, load=17))["reasons"])
        self.assertNotIn("Try 20 units", said)
        self.assertNotIn(20, fouryear.LOADS)

    def test_a_saved_limit_is_checked(self):
        for bad in ({"Winter 2029": 40}, {"Someday": 18}, {"Winter 2029": "20"}, {"Winter 2029": True}, {"Winter 2029": float("nan")}, [1]):
            self.assertIn("unit limit", state.check_profile(dict(SWITCHING, heavier=bad)) or "", bad)
        for fine in (20, 17.5):  # Some classes are 1.5 or 4.5 units, like BIS 006.
            self.assertIsNone(state.check_profile(dict(SWITCHING, heavier={"Winter 2029": fine})))


def late_page(goal="Winter 2030", page="plan"):
    """The made-up sample student, with a goal one quarter before their plan ends."""
    at = sample("home")
    at.session_state.profile = {**at.session_state.profile, "graduation": goal}
    return at.switch_page(f"app_pages/{page}.py").run()


def options(at):
    return [b for b in at.button if (b.key or "").startswith("on_time_")]


class OnThePage(PhoneTest):
    def test_one_press_puts_the_plan_on_time_and_undo_puts_it_back(self):
        at = late_page()
        self.assertTrue(at.warning[0].value.startswith("**Not on time."))
        before, profile = copy.deepcopy(at.session_state.plan), copy.deepcopy(at.session_state.profile)
        self.assertTrue(options(at))
        for index in range(len(options(at))):
            with self.subTest(options(at)[index].label):
                options(at)[index].click().run()
                self.assertFalse(at.exception)
                said = messages(at.success)
                self.assertTrue(any(m.startswith("Your plan is updated.") and m.endswith(", on time.") for m in said), said)
                self.assertTrue(any(m.startswith("On track") for m in said), said)
                self.assertFalse(options(at))
                saved = json.loads(json.dumps(at.session_state.before))
                self.assertEqual(state._saved_before(saved, before["history"])["change"], ["on_time"])
                button(at, "Undo it").click().run()
                self.assertFalse(at.exception)
                self.assertEqual(at.session_state.plan["quarters"], before["quarters"])
                self.assertEqual({k: v for k, v in at.session_state.profile.items()}, profile)

    def test_each_class_keeps_what_it_is_for(self):
        at = late_page()
        reasons = {c: w for c, w in at.session_state.meta["reasons"].items() if c in where(at.session_state.plan)}
        options(at)[0].click().run()
        now = at.session_state.meta["reasons"]
        self.assertEqual({c: now.get(c) for c in reasons if c in where(at.session_state.plan)}, {c: w for c, w in reasons.items() if c in where(at.session_state.plan)})

    def test_unlocking_a_late_class_shows_the_ways(self):
        at = late_page()
        code = at.session_state.plan["quarters"]["Spring 2030"][0]
        at.session_state.locks = [code]
        at.run()
        self.assertEqual([b.label for b in options(at)], [f"Unlock {code}"])
        options(at)[0].click().run()
        self.assertEqual(at.session_state.locks, [])
        self.assertTrue(options(at))
        self.assertNotIn(f"Unlock {code}", [b.label for b in options(at)])

    def test_home_says_how_to_get_back_on_time(self):
        at = late_page(page="home")
        self.assertTrue(any("Get back on time for Winter 2030" in m.value for m in at.markdown))

    def test_the_first_plan_can_be_put_on_time_too(self):
        at = start()
        at.session_state.profile = {**state.DEFAULT_PROFILE, "major": CS, "minor": "business", "now": DS, "ready": True, "decided": True}
        at.session_state.plan = {**state.empty_plan(), "history": copy.deepcopy(TAKEN)}
        at.switch_page("app_pages/plan.py").run()
        self.assertFalse(at.exception)
        self.assertTrue(options(at))
        options(at)[0].click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any(m.startswith("On track") for m in messages(at.success)), messages(at.success))
        self.assertTrue(at.session_state.meta["reasons"])
        # The goals show the heavier quarters, and taking one out is saved.
        heavier = at.session_state.profile["heavier"]
        self.assertTrue(heavier)
        picker = next(m for m in at.multiselect if m.label == "Quarters with more units")
        self.assertEqual(picker.value, list(heavier))
        picker.set_value([]).run()
        self.assertEqual(at.session_state.profile["heavier"], {})


if __name__ == "__main__":
    unittest.main()
