"""The fastest switch path: hand-checked schedules, then the real catalog.

Order of what "fastest" means: the earliest quarter you can apply, then the
earliest graduation, then fewer planned units, then fewer wasted courses.
"""
import re
from unittest import TestCase

from backend.routes import CS, CSE, DS, STA_BS, generate, speed
from backend.search import schedule
from backend.seed import CATALOG, DEMO, empty_draft


def quarter_of(result):
    return {c: i for i, ids in enumerate(result.values()) for c in ids}


def needs(table):
    """ready() for prerequisites that must come in an earlier quarter."""
    def ready(code, term, earlier, same):
        return all(p in earlier for p in table.get(code, ()))
    return ready


class GreedyCounterexample(TestCase):
    """Greedy takes the petition courses first and has to wait for C's prerequisites.

    Two 4-unit courses fit in a quarter (cap 8). A, B and C are petition
    courses. C needs X and Y first. F1-F3 are other required courses. Greedy
    ranks petition courses first, then by name, so it fills Fall with A and
    B, then reaches X and Y only after the fillers:

        greedy:  Q0 A B | Q1 F1 F2 | Q2 F3 X | Q3 Y | Q4 C      prep done Q4, finish Q4
        fastest: Q0 X Y | Q1 A C   | Q2 B F1 | Q3 F2 F3         prep done Q2, finish Q3

    Q2 is the best possible: five courses (A, B, C, X, Y) need three
    quarters at two per quarter. Q3 is the best finish: 32 units at 8 per
    quarter is four quarters.
    """
    terms = ["Q0", "Q1", "Q2", "Q3", "Q4", "Q5"]
    loads = dict.fromkeys(["A", "B", "C", "X", "Y", "F1", "F2", "F3"], 4)
    ready = staticmethod(needs({"C": ["X", "Y"]}))

    def test_greedy_alone_is_slow(self):
        result, info = schedule(self.terms, self.loads, 8, self.ready, priority={"A", "B", "C"}, limit=1)
        dates = quarter_of(result)
        self.assertEqual(dates["C"], 4)
        self.assertEqual(info["status"], "best_found")
        self.assertIn("Search limit reached", info["detail"])

    def test_search_finds_and_proves_the_fastest(self):
        result, info = schedule(self.terms, self.loads, 8, self.ready, priority={"A", "B", "C"})
        dates = quarter_of(result)
        self.assertEqual(info["status"], "optimal")
        self.assertEqual(max(dates[c] for c in "ABC"), 2)
        self.assertEqual(max(dates.values()), 3)
        self.assertLess(dates["X"], dates["C"])
        self.assertLess(dates["Y"], dates["C"])
        for q in result.values():
            self.assertLessEqual(sum(self.loads[c] for c in q), 8)

    def test_locked_course_and_break_are_respected(self):
        # Lock F1 into Q0 and take Q1 off. Still optimal: X, Y can't both
        # fit with F1 in Q0, so C waits until Q3 (after Q2 for X or Y).
        result, info = schedule(self.terms, self.loads, 8, self.ready, priority={"A", "B", "C"},
                                fixed={"Q0": ["F1"]}, breaks=["Q1"])
        dates = quarter_of(result)
        self.assertEqual(info["status"], "optimal")
        self.assertEqual(dates["F1"], 0)
        self.assertFalse(result["Q1"])
        self.assertEqual(max(dates[c] for c in "ABC"), 3)


