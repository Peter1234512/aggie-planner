"""A minor's classes go next to major classes and GEs, and mixing never makes a plan finish later."""
import unittest
from unittest import mock

from backend import majors, minors, routes, search
from planner_app import engine, progress, state

# A small sample. scripts/check_minors.py checks every minor.
MINORS = ("business", "computer-science", "economics", "mathematics", "statistics")
MAJORS = [(major, minor) for major in majors.REVIEWED for minor in MINORS if minor in engine.minor_ids(major)]


def unmixed(terms, rows, *_, **__):
    return rows


def clear():
    for cached in (engine._routes, engine._switch_plan):
        cached.clear()


def look(plan, profile, quarters):
    """(quarters with a minor-only class, how many of those also have a major class and a GE, most in one, any with no major)"""
    evaluation = engine.evaluate(dict(plan, quarters={**plan["quarters"], **quarters}), profile)
    counts = {c: set(kinds) for c, kinds in progress.roles(evaluation).items()}
    kind = {c: "major" if "Major" in k else "minor" if "Minor" in k else "ge" if "GE" in k else "" for c, k in counts.items()}
    rows = [[kind.get(c, "") for c in q] for q in quarters.values() if q]
    left = [r["label"] for r in evaluation["requirements"] if r["area"] == "minor" and r["status"] == "remaining"]
    broken = [c["course"] for c in evaluation["checks"] if c["status"] == "missing"]
    return dict(minor=sum("minor" in q for q in rows), mixed=sum({"major", "minor", "ge"} <= set(q) for q in rows),
                most=max(q.count("minor") for q in rows), bare=any("major" not in q for q in rows), left=left, broken=broken)


class MixTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Every pair, both ways a minor gets in: a first plan with it, and added to a plan made without it."""
        cls.new, cls.old, cls.ends, alone_plans = {}, {}, {}, {}
        for store, change in ((cls.old, unmixed), (cls.new, search.mix)):
            clear()
            with mock.patch.object(search, "mix", change):
                for major, minor in MAJORS:
                    plan = dict(history=[dict(h) for h in state.SAMPLE_HISTORY], quarters={t: [] for t in engine.TERMS})
                    alone = {**state.DEFAULT_PROFILE, "major": major, "minor": None, "tracks": {}, "ready": True}
                    both = {**alone, "minor": minor}
                    first = engine.make_routes(plan, both)["routes"]
                    if major not in alone_plans:  # Without a minor nothing is mixed.
                        alone_plans[major] = engine.make_routes(plan, alone)["routes"][0]["quarters"]
                    have = dict(plan, quarters={**plan["quarters"], **alone_plans[major]})
                    added = engine.minor_plan(have, alone, minor)
                    store[major, minor] = dict(first=look(plan, both, first[0]["quarters"]),
                                               added=look(have, both, added["route"]["quarters"]))
                    cls.ends.setdefault((major, minor), []).append(
                        ({r["id"]: (r["finishTerm"], r["petitionTerm"]) for r in first}, added["finish"]))
        clear()

    def total(self, store, way, key):
        return sum(int(found[way][key]) for found in store.values())

    def test_every_pair_is_complete_and_never_later(self):
        self.assertEqual(len(MAJORS), 47)
        for pair, found in self.new.items():
            for way, result in found.items():
                self.assertEqual((result["left"], result["broken"]), ([], []), (pair, way))
            before, after = self.ends[pair]
            for style, (finish, apply) in before[0].items():
                self.assertLessEqual(engine.TERMS.index(after[0][style][0]), engine.TERMS.index(finish), (pair, style))
                self.assertEqual(after[0][style][1], apply, (pair, style))
            self.assertLessEqual(engine.TERMS.index(after[1]), engine.TERMS.index(before[1]), pair)

    def test_minor_classes_are_mixed_in(self):
        for way in ("first", "added"):
            with self.subTest(way):
                self.assertLessEqual(max(found[way]["most"] for found in self.new.values()), search.CROWDED)
                self.assertGreater(self.total(self.new, way, "mixed"), 0.8 * self.total(self.new, way, "minor"))
                self.assertLess(self.total(self.old, way, "mixed"), 0.3 * self.total(self.old, way, "minor"))
                # Economics and Psychology ask for about 15 classes over 11 quarters, so some quarters have none to give.
                long = {pair: found for pair, found in self.new.items() if routes.PROGRAMS[pair[0]]["minimum"] > 64}
                self.assertEqual(len({major for major, _ in long}), 9)
                self.assertLessEqual(self.total(long, way, "bare"), len(long) // 4)
                self.assertGreater(self.total(self.old, way, "bare"), 15)


class RulesTest(unittest.TestCase):
    """The trades themselves, on small made-up schedules."""
    TERMS = ("Fall 2026", "Winter 2027", "Spring 2027")
    KINDS = {**dict.fromkeys("ABC", "major"), **dict.fromkeys("MNO", "minor"), **dict.fromkeys("XYZ", "ge")}

    def mix(self, rows, ready=lambda *_: True, cap=12, **options):
        rows = dict(zip(self.TERMS, rows))
        # Single letters stand in for lower-division class codes.
        named = lambda q: [f"T 00{c}" for c in q]  # noqa: E731
        kinds = {f"T 00{c}": k for c, k in self.KINDS.items()}
        options = {k: [f"T 00{c}" for c in v] if k == "priority" else {t: named(q) for t, q in v.items()} if k == "fixed" else v
                   for k, v in options.items()}
        out = search.mix(self.TERMS, {t: named(q) for t, q in rows.items()}, dict.fromkeys(kinds, 4), cap,
                         lambda c, t, earlier, now: ready(c[-1], t, {e[-1] for e in earlier}), kinds, **options)
        return ["".join(sorted(c[-1] for c in out[t])) for t in self.TERMS]

    def test_one_of_each(self):
        self.assertEqual({"".join(sorted(self.KINDS[c][0] + self.KINDS[c][1] for c in q))
                          for q in self.mix(["ABC", "MNO", "XYZ"])}, {"gemami"})

    def test_prerequisites_and_priority_hold(self):
        # O needs M and N in earlier quarters, so it can't move ahead of either.
        out = self.mix(["ABC", "MNX", "OYZ"], lambda c, t, earlier: c != "O" or {"M", "N"} <= earlier)
        when = {c: i for i, q in enumerate(out) for c in q}
        self.assertLess(max(when["M"], when["N"]), when["O"])
        # Prep classes never end later than they did.
        self.assertEqual(self.mix(["ABC", "MNO", "XYZ"], priority="ABC")[0], "ABC")

    def test_locks_and_closed_quarters_hold(self):
        out = self.mix(["ABC", "MNO", "XYZ"], fixed={"Winter 2027": "MNO"})
        self.assertTrue(set("MNO") <= set(out[1]))
        out = self.mix(["ABC", "MNO", "XYZ"], closed={"Winter 2027"})
        self.assertEqual(out[1], "MNO")

    def test_a_posted_quarter_only_takes_classes_it_offers(self):
        out = self.mix(["ABC", "MNO", "XYZ"], allowed=lambda c, t: t != "Fall 2026" or c[-1] in "ABC")
        self.assertEqual(out[0], "ABC")


class MinorPageTest(unittest.TestCase):
    def test_no_plan_yet(self):
        """The first plan already has the minor's classes in it."""
        self.assertIn("mathematics", minors.ids())
        plan = dict(history=[], quarters={t: [] for t in engine.TERMS})
        profile = {**state.DEFAULT_PROFILE, "ready": True, "minor": "mathematics"}
        for route in engine.make_routes(plan, profile)["routes"]:
            result = look(plan, profile, route["quarters"])
            self.assertEqual((result["left"], result["broken"]), ([], []))
            self.assertLessEqual(result["most"], search.CROWDED)


if __name__ == "__main__":
    unittest.main()
