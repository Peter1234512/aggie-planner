import unittest
from itertools import product

from backend.solver import solve


def meeting(start, end, days=(0,), kind="Lecture"):
    return {"kind": kind, "section": "01", "days": list(days),
            "start": start, "end": end, "location": "Room 1"}


def bundle(name, *meetings):
    return {"id": name, "meetings": list(meetings)}


def block(start, end, days=(0,)):
    return {"label": "Work", "start": start, "end": end, "days": list(days)}


def run(offerings, blocked=None, preferences=None, **kwargs):
    return solve(list(offerings), offerings, blocked or [], preferences or {}, **kwargs)


def ids(result):
    return [tuple(b["id"] for b in item["bundles"]) for item in result["schedules"]]


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.a = bundle("A1", meeting(500, 550, [0, 2, 4]))

    def test_touching_endpoints_are_allowed_on_both_sides(self):
        before = bundle("B1", meeting(450, 500))
        after = bundle("C1", meeting(550, 600))
        result = run({"A": [self.a], "B": [before], "C": [after]},
                     [block(600, 630), block(400, 450)])
        self.assertEqual(result["status"], "complete")
        self.assertEqual(ids(result), [("A1", "B1", "C1")])
        self.assertEqual(result["schedules"][0]["metrics"],
                         {"days": 3, "gaps": 0, "earliest": 450})

    def test_overlap_on_last_day_and_only_that_day(self):
        for start, end in [(549, 600), (490, 501), (530, 531), (500, 550), (499, 551)]:
            with self.subTest(start=start, end=end):
                other = bundle("B1", meeting(start, end, [1, 4]))
                result = run({"A": [self.a], "B": [other]})
                self.assertEqual(result["status"], "infeasible")
                self.assertIn("Friday", result["messages"][0])
                other["meetings"][0]["days"] = [1]
                self.assertEqual(run({"A": [self.a], "B": [other]})["found"], 1)

    def test_block_conflicts_with_required_lab(self):
        a = bundle("A1", meeting(500, 550), meeting(540, 600, [2, 4], "Lab"))
        result = run({"A": [a]}, [block(590, 620, [4])])
        self.assertEqual(result["status"], "infeasible")
        self.assertIn("Work", result["messages"][0])
        self.assertIn("Friday", result["messages"][0])

    def test_linked_meetings_stay_together(self):
        lecture = meeting(480, 530)
        early = bundle("A1", lecture, meeting(540, 590, [1], "Lab"))
        late = bundle("A2", lecture, meeting(600, 650, [1], "Lab"))
        other = bundle("B1", meeting(530, 590, [1]))
        result = run({"A": [early, late], "B": [other]})
        self.assertEqual(ids(result), [("A2", "B1")])
        self.assertEqual(result["schedules"][0]["bundles"][0]["meetings"], late["meetings"])

    def test_internal_overlap_rejects_entire_bundle(self):
        impossible = bundle("A1", meeting(550, 610), meeting(600, 650, [0, 3], "Lab"))
        result = run({"A": [impossible]})
        self.assertEqual(result["status"], "infeasible")
        self.assertIn("linked", result["messages"][0])

    def test_missing_data_does_not_prove_impossibility(self):
        for uncertain in [meeting(None, None), meeting(500, None), meeting(510, 600, [])]:
            tba = bundle("A2", meeting(550, 600), uncertain)
            result = run({"A": [self.a, tba]}, [block(500, 520)])
            self.assertEqual(result["status"], "missing_data")
            self.assertEqual(result["found"], 0)
            known = run({"A": [self.a, tba]})
            self.assertEqual(known["status"], "complete")
            self.assertIn("unconfirmed", known["messages"][0])
            self.assertEqual(ids(known), [("A1",)])
        self.assertEqual(solve(["A"], {}, [], {})["status"], "missing_data")
        self.assertEqual(run({"A": []})["status"], "missing_data")

    def test_independent_proof_of_infeasibility_with_missing_other_course(self):
        result = run({"A": [self.a], "B": []}, [block(500, 550)])
        self.assertEqual(result["status"], "infeasible")

    def test_stable_ties_even_when_options_are_reversed(self):
        alternatives = [bundle(name, meeting(630, 680)) for name in "ZBA"]
        first = run({"A": alternatives}, limit=2)
        self.assertEqual(first, run({"A": alternatives[::-1]}, limit=2))
        self.assertEqual(first["found"], 3)
        self.assertEqual(ids(first), [("A",), ("B",)])
        self.assertEqual(first["status"], "complete")

    def test_weights_change_preferred_choice_and_explain_score(self):
        options = [
            bundle("A", meeting(480, 530), meeting(610, 660)),
            bundle("B", meeting(600, 650), meeting(680, 730, [1])),
            bundle("C", meeting(660, 710), meeting(750, 800, [0, 1])),
        ]
        for goal, expected in [("days", "A"), ("gaps", "B"), ("later", "C")]:
            weights = dict.fromkeys(["days", "gaps", "later"], 0)
            weights[goal] = 5
            result = run({"course": options}, preferences=weights)
            self.assertEqual(ids(result)[0], (expected,))
            best = result["schedules"][0]
            self.assertEqual(best["score"], best["contributions"][goal])
        for weights in product(range(6), repeat=3):
            prefs = dict(zip(["days", "gaps", "later"], weights))
            result = run({"A": [bundle("A", meeting(660, 720))]}, preferences=prefs)
            item = result["schedules"][0]
            self.assertEqual(item["score"], 100)
            self.assertAlmostEqual(sum(item["contributions"].values()), 100 if any(weights) else 0)

    def test_search_limit_before_or_after_valid_leaf_and_exact_limit(self):
        options = {"A": [self.a], "B": [bundle("B1", meeting(600, 650)),
                                           bundle("B2", meeting(660, 700))]}
        for cap, status, found in [(1, "partial", 0), (2, "partial", 1), (3, "complete", 2)]:
            result = run(options, max_nodes=cap)
            self.assertEqual((result["status"], result["visited"], result["found"]),
                             (status, cap, found))

    def test_against_independent_exhaustive_minute_sets(self):
        # This deliberately uses neither the solver's day expansion nor its overlap test.
        courses = {
            "A": [self.a, bundle("A2", meeting(600, 650), meeting(550, 620, [3], "Lab"))],
            "B": [bundle("B1", meeting(550, 600)), bundle("B2", meeting(530, 600, [4])),
                  bundle("B3", meeting(570, 620, [3]))],
            "C": [bundle("C1", meeting(590, 625)), bundle("C2", meeting(620, 670, [3])),
                  bundle("C3", meeting(700, 750, [1]))],
        }
        blocked = block(735, 740, [1])

        def minutes(m):
            return {(d, t) for d in m["days"] for t in range(m["start"], m["end"])}

        expected = set()
        for combo in product(*courses.values()):
            occupied = [minutes(blocked)] + [minutes(m) for b in combo for m in b["meetings"]]
            if len(set.union(*occupied)) == sum(map(len, occupied)):
                expected.add(tuple(b["id"] for b in combo))
        result = run(courses, [blocked], limit=20)
        self.assertGreater(len(expected), 1)
        self.assertEqual(set(ids(result)), expected)
        self.assertEqual(result["found"], len(expected))
        self.assertEqual(ids(run(courses, [blocked], limit=2)), ids(result)[:2])

    def test_invalid_inputs_and_bounds(self):
        invalid = [
            ([], {}, [], {}), (["A", "A"], {}, [], {}), (list("abcdefghi"), {}, [], {}),
            (["A"], {}, [block(600, 500)], {}), (["A"], {}, [block(1, 2)] * 17, {}),
            (["A"], {}, [block(600, 700, [])], {}), (["A"], {}, [], {"days": 6}),
            (["A"], {}, [], {"days": True}), (["A"], {}, [], {"unknown": 3}),
            (["A"], {"A": [self.a, self.a]}, [], {}), (["A"], {"A": [bundle("A")]}, [], {}),
            (["A"], {"A": [self.a] * 49}, [], {}),
        ]
        for m in [meeting(-1, 2), meeting(500, 500), meeting(499, 1441),
                  meeting(1, 2, [5]), meeting(1, 2, [0, 0]), meeting("TBA", 600)]:
            invalid.append((["A"], {"A": [bundle("bad", m)]}, [], {}))
        for values in invalid:
            with self.subTest(values=values), self.assertRaises(ValueError):
                solve(*values)
        for kwargs in [{"limit": 0}, {"limit": 21}, {"max_nodes": 0}, {"max_nodes": 250001}]:
            with self.assertRaises(ValueError):
                run({"A": [self.a]}, **kwargs)