class ApplyFirst(TestCase):
    def test_applying_sooner_beats_graduating_sooner(self):
        # One 4-unit course per quarter. L1 is only offered in Q0 and Q2, then
        # L2 and L3 follow in order. Taking petition course P in Q0 means
        # applying a quarter sooner but finishing in Q4, not Q3. Applying
        # sooner comes first.
        terms = ["Q0", "Q1", "Q2", "Q3", "Q4"]
        loads = dict.fromkeys(["P", "L1", "L2", "L3"], 4)
        table = {"L2": ["L1"], "L3": ["L2"]}

        def ready(code, term, earlier, same):
            return (code != "L1" or term in ("Q0", "Q2")) and all(p in earlier for p in table.get(code, ()))

        result, info = schedule(terms, loads, 4, ready, priority={"P"})
        dates = quarter_of(result)
        self.assertEqual(info["status"], "optimal")
        self.assertEqual(dates["P"], 0)
        self.assertEqual(max(dates.values()), 4)

    def test_summer_prep_counts_like_spring_when_both_apply_in_fall(self):
        # Grades from Spring or Summer both lead to a Fall application, so
        # the tie goes to graduating sooner: P in Summer lets A start in
        # Spring and B finish in Fall. P in Spring would push A to Winter.
        terms = ["Spring", "Summer", "Fall", "Winter", "Spring 2"]
        loads = dict.fromkeys(["P", "A", "B"], 4)

        def ready(code, term, earlier, same):
            if code == "A":
                return term in ("Spring", "Winter")
            return code != "B" or "A" in earlier

        regular = [0, 2, 3, 4]

        def apply_after(last):
            return next((k for k in regular if k > last), len(terms))

        plain, _ = schedule(terms, loads, 4, ready, priority={"P"})
        self.assertEqual(quarter_of(plain)["P"], 0)
        result, info = schedule(terms, loads, 4, ready, priority={"P"}, apply_after=apply_after)
        dates = quarter_of(result)
        self.assertEqual(info["status"], "optimal")
        self.assertEqual(dates, {"A": 0, "P": 1, "B": 2})

    def test_speed_orders_units_then_wasted_courses(self):
        def route(apply, degree, units, kept):
            term = lambda t: dict(term=t, status="conditional")
            return dict(milestones=dict(apply=term(apply), degree=term(degree)), plannedUnits=units, kept=kept)

        routes = [route("Fall 2027", "Spring 2030", 120, ["X"]), route("Fall 2027", "Spring 2030", 120, []),
                  route("Fall 2027", "Spring 2030", 116, ["X", "Y"]), route("Fall 2027", "Winter 2030", 140, []),
                  route("Spring 2027", "Spring 2031", 180, ["X"])]
        ranked = sorted(routes, key=speed)
        self.assertEqual([(r["milestones"]["apply"]["term"], r["plannedUnits"], len(r["kept"])) for r in ranked],
                         [("Spring 2027", 180, 1), ("Fall 2027", 140, 0), ("Fall 2027", 116, 2),
                          ("Fall 2027", 120, 0), ("Fall 2027", 120, 1)])


class AgainstBruteForce(TestCase):
    def test_random_cases_match_every_possible_placement(self):
        """Prerequisites, same-quarter co-requisites, seasons, unit minimums, breaks and locks."""
        import itertools
        import random

        for seed in range(60):
            rnd = random.Random(seed)
            names = [f"C{i}" for i in range(rnd.randint(5, 7))]
            loads = {c: rnd.choice([2, 3, 4, 4, 5]) for c in names}
            terms = ["Q0", "Q1", "Q2", "Q3"]
            cap = rnd.choice([8, 9, 10, 12])
            rules = {}
            for i, c in enumerate(names):
                if i and rnd.random() < 0.5:
                    rules[c] = (rnd.choice([all, any]), rnd.sample(names[:i], min(i, 2)), rnd.random() < 0.3)
            season = {c: rnd.choice([None, None, 0, 1]) for c in names}
            minimum = {c: rnd.choice([0, 0, 0, 6]) for c in names}
            breaks = [t for t in terms[1:] if rnd.random() < 0.15]
            priority = set(rnd.sample(names, 2))
            pin = rnd.choice(names) if rnd.random() < 0.3 else None
            fixed = {rnd.choice([t for t in terms if t not in breaks]): [pin]} if pin else {}

            def ready(c, t, earlier, same, season=season, minimum=minimum, rules=rules):
                if season[c] is not None and terms.index(t) % 2 != season[c]:
                    return False
                if sum(loads[d] for d in earlier) < minimum[c]:
                    return False
                if c not in rules:
                    return True
                test, needs, together = rules[c]
                return test(p in earlier or (together and p in same) for p in needs)

            def apply_after(last):
                return next((k for k in (0, 1, 3) if k > last and terms[k] not in breaks), 4)

            truth = None
            movable = [c for c in names if c != pin]
            slots = [i for i, t in enumerate(terms) if t not in breaks]
            for combo in itertools.product(slots, repeat=len(movable)):
                where = dict(zip(movable, combo))
                if pin:
                    where[pin] = terms.index(next(iter(fixed)))
                if any(sum(loads[c] for c, j in where.items() if j == i) > cap for i in range(4)):
                    continue
                if all(ready(c, terms[i], {d for d, j in where.items() if j < i},
                             [d for d, j in where.items() if j == i]) for c, i in where.items()):
                    prep = max(where[c] for c in priority)
                    key = (apply_after(prep), max(where.values()), prep)
                    truth = key if truth is None else min(truth, key)
            result, info = schedule(terms, loads, cap, ready, fixed=fixed, breaks=breaks, priority=priority,
                                    apply_after=apply_after, limit=10 ** 6)
            with self.subTest(seed=seed):
                if truth is None:
                    self.assertIsNone(result)
                    self.assertEqual(info["status"], "infeasible")
                else:
                    dates = quarter_of(result)
                    prep = max(dates[c] for c in priority)
                    finish = max(i for i, t in enumerate(terms) if result[t])
                    self.assertEqual((apply_after(prep), finish, prep), truth)
                    self.assertEqual(info["status"], "optimal")


