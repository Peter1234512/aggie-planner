"""Executable examples for the degree planner. No HTTP layer or seed required."""

from copy import deepcopy
from unittest import TestCase

from backend.degree import evaluate

FALL, WINTER, SPRING = TERMS = ["Fall 2026", "Winter 2027", "Spring 2027"]


def history(code, grade=None, status="completed"):
    return {"course": code, "status": status, "grade": grade}


def rule(kind, courses=None, **fields):
    return {"id": kind, "kind": kind, "label": kind, "area": "major",
            "courses": courses or [], **fields}


class DegreeTests(TestCase):
    def setUp(self):
        self.courses = {c: {"units": i, "offered": TERMS, "prereq": None}
                        for c, i in zip("ABCDE", [4, 5, 3, 4, 2])}
        self.courses["B"]["prereq"] = {"course": "A", "min_grade": "C-"}
        self.catalog = {
            "terms": TERMS, "courses": self.courses,
            "rules": [rule("required", ["A", "B"]), rule("any", ["A", "C"]),
                      rule("pick", ["C", "D", "E"], target=2, area="college"),
                      rule("units", target=12, area="university"),
                      rule("review", note="Confirm the residency exception.")],
        }

    def assess(self, records=(), quarters=None):
        return evaluate(self.catalog, {"history": records, "quarters": quarters or {}})

    def test_quarter_order_is_not_mapping_order_and_future_never_proves_past(self):
        result = self.assess(quarters={WINTER: ["B"], FALL: ["A"]})
        self.assertEqual(result["issues"][0]["status"], "conditional")
        self.assertIn(FALL, result["issues"][0]["message"])
        self.assertEqual(result["requirements"][0]["status"], "planned")
        self.assertEqual(result["units"]["by_term"], {FALL: 4, WINTER: 5, SPRING: 0})
        result = self.assess(quarters={WINTER: ["A"], FALL: ["B"]})
        self.assertEqual(result["issues"][0]["status"], "missing")
        self.assertEqual(result["requirements"][0]["status"], "review")

    def test_grade_threshold_and_unknown_evidence(self):
        for grade, expected in (("A", None), ("C-", None), ("D+", "missing"),
                                (None, "review"), ("P", "review"), ("F", "missing")):
            with self.subTest(grade=grade):
                result = self.assess([history("A", grade)], {FALL: ["B"]})
                states = [issue["status"] for issue in result["issues"] if issue["course"] == "B"]
                self.assertEqual(states, [expected] if expected else [])
                self.assertEqual(result["units"]["completed"], 0 if grade == "F" else 4)

    def test_nested_all_any_and_review_fallback(self):
        self.courses["D"]["prereq"] = {"all": [
            {"course": "A"}, {"any": [{"course": "B"}, {"course": "C"}]}
        ]}
        for completed, expected in (("AC", []), ("AB", []), ("BC", ["missing"]), ("A", ["missing"])):
            with self.subTest(completed=completed):
                result = self.assess([history(c) for c in completed], {FALL: ["D"]})
                self.assertEqual([i["status"] for i in result["issues"]], expected)
        self.courses["D"]["prereq"] = {"any": [{"course": "A"}, {"review": "Check placement."}]}
        self.assertEqual(self.assess([history("A")], {FALL: ["D"]})["issues"], [])
        issue = self.assess(quarters={FALL: ["D"]})["issues"][0]
        self.assertEqual(issue["status"], "review")
        self.assertIn("Check placement", issue["message"])

    def test_same_quarter_requires_explicit_concurrency_in_either_order(self):
        for allowed, expected in ((True, "conditional"), (False, "missing")):
            self.courses["B"]["prereq"]["concurrent"] = allowed
            for order in (["B", "A"], ["A", "B"]):
                result = self.assess(quarters={FALL: order})
                self.assertEqual(result["issues"][0]["status"], expected)
                self.assertIn("C-", result["issues"][0]["message"])

    def test_unresolved_dependency_propagates_across_and_within_terms(self):
        self.courses["C"]["prereq"] = {"course": "B", "concurrent": True}
        self.courses["D"]["prereq"] = {"course": "C"}
        result = self.assess(quarters={FALL: ["C", "B"], WINTER: ["D"]})
        self.assertEqual({i["course"]: i["status"] for i in result["issues"]},
                         {"B": "missing", "C": "review", "D": "review"})

    def test_work_in_progress_is_conditional_and_separate_from_earned_credit(self):
        result = self.assess([history("A", status="in_progress")], {FALL: ["B"]})
        self.assertEqual(result["units"]["completed"], 0)
        self.assertEqual(result["units"]["in_progress"], 4)
        self.assertEqual(result["units"]["planned"], 5)
        self.assertEqual(result["requirements"][0]["planned"], 2)
        self.assertEqual(result["requirements"][0]["completed"], 0)
        self.assertEqual(result["issues"][0]["status"], "conditional")
        self.assertIn("in progress", result["issues"][0]["message"])

    def test_pick_cap_one_count_per_rule_and_independent_total_units(self):
        result = self.assess([history("C"), history("E")], {FALL: ["A", "D", "D"]})
        required, any_one, pick, units, review = result["requirements"]
        self.assertEqual(required["remaining"], ["B"])
        self.assertEqual(any_one["counted"], ["C"])  # Earned beats plan order.
        self.assertEqual((pick["completed"], pick["planned"], pick["status"]), (2, 0, "completed"))
        self.assertEqual((units["completed"], units["planned"], units["status"]), (5, 8, "planned"))
        self.assertEqual(result["coverage"]["college"]["completed"], 1)
        self.assertEqual(result["coverage"]["university"]["planned"], 1)
        self.assertEqual(review["status"], "review")
        self.assertIn("residency", review["detail"])
        self.assertIn("only once", result["issues"][0]["message"])

    def test_pick_and_unit_boundaries(self):
        self.catalog["rules"].append(rule("units", ["C", "D"], target=7, id="subset"))
        result = self.assess([history("C")], {FALL: ["A"]})
        self.assertEqual(result["requirements"][2]["status"], "remaining")
        self.assertEqual(result["requirements"][-1]["planned"], 0)
        result = self.assess([history("C")], {WINTER: ["D"]})
        self.assertEqual(result["requirements"][2]["status"], "planned")
        self.assertEqual(result["requirements"][-1]["status"], "planned")
        result = self.assess([history("C"), history("D"), history("A"), history("E")])
        self.assertEqual(result["requirements"][3]["status"], "completed")
        self.assertEqual(result["requirements"][-1]["completed"], 7)

    def test_unverified_offering_never_turns_into_confirmed_unavailability(self):
        self.courses["A"].pop("offered")
        result = self.assess(quarters={FALL: ["A"]})
        self.assertEqual(result["requirements"][1]["status"], "planned")
        self.assertEqual(result["issues"][0]["status"], "review")
        self.assertIn("unverified", result["issues"][0]["message"])

    def test_invalid_prerequisites_surface_even_off_plan(self):
        for bad in ({"all": []}, {"course": "X"}, {"course": "C", "concurrent": 1},
                    {"course": "C", "min_grade": "Q"}, {"any": [None, {"course": "C"}]},
                    {"review": ""}, {"course": "C", "all": []}, {"maybe": "D"}):
            with self.subTest(bad=bad):
                self.courses["B"]["prereq"] = bad
                self.assertEqual(self.assess()["issues"][0]["term"], "Catalog")

    def test_unavoidable_cycles_and_legitimate_alternatives(self):
        self.courses["A"]["prereq"] = {"course": "B"}
        self.assertIn("cycle", self.assess()["issues"][0]["message"])
        self.courses["A"]["prereq"] = {"any": [{"course": "B"}, {"course": "C"}]}
        self.assertEqual(self.assess()["issues"], [])
        self.courses["A"]["prereq"] = {"course": "B", "concurrent": True}
        self.courses["B"]["prereq"]["concurrent"] = True
        self.assertEqual(self.assess()["issues"], [])

    def test_invalid_rules_cannot_pass_vacuously(self):
        for bad in (rule("any"), rule("pick", ["A", "A"], target=2), rule("required", ["X"]),
                    rule("pick", ["A"], target=2), rule("units", target=0), rule("unsupported"),
                    rule("any", ["A"], target=2), None, {}):
            with self.subTest(bad=bad):
                self.catalog["rules"] = [bad]
                self.assertEqual(self.assess([history("A")])["requirements"][0]["status"], "review")

    def test_supported_version_produces_positive_evidence(self):
        self.catalog["rule_version"] = 1
        result = self.assess([history("A", "B+")], {FALL: ["B"]})
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["checks"][0]["status"], "met")
        self.assertIn("Completed A with B+", result["checks"][0]["message"])
        self.catalog["rule_version"] = 2
        result = self.assess([history("A", "B+")], {FALL: ["B"]})
        self.assertTrue(all(row["status"] == "review" for row in result["requirements"]))
        self.assertEqual(result["checks"][0]["status"], "review")

    def test_malformed_course_and_offering_metadata_require_review(self):
        self.courses["A"] = None
        self.courses["C"]["offered"] = None
        result = self.assess(quarters={FALL: ["A", "C"]})
        self.assertEqual(result["units"]["planned"], 3)
        self.assertTrue(all(i["status"] == "review" for i in result["issues"]))

    def test_recurring_history_exceptions_and_foreign_terms_stay_visible(self):
        plan = {"history": [history("A"), history("A"), history("X")],
                "quarters": {"Fall 2010": ["D"]}, "exceptions": ["Transfer credit pending."]}
        before = deepcopy((self.catalog, plan))
        result = evaluate(self.catalog, plan)
        self.assertEqual((self.catalog, plan), before)
        self.assertEqual(result["units"]["completed"], 4)
        self.assertEqual(result["units"]["planned"], 0)
        self.assertEqual(len(result["issues"]), 4)
        self.assertTrue(all(i["status"] == "review" for i in result["issues"]))

    def test_every_end_date_in_the_catalog_can_be_read(self):
        from backend.degree import term_rank
        from planner_app import engine

        self.assertEqual(term_rank("Summer Session 1 2027"), term_rank("Summer 2027"))
        ends = {c["unavailableFrom"] for c in engine.CATALOG["courses"].values() if c.get("unavailableFrom")}
        self.assertTrue(all(term_rank(end) > 0 for end in ends))
