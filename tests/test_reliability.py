"""Cross-screen regressions. All records are fictional and stay in memory."""
from copy import deepcopy
from unittest import TestCase

from pydantic import ValidationError

from backend import api, routes
from backend.seed import CATALOG, CS, TERMS, empty_draft

A, B, C, D = ("MAT 021" + x for x in "ABCD")
FALL, WINTER, SPRING = TERMS[:3]
STATS = routes.STA_BS


def done(grade="C-", course=A, term=FALL, **fields):
    return dict(course=course, grade=grade, term=term, status="completed", **fields)


def exam(name="Calculus AB", score=4, **changes):
    return dict({"name": name, "score": score, "posted": True, "year": 2026}, **changes)


def check(records=(), code=B, term=WINTER, current=CS, **plan):
    data = api.Plan(history=list(records), quarters={}, **plan)
    request = api.Lookup(plan=data, courses=[code], term=term, current=current)
    return api.lookup(request)[0]


class ReliabilityTests(TestCase):
    def test_all_four_calculus_branches_and_exact_floors(self):
        for course, grade, low in ((A, "C-", "D+"), ("MAT 021AH", "C-", "D+"),
                                   ("MAT 017A", "B", "B-"), ("MAT 019A", "B", "B-")):
            with self.subTest(course=course):
                good = check([done(grade, course)])
                self.assertEqual(good["status"], "met")
                self.assertIn(course, good["message"])
                self.assertEqual(check([done(low, course)])["status"], "missing")
        self.assertEqual(check([done("D+"), done("B", "MAT 017A")])["status"], "met")
        self.assertEqual(check([done(None)])["status"], "review")
        self.assertEqual(check([done("P")])["status"], "review")
        self.assertIn("Retake MAT 021A", check([done("D+")])["message"])

    def test_delayed_grades_and_concurrency(self):
        record = [done("A", gradePostedTerm=WINTER)]
        self.assertEqual(check(record)["status"], "missing")
        self.assertEqual(check(record, term=SPRING)["status"], "met")
        self.assertEqual(check([done(term=WINTER)])["status"], "missing")
        with self.assertRaises(ValidationError):
            api.History(**done(term=SPRING, gradePostedTerm=FALL))

    def test_posted_exam_evidence_is_branch_specific(self):
        self.assertEqual(check(exams=[exam()])["status"], "met")
        # Unposted credit is planned as expected, so it's conditional instead of "take MAT 021A".
        self.assertEqual(check(exams=[exam(posted=False)])["status"], "conditional")
        self.assertEqual(check(exams=[exam(score=3)])["status"], "missing")
        self.assertNotEqual(check(code="ECS 020", exams=[exam()])["status"], "met")
        self.assertEqual(check(code="ENL 003", exams=[exam("English Language and Composition")])["status"], "met")

    def test_course_version_and_projection_metadata(self):
        old = check(code="ECS 036B", term=FALL)
        new = check(code="ECS 036B", term=WINTER)
        self.assertIn("ECS 030", old["message"])
        self.assertNotIn("ECS 030", new["message"])
        self.assertIn("before Winter 2027", old["effective"])
        self.assertIn(WINTER, new["effective"])
        future = check([done()], term="Fall 2028")
        self.assertTrue(future["projected"])
        self.assertTrue(future["ruleVersion"])
        self.assertTrue(future["source"].startswith("https://catalog.ucdavis.edu/"))

    def test_permissions_are_scoped_and_cannot_create_graduation_units(self):
        auth = dict(course=A, kind="placement", term=WINTER, note="Verified placement and preparation")
        self.assertEqual(check(code=A, approvals=[auth])["status"], "met")
        self.assertEqual(check(code=A, term=SPRING, approvals=[auth])["status"], "review")
        restriction = dict(auth, course=B, kind="restriction")
        self.assertEqual(check(approvals=[restriction])["status"], "missing")
        waiver = dict(restriction, kind="equivalency")
        self.assertEqual(check(approvals=[waiver])["status"], "met")
        self.assertEqual(api.evaluate_plan(api.Plan(approvals=[waiver], history=[], quarters={}))["ledger"]["earned"], 0)
        previous = [done("B", "ECS 036A")]
        self.assertEqual(check(previous, "ECS 036B", current=STATS)["status"], "review")
        self.assertEqual(check(previous, "ECS 036B", current=STATS,
                               approvals=[dict(restriction, course="ECS 036B")])["status"], "met")

    def test_dated_catalog_enrollment_restrictions_and_standing(self):
        intro = [done("A", "ECS 032A")]
        self.assertEqual(check(intro, "ECS 032B", current=CS)["status"], "review")
        self.assertEqual(check(intro, "ECS 032B", current=STATS)["status"], "met")
        self.assertIn("Pass One", check([done("A", "MAT 067")], "MAT 150A")["message"])
        self.assertIn("90 prior units", check(code="ECS 188")["message"])
        self.assertEqual(check(code="ECS 188")["status"], "missing")

    def test_retake_conditions_use_registration_load_and_only_net_degree_credit(self):
        record = [done("D+")]
        plan = api.Plan(history=record, quarters={WINTER: [A], SPRING: [B]})
        evaluated = api.evaluate_plan(plan)
        self.assertEqual([x["status"] for x in evaluated["checks"]], ["conditional", "conditional"])
        self.assertIn("C- or better", evaluated["checks"][1]["message"])
        self.assertEqual(evaluated["units"]["by_term"][WINTER], 4)
        self.assertEqual(evaluated["ledger"]["planned"], 4)
        self.assertEqual(evaluated["ledger"]["earned"], 4)
        request = api.Schedule(**dict(empty_draft()["schedule"], courses=[A]))
        self.assertNotEqual(api.run(request, plan=plan)["status"], "prerequisites")
        third = check([done("D+"), done("F", term=WINTER)], A, SPRING)
        self.assertEqual(third["status"], "review")
        self.assertIn("dean", third["message"])

    def test_bad_grade_cascades_out_of_ledger_and_breadth_without_dropping_plan(self):
        quarters = {WINTER: [B, "AAS 010"], SPRING: [C], "Fall 2027": [D]}
        plan = api.Plan(history=[done("D+")], quarters=quarters)
        audit = api.evaluate_plan(plan)
        self.assertEqual(set(audit["excludedCourses"]), {B, C, D})
        self.assertEqual(audit["ledger"]["planned"], CATALOG["courses"]["AAS 010"]["units"])
        self.assertEqual(audit["units"]["by_term"][WINTER], 8)
        for r in audit["breadth"]["rows"]:
            self.assertFalse({B, C, D}.intersection(r["counted"]))
        self.assertEqual(plan.quarters, quarters)
        self.assertTrue(all(x["source"] and x["effective"] for x in audit["checks"]))

    def test_swap_is_rechecked_against_the_current_downstream_plan(self):
        plan = api.Plan(history=[done()], quarters={WINTER: [B], SPRING: [C]})
        proposed = api.lookup(api.Lookup(plan=plan, courses=["ECS 032A"], major=CS, current=CS,
                                         term=WINTER, replace=B))[0]
        self.assertEqual(proposed["status"], "review")
        self.assertIn("reopen", proposed["message"])
        self.assertEqual(plan.quarters[WINTER], [B])

    def test_saved_attempts_round_trip_and_do_not_collapse_by_code(self):
        past = [done("D+", id="attempt-1"), done("B", term=WINTER, id="attempt-2")]
        plan = api.Plan(history=past, quarters={SPRING: [B]})
        self.assertEqual(api.Plan.model_validate_json(plan.model_dump_json()), plan)
        audit = api.evaluate_plan(plan)
        self.assertEqual(audit["checks"][0]["status"], "met")
        self.assertEqual(audit["ledger"]["earned"], 4)
        self.assertEqual([r["attemptId"] for r in audit["ledger"]["entries"] if r["category"] == "ucd"],
                         ["attempt-1", "attempt-2"])
        for bad in ([past[0], past[0]], [past[0], dict(past[1], id="attempt-1")]):
            with self.assertRaises(ValidationError):
                api.Plan(history=bad, quarters={})

    def test_draft_from_previous_release_loads_without_synthetic_records(self):
        original = empty_draft()
        original["plan"]["quarters"] = {t: [] for t in TERMS[:20] if not t.startswith("Summer")}
        original["plan"]["history"] = [done()]
        original["confirmed"] = True
        before = deepcopy(original)
        upgraded = api.snapshot(api.Draft.model_validate(original), 13)
        self.assertEqual(original, before)
        self.assertEqual(upgraded["revision"], 13)
        self.assertEqual(upgraded["draft"].plan.exams, [])
        self.assertEqual(upgraded["draft"].plan.quarters, original["plan"]["quarters"])
        self.assertEqual(upgraded["evaluation"]["ledger"]["earned"], 4)

    def test_edited_grade_refreshes_lookup_schedule_comparison_and_active_plan(self):
        data = empty_draft()
        data["plan"].update(history=[done()], exams=[exam("English Language and Composition")])
        data.update(confirmed=True, generated=True, settings=dict(current=CS, targets=[STATS],
                    year=CATALOG["year"], start=WINTER, graduation="Spring 2030", load=16))
        data["schedule"].update(courses=[B])

        def first(snap):
            return next(r for r in snap["recommendations"]["routes"] if r["major"] == STATS)

        good = api.snapshot(api.Draft.model_validate(data), 1)
        route = first(good)
        self.assertIn(B, route["quarters"][WINTER])
        self.assertEqual(good["result"]["found"], 26)
        self.assertEqual(route["tally"]["earned"], 12)
        self.assertEqual(route["tally"]["remaining"], 0)
        data["plan"]["quarters"] = route["quarters"]
        data["selected"] = {k: route[k] for k in ("id", "major", "label", "reasons", "swaps")}
        data["plan"]["history"][0]["grade"] = "D+"
        edited = api.snapshot(api.Draft.model_validate(data), 2)
        self.assertEqual(edited["result"]["status"], "prerequisites")
        self.assertEqual(edited["result"]["checks"][0]["status"], "missing")
        self.assertIn(B, edited["evaluation"]["excludedCourses"])
        self.assertEqual(edited["evaluation"]["ledger"]["earned"], 12)
        self.assertLess(edited["evaluation"]["ledger"]["planned"], route["tally"]["planned"])
        revised = first(edited)
        self.assertIn(A, revised["quarters"][WINTER])
        self.assertEqual(next(x["status"] for x in revised["checks"] if x["course"] == B), "conditional")
        self.assertGreater(TERMS.index(revised["milestones"]["apply"]["term"]),
                           TERMS.index(route["milestones"]["apply"]["term"]))
        self.assertEqual(edited["recommendations"]["comparisons"][1]["milestones"], revised["milestones"])
        self.assertEqual(edited["draft"].plan.quarters, route["quarters"])