class RealCatalog(TestCase):
    def setUp(self):
        self.goals = dict(current=CS, targets=[CSE], year=CATALOG["year"], load=16, start="Winter 2027",
                          graduation="Spring 2030", lockedCourses=[], lockedTerms=[])

    def test_fastest_route_beats_the_old_greedy_for_cs_to_cse(self):
        # Hand-checked against the previous generator: its "Preparation first"
        # route applied in Winter 2028 and finished in Winter 2031.
        result = generate(CATALOG, empty_draft()["plan"], self.goals)
        cse = next(c for c in result["comparisons"] if c["id"] == CSE)
        routes = [r for r in result["routes"] if r["major"] == CSE]
        self.assertEqual(routes[0]["id"], cse["recommended"])
        self.assertTrue(routes[0]["fastest"])
        self.assertEqual(cse["fastest"]["apply"], "Winter 2028")
        self.assertEqual(cse["fastest"]["finish"], "Fall 2030")
        early = next(r for r in routes if r["id"].endswith("early"))
        self.assertEqual(early["finishTerm"], "Fall 2030")
        self.assertEqual(early["search"]["status"], "optimal")
        self.assertEqual([speed(r) for r in routes], sorted(speed(r) for r in routes))

    def test_summary_reads_like_the_request(self):
        result = generate(CATALOG, DEMO["draft"]["plan"], {**self.goals, "current": DS, "targets": [CS]})
        cs = next(c for c in result["comparisons"] if c["id"] == CS)
        text = cs["fastest"]["text"]
        self.assertRegex(text, r"^Earliest you can apply: (Winter|Spring|Fall) \d{4}\. "
                               r"Courses needed first: [A-Z]{2,4} \d{3}[A-Z]?(, [A-Z]{2,4} \d{3}[A-Z]?)*\. "
                               r"Graduation: (Winter|Spring|Summer|Fall) \d{4} \([+\u2212]\d+ quarters?\)\.$")
        # CS preparation is MAT 021A-B, ECS 020 and one ECS series. The demo
        # student has all but ECS 036C.
        self.assertEqual(cs["fastest"]["needed"], ["ECS 036C"])
        self.assertEqual(cs["fastest"]["goal"], "Spring 2030")
        # Statistics preparation includes MAT 021C, which the demo student is
        # taking now, so it is listed first.
        stats = generate(CATALOG, DEMO["draft"]["plan"], {**self.goals, "current": DS, "targets": [STA_BS]})
        self.assertEqual(stats["comparisons"][1]["fastest"]["needed"][0], "MAT 021C")
        stay = result["comparisons"][0]
        self.assertTrue(stay["fastest"]["text"].startswith("You're already in this major. Graduation:"))

    def test_what_counts_and_what_wont(self):
        plan = DEMO["draft"]["plan"]
        plan = {**plan, "history": plan["history"] + [
            dict(course="VEN 003", grade="A", status="completed", term="Fall 2026"),
            dict(course="MUS 010", grade="B", status="completed", term="Fall 2026")]}
        result = generate(CATALOG, plan, {**self.goals, "current": DS, "targets": [CS]})
        fastest = next(c for c in result["comparisons"] if c["id"] == CS)["fastest"]
        for code in ("ECS 036A", "ECS 036B", "ECS 020", "MAT 021A", "MAT 021B", "MAT 021C"):
            self.assertIn(code, fastest["counts"])
        wont = {w["course"]: w["ge"] for w in fastest["wont"]}
        self.assertIn("VEN 003", wont)
        self.assertTrue(wont["VEN 003"], "VEN 003 still counts for GE")
        self.assertNotIn("VEN 003", fastest["counts"])

    def test_compared_majors_are_sorted_by_speed(self):
        result = generate(CATALOG, DEMO["draft"]["plan"],
                          {**self.goals, "current": DS, "targets": ["computer-engineering-bs", STA_BS, CS,
                                                                    "applied-mathematics-bs"]})
        ids = [c["id"] for c in result["comparisons"]]
        self.assertEqual(ids[0], DS)
        self.assertEqual(ids[-1], "applied-mathematics-bs", "majors without a modeled route go last")
        speeds = [c["speed"] for c in result["comparisons"][1:] if "speed" in c]
        self.assertEqual(len(speeds), 3)
        self.assertEqual(speeds, sorted(speeds))

    def test_unknown_apply_date_says_ask_an_advisor(self):
        result = generate(CATALOG, empty_draft()["plan"], {**self.goals, "targets": ["applied-mathematics-bs"]})
        math = next(c for c in result["comparisons"] if c["id"] == "applied-mathematics-bs")
        self.assertTrue(re.match(r"Earliest you can apply: not known yet\. Ask an advisor\.", math["fastest"]["text"]))
