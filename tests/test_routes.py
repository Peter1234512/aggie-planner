"""Regression tests use the versioned local catalog, never a network call."""
from copy import deepcopy
from unittest import TestCase

from backend.majors import REVIEWED
from backend.routes import (CE, CS, CSE, EE, DS, STA_AB, STA_BS, covered, evaluate_selected, generate,
                            structured_prereqs)
from backend.seed import CATALOG, DEMO, empty_draft
from backend.sections import REAL_OFFERINGS


def done(course, grade="A", **extra):
    return dict(course=course, grade=grade, status="completed", **extra)

SOME = (*REVIEWED, "neurobiology-bs", "history-ab")


class RouteTests(TestCase):
    def setUp(self):
        self.plan = empty_draft()["plan"]
        self.goals = dict(current=CS, targets=[CSE], year=CATALOG["year"], load=16,
                          start="Winter 2027", graduation="Spring 2030", lockedCourses=[], lockedTerms=[])

    def result(self, **changes):
        return generate(CATALOG, self.plan, {**self.goals, **changes})

    def test_multiple_reproducible_paths_use_distinct_courses_and_respect_capacity(self):
        before = deepcopy(self.plan)
        result = self.result(targets=[CSE, CE, EE])
        self.assertEqual(result, self.result(targets=[CSE, CE, EE]))
        self.assertEqual(before, self.plan)
        self.assertTrue(set(covered()) <= CATALOG["majors"].keys())
        self.assertTrue(structured_prereqs().keys() <= CATALOG["courses"].keys())
        for major in (CS, CSE, CE, EE):
            options = [r for r in result["routes"] if r["major"] == major]
            self.assertGreaterEqual(len(options), 2)
            self.assertEqual(len(options), len({tuple(tuple(sorted(q)) for q in r["quarters"].values()) for r in options}))
            for r in options:
                self.assertLessEqual(max(r["units"].values()), self.goals["load"])
                ids = [c for q in r["quarters"].values() for c in q]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertEqual(set(ids), set(r["reasons"]))
                self.assertEqual(r["quarters"]["Fall 2026"], [])
                self.assertTrue(any("unverified" in s for s in r["messages"]))
                audit = evaluate_selected(CATALOG, {**self.plan, "quarters": r["quarters"]}, major)
                self.assertEqual(r["units"], audit["units"]["by_term"])
                self.assertFalse([i for i in audit["checks"] if i["status"] == "missing"])
                self.assertFalse([i for i in audit["issues"] if i["term"] == "Catalog"])

    def test_apply_then_regenerate_preserves_frozen_and_individual_placements(self):
        self.plan = deepcopy(DEMO["draft"]["plan"])
        first = self.result()["routes"][0]
        self.plan["quarters"] = deepcopy(first["quarters"])
        term, next_term = "Winter 2027", "Spring 2027"
        course = first["quarters"][next_term][0]
        before = deepcopy(self.plan)
        result = self.result(lockedTerms=[term, "Fall 2030"], lockedCourses=[course])
        self.assertTrue(result["routes"])
        for route in result["routes"]:
            self.assertEqual(route["quarters"][term], before["quarters"][term])
            self.assertIn(course, route["quarters"][next_term])
            self.assertFalse(route["quarters"]["Fall 2030"])
        self.assertEqual(before, self.plan)

    def test_impossible_lock_and_limited_horizon_are_actionable(self):
        self.plan["quarters"]["Winter 2027"] = ["ECS 036C"]
        result = self.result(lockedCourses=["ECS 036C"])
        self.assertEqual(result["routes"], [])
        self.assertIn("locked ECS 036C", result["messages"][0])
        result = self.result(start="Spring 2031", graduation="Spring 2031")
        self.assertFalse(result["routes"])
        self.assertIn("raise the load", result["messages"][0])

    def test_staying_does_not_require_petition_and_projection_is_never_earned(self):
        self.plan = deepcopy(DEMO["draft"]["plan"])
        current, target = self.result()["comparisons"]
        self.assertEqual(current["petition"][0]["id"], "stay")
        self.assertTrue(current["current"])
        self.assertFalse(target["current"])
        self.assertEqual(target["petition"][0]["status"], "planned")
        self.assertEqual(target["petition"][0]["completed"], 5)
        self.assertEqual(target["petition"][0]["planned"], 3)
        self.assertNotIn("ECS 036C", target["carry"])
        self.assertNotIn("MAT 021C", target["carry"])
        self.assertIn("MAT 021A", target["carry"])
        self.assertTrue(all(r["source"].startswith("https://") for r in target["petition"] + target["degree"]))
        self.assertTrue(any(r["area"] == "college" for r in target["degree"]))
        self.assertEqual(next(r for r in target["degree"] if r["id"] == "units")["completed"], 20)

    def test_non_major_sequence_respects_seasons_and_unsupported_comparison(self):
        result = self.result(current="individual-ls-ab", targets=[CS])
        current, target = result["comparisons"]
        self.assertFalse(current["supported"])
        self.assertTrue(target["supported"])
        self.assertTrue(all(r["status"] == "review" for r in current["degree"] if r["area"] == "major"))
        self.assertTrue(result["routes"])
        for route in result["routes"]:
            terms = {c: t for t, q in route["quarters"].items() for c in q}
            self.assertTrue(terms["ECS 032C"].startswith("Fall"))
            self.assertTrue(terms["ECS 034"].startswith("Winter"))
            self.assertNotIn("ECS 036B", terms)
        unknown = self.result(targets=["individual-ls-ab"])["comparisons"][1]
        self.assertFalse(unknown["supported"])
        self.assertTrue(any("OASIS" in row["label"] for row in unknown["petition"]))

    def test_graded_evidence_and_gpa_are_unit_weighted(self):
        self.plan["history"] = [done("MAT 021A", "A+"), done("PHY 009A", "B-")]
        def overall():
            return next(r for r in self.result()["comparisons"][1]["petition"] if r["label"] == "Overall UC GPA")
        self.assertEqual(overall()["status"], "completed")
        self.assertIn("3.278", overall()["detail"])
        for grade, status in [(None, "review"), ("P", "review"), ("F", "remaining")]:
            self.plan["history"][0]["grade"] = grade
            self.assertEqual(overall()["status"], status)
        self.plan["history"][0]["grade"] = "D"
        rows = self.result()["comparisons"][1]["petition"]
        self.assertIn("Below C-", next(r["detail"] for r in rows if r["label"] == "Preparation GPA"))

    def test_units_overrides_zero_credit_and_exception_notes(self):
        self.plan["history"] = [done("AAS 099", units=3), done("MAT 021A", units=9), done("LAW 200L")]
        self.plan["exceptions"] = ["Verify outside course."]
        e = evaluate_selected(CATALOG, self.plan, CS)
        self.assertEqual(e["units"]["completed"], 7)
        self.assertFalse([i for i in e["issues"] if i["term"] == "Catalog"])
        text = " ".join(i["message"] for i in e["issues"])
        for token in ["outside course", "lower value", "zero-credit"]:
            self.assertIn(token, text)

    def test_cross_listed_work_counts_once_and_blocks_switch_claims(self):
        self.plan["history"] = [done("EEC 173A"), done("ECS 152A")]
        e = evaluate_selected(CATALOG, self.plan, CSE)
        self.assertEqual(e["units"]["completed"], 4)
        self.assertIn("overlapping", e["issues"][0]["message"])
        result = self.result()
        self.assertFalse(result["routes"])
        self.assertIn("overlapping", result["comparisons"][0]["messages"][0])

    def test_only_fixed_overlaps_block_replacement_routes(self):
        self.plan["history"] = [done("STA 032")]
        self.plan["quarters"]["Winter 2027"] = ["STA 035A"]
        before = deepcopy(self.plan)
        options = self.result(targets=[DS])
        self.assertIn("overlapping", options["comparisons"][0]["messages"][0])
        cs = [route for route in options["routes"] if route["major"] == CS]
        self.assertTrue(cs)
        self.assertTrue(all("STA 035A" not in route["reasons"] for route in cs))
        for lock in ({"lockedCourses": ["STA 035A"]}, {"lockedTerms": ["Winter 2027"]}):
            blocked = self.result(targets=[DS], **lock)
            self.assertFalse(blocked["routes"])
            self.assertIn("unlock", blocked["comparisons"][0]["messages"][-1])
        self.assertEqual(before, self.plan)

    def test_reduced_degree_credit_never_reduces_registration_load(self):
        self.plan["history"] = [done("STA 013")]
        for load in (10, 14, 18):
            routes = [r for r in self.result(targets=[DS], load=load, summers=True)["routes"] if r["major"] == DS]
            self.assertTrue(routes)
            for route in routes:
                actual = {t: sum(CATALOG["courses"][c]["units"] for c in ids)
                          for t, ids in route["quarters"].items()}
                self.assertEqual(route["units"], actual)
                self.assertLessEqual(max(actual.values()), load)
                plan = {**self.plan, "quarters": route["quarters"]}
                units = evaluate_selected(CATALOG, plan, DS)["units"]
                self.assertEqual(units["by_term"], actual)
                self.assertEqual(units["planned"], sum(actual.values()) - 2)
        self.plan["quarters"]["Winter 2027"] = ["MAT 021A", "ECS 032A", "STA 035A"]
        blocked = self.result(targets=[DS], load=10, lockedTerms=["Winter 2027"])
        self.assertFalse(blocked["routes"])
        self.assertIn("exceed 10 units", " ".join(blocked["messages"]))

    def test_dated_history_does_not_unlock_an_earlier_course(self):
        self.plan["history"] = [done("ECS 036A", term="Winter 2028")]
        self.plan["quarters"]["Spring 2027"] = ["ECS 036B"]
        check = evaluate_selected(CATALOG, self.plan, CS)["checks"][0]
        self.assertEqual(check["status"], "missing")
        self.assertFalse(self.result()["routes"])

    def test_catalog_is_queried_by_code_instead_of_scanned(self):
        class NoScan(dict):
            def __iter__(self):
                raise AssertionError("Avoid scanning every course for one route")

            def items(self):
                raise AssertionError("Avoid scanning every course for one route")

        catalog = {**CATALOG, "courses": NoScan(CATALOG["courses"])}
        self.assertTrue(generate(catalog, self.plan, self.goals)["routes"])

    def test_statistics_options_and_capped_data_science_lottery_are_separate(self):
        result = self.result(targets=[DS, STA_AB, STA_BS])
        for major in (DS, STA_AB, STA_BS):
            routes = [r for r in result["routes"] if r["major"] == major]
            self.assertGreaterEqual(len(routes), 2)
            for route in routes:
                audit = evaluate_selected(CATALOG, {**self.plan, "quarters": route["quarters"]}, major)
                self.assertFalse([i for i in audit["issues"] if i["term"] == "Catalog"])
                self.assertFalse([i for i in audit["checks"] if i["status"] == "missing"])
                self.assertFalse([r for r in audit["requirements"] if r["area"] == "major" and r["status"] == "remaining"])
        self.plan["history"] = [done(c) for c in
            ("MAT 021A", "MAT 021B", "MAT 021C", "MAT 022A", "STA 013", "ECS 032A", "ECS 032B")]
        ds = self.result(targets=[DS])["comparisons"][1]
        self.assertEqual(ds["petition"][0]["status"], "completed")
        self.assertIn("STA 013", ds["petition"][0]["counted"])
        self.assertIn("3.2", ds["petition"][1]["detail"])
        self.assertIn("135", ds["petition"][2]["detail"])
        self.assertTrue(any("STA 035A" in row["remaining"] for row in ds["degree"]))

    def test_statistics_two_course_option_requires_both(self):
        self.plan["history"] = [done("STA 035A")]
        stats = self.result(targets=[STA_BS])["comparisons"][1]
        intro = next(row for row in stats["degree"] if row["id"] == "intro")
        self.assertEqual(intro["remaining"], ["STA 035B"])
        self.assertIn("STA 035B", stats["petition"][0]["remaining"])

    def test_lottery_alternatives_require_a_qualifying_application_window(self):
        base = [done(c) for c in ("MAT 021A", "MAT 021B", "MAT 021C", "MAT 022A", "ECS 032A", "ECS 032B")]
        for code in ("STA 013", "STA 032", "STA 100"):
            self.plan["history"] = base + [done(code)]
            def petition(start):
                return self.result(targets=[DS], start=start)["comparisons"][1]["petition"]
            self.assertEqual(petition("Spring 2027")[0]["status"], "completed")
            for start in ("Fall 2027", "Winter 2029"):
                prep, gpa, *_ = petition(start)
                self.assertEqual(prep["status"], "remaining" if code == "STA 013" else "review")
                self.assertNotIn(code, prep["counted"])
                self.assertIn("STA 035A", prep["remaining"])
                self.assertEqual(gpa["status"], "review")

        self.plan["history"] = base[:-1] + [done("STA 013")]
        self.plan["quarters"]["Winter 2027"] = ["ECS 032B"]
        self.assertEqual(petition("Winter 2027")[0]["status"], "planned")
        self.plan["quarters"]["Winter 2027"] = []
        self.plan["quarters"]["Spring 2027"] = ["ECS 032B"]
        prep = petition("Winter 2027")[0]
        self.assertNotIn("STA 013", prep["counted"])
        self.assertIn("STA 035A", prep["remaining"])
        self.assertNotIn(prep["status"], ("completed", "planned"))

    def test_first_term_can_be_locked_even_when_placement_is_conditional(self):
        for major in SOME:
            with self.subTest(major=major):
                self.plan = empty_draft()["plan"]
                option = self.result(current=major, targets=[])["routes"][0]
                self.plan["quarters"] = option["quarters"]
                regenerated = self.result(current=major, targets=[], lockedTerms=["Winter 2027"])
                self.assertTrue(regenerated["routes"], regenerated["messages"])
                self.assertEqual(option["quarters"]["Winter 2027"],
                                 regenerated["routes"][0]["quarters"]["Winter 2027"])

    def test_discontinued_courses_and_cross_listings_outside_core(self):
        self.plan["history"] = [done("AAS 103"), done("HMR 137")]
        self.plan["quarters"]["Winter 2027"] = ["ABT 016"]
        audit = evaluate_selected(CATALOG, self.plan, CS)
        self.assertEqual(audit["units"]["completed"], CATALOG["courses"]["AAS 103"]["units"])
        self.assertEqual(audit["checks"][0]["status"], "missing")
        self.assertIn("Discontinued", audit["checks"][0]["message"])

    def test_published_math_prerequisites_preserve_alternatives_and_grade_floors(self):
        def check(code, records, term="Winter 2027"):
            plan = {"history": records, "quarters": {term: [code]}}
            return evaluate_selected(CATALOG, plan, CS)["checks"][0]["status"]

        self.assertEqual(check("MAT 017C", [done("MAT 017B", "C-")]), "met")
        self.assertEqual(check("MAT 017C", [done("MAT 017B", "D+")]), "missing")
        self.assertEqual(check("MAT 019B", [done("MAT 021AH", None)]), "review")
        self.assertEqual(check("MAT 017B", []), "review")  # Legacy MAT 016A.
        for course, term in (("MAT 118A", "Fall 2027"), ("MAT 119A", "Winter 2027")):  # Quarters the department lists.
            evidence = [done("MAT 021D"), done("BIS 027A"), done("BIS 027B")]
            self.assertEqual(check(course, evidence, term), "met")
            for i in range(3):
                self.assertEqual(check(course, evidence[:i] + evidence[i + 1:], term), "missing")
        self.assertEqual(check("MAT 128C", [done("ENG 006"), done("MAT 067"), done("MAT 022B")], "Spring 2027"), "met")
        self.assertEqual(check("MAT 150A", [done("MAT 067")]), "met")
        self.assertEqual(check("MAT 150A", [done("MAT 022A")]), "missing")
        self.assertEqual(check("MAT 150A", [done("MAT 022A"), done("MAT 108V")]), "met")
        self.assertEqual(check("MAT 185A", [done("MAT 067")]), "missing")
        self.assertEqual(check("MAT 185A", [done("MAT 067"), done("MAT 127B")]), "met")
        self.assertEqual(check("MAT 022B", [done("BIS 027A", "C-")]), "met")
        # The catalog names MAT 108 for these, not MAT 108V.
        for course, others in (("MAT 185A", ["MAT 127B"]), ("MAT 180", ["MAT 127A"]), ("MAT 133", ["MAT 135A"]), ("MAT 146", ["MAT 145"])):
            for proofs, status in (("MAT 108", "met"), ("MAT 108V", "review")):
                evidence = [done(c) for c in ("MAT 022A", proofs, *others)]
                self.assertEqual(check(course, evidence, "Spring 2027"), status, (course, proofs))

    def test_timed_coverage_keeps_placement_consent_and_unclear_versions_under_review(self):
        timed = {code for courses in REAL_OFFERINGS.values() for code, bundles in courses.items()
                 if any(all(m["days"] and m["start"] is not None and m["end"] is not None
                            for m in b["meetings"]) for b in bundles)}
        self.assertEqual(len(timed), 73)
        extra = structured_prereqs()
        expressions = {c: extra.get(c, CATALOG["courses"][c].get("prereq")) for c in timed}
        manual = {c for c, expr in expressions.items() if expr and "review" in expr}
        self.assertEqual(manual, {"ECI 189C", "MAT 017A", "MAT 019A", "MAT 021A", "STA 013"})
        self.assertEqual(sum(expr is None for expr in expressions.values()), 13)
        for c in timed:
            e = evaluate_selected(CATALOG, {"history": [], "quarters": {"Winter 2027": [c]}}, CS)
            self.assertFalse([i for i in e["issues"] if i["term"] == "Catalog"], c)
            if c in manual:
                self.assertEqual(e["checks"][0]["status"], "review")

    def test_missed_target_full_degree_and_course_level_sources(self):
        for major in SOME:
            with self.subTest(major=major):
                r = self.result(current=major, targets=[], graduation="Winter 2028")["routes"][0]
                self.assertIs(r["meetsTarget"], False)
                self.assertTrue(r["finishTerm"])
                self.assertGreaterEqual(r["tally"]["planned"], 180)
                self.assertEqual(r["tally"]["remaining"], 0)
                self.assertTrue(r["swaps"])
                self.assertIn("UWP 101", r["reasons"])
                self.assertTrue(all(i["source"].startswith("https://") and i["effective"] for i in r["checks"]))
                self.assertTrue(all(i["status"] != "missing" for i in r["checks"]))
                entered = {**self.plan, "currentMajor": major, "quarters": r["quarters"]}
                e = evaluate_selected(CATALOG, entered, major)
                self.assertEqual(e["checks"], r["checks"])
                self.assertEqual(e["ledger"]["planned"], r["tally"]["planned"])
                self.assertEqual(e["units"]["planned"], r["tally"]["planned"])
                self.assertTrue(any(row["area"] == "ge" for row in e["requirements"]))
                self.assertFalse([row for row in e["requirements"] if row["status"] == "remaining"])
                self.assertIn("after", r["milestones"]["degree"]["detail"].lower())

    def test_reduced_credit_never_leaves_a_plan_short_of_180(self):
        # Overlapping classes earn less than the catalog lists. Electives have to cover the difference.
        cases = [(CS, ["ECS 032A"], "ECS 036A", 2), (CS, ["MAT 017A"], "MAT 021A", 2), (DS, ["MAT 017A"], "MAT 021A", 2),
                 (DS, ["MAT 017A", "MAT 017B"], "MAT 021B", 2), (DS, ["STA 013"], "STA 035A", 2)]
        for major, taken, code, units in cases:
            with self.subTest(major=major, taken=taken):
                self.plan["history"] = [done(c, "B", term="Fall 2026") for c in taken]
                routes = self.result(current=major, targets=[])["routes"]
                self.assertTrue(routes)
                for r in routes:
                    self.assertEqual(r["tally"]["remaining"], 0)
                    self.assertTrue(r["finishTerm"])
                    audit = evaluate_selected(CATALOG, {**self.plan, "quarters": r["quarters"]}, major)
                    earned = {e["course"]: e["units"] for e in audit["ledger"]["entries"] if e["category"] == "planned"}
                    self.assertEqual(earned[code], units)

    def test_standing_counts_reduced_credit(self):
        # EEC and ECS classes with a 90-unit minimum wait for units that really count, so no style is lost.
        self.plan["history"] = [done("PHY 001A", "B", term="Fall 2026")]
        for major in (CS, CSE, CE, EE):
            styles = {r["id"].rsplit("-", 1)[-1] for r in self.result(current=major, targets=[])["routes"]}
            self.assertLessEqual({"early", "balanced"}, styles, major)

    def test_ge_areas_count_reduced_credit(self):
        # A class that earns fewer units counts fewer toward its GE area too, as MAT 021B does after
        # MAT 017B. Counting its catalog units left an area short and the plan with no finish quarter.
        taking = dict(course="ECS 032B", status="in_progress", term="Fall 2026")
        for major, history in ((CE, [done("MAT 017B", term="Spring 2026")]), (STA_BS, [taking]),
                               (CS, [done("MAT 017B", term="Spring 2026"), done("CHE 002A", term="Spring 2026")])):
            with self.subTest(major=major):
                self.plan["history"] = history
                routes = self.result(current=major, targets=[])["routes"]
                self.assertTrue(routes)
                for r in routes:
                    self.assertTrue(r["finishTerm"], r["messages"])

    def test_locked_classes_are_credited_in_the_order_they_are_taken(self):
        def routes(taken, term):
            self.plan["history"] = [done(c, term="Fall 2026") for c in taken]
            self.plan["quarters"] = {**empty_draft()["plan"]["quarters"], term: ["ECS 036A"]}
            found = self.result(current=DS, targets=[], lockedCourses=["ECS 036A"])["routes"]
            self.assertEqual([r["id"] for r in found], [DS + "-early", DS + "-balanced"])
            for r in found:
                self.assertEqual(r["tally"]["remaining"], 0)
                self.assertTrue(r["finishTerm"])
                audit = evaluate_selected(CATALOG, {**self.plan, "quarters": r["quarters"]}, DS)
                yield r, next(e["units"] for e in audit["ledger"]["entries"] if e["course"] == "ECS 036A")
        # Locked in a later quarter, ECS 036A still comes before ECS 032B: full credit, no extra elective.
        for r, units in routes([], "Fall 2027"):
            self.assertEqual((units, r["tally"]["planned"]), (4, 180))
        # With ECS 032A done, ECS 032B can go first. ECS 036A then adds nothing, and electives make it up.
        for r, units in routes(["ECS 032A", "MAT 017A", "SOC 001"], "Spring 2027"):
            self.assertEqual(units, 0)

    def test_retake_and_grade_evidence_are_separate_from_degree_units(self):
        self.plan["history"] = [done("MAT 021A", "D+", term="Fall 2026")]
        r = self.result(targets=[STA_BS])["routes"][0]
        checks = {c["course"]: c for c in r["checks"]}
        self.assertEqual(checks["MAT 021A"]["term"], "Winter 2027")
        self.assertGreater(CATALOG["terms"].index(checks["MAT 021B"]["term"]),
                           CATALOG["terms"].index(checks["MAT 021A"]["term"]))
        self.assertEqual(checks["MAT 021B"]["status"], "conditional")
        self.assertIn("C-", checks["MAT 021B"]["message"])
        self.assertIn("Retake", r["reasons"]["MAT 021A"])
        self.assertEqual(sum(r["units"].values()), r["tally"]["planned"] + 4)
        self.plan["history"].append(done("MAT 021A", "C-", term="Winter 2027"))
        r = self.result(start="Spring 2027")["routes"][0]
        self.assertNotIn("MAT 021A", r["reasons"])
        self.assertEqual(r["tally"]["earned"], 4)
        self.assertEqual(next(c for c in r["checks"] if c["course"] == "MAT 021B")["status"], "met")
        self.plan["history"] = [done("MAT 021A", None, term="Fall 2026")]
        result = self.result(targets=[STA_BS])
        stats = result["comparisons"][1]
        self.assertIsNone(stats["milestones"]["apply"]["term"])
        self.assertEqual(stats["milestones"]["prep"]["status"], "review")
        self.assertTrue(any(c["status"] == "review" and c["course"] == "MAT 021B"
                            for r in result["routes"] for c in r["checks"]))

    def test_breaks_summer_carryover_and_search_limit(self):
        regular = self.result(targets=[DS])["routes"][0]
        self.assertFalse(any(q for t, q in regular["quarters"].items() if t.startswith("Summer")))
        summer = self.result(targets=[DS], breaks=["Fall 2027"], summers=True, searchLimit=1)
        self.assertTrue(summer["routes"])
        for r in summer["routes"]:
            self.assertFalse(r["quarters"]["Fall 2027"])
            self.assertTrue(any(q for t, q in r["quarters"].items() if t.startswith("Summer")))
            # One state is the greedy plan. The bound can prove it fastest at
            # once; otherwise the limit is reported, never a false "optimal".
            self.assertEqual(r["search"]["visited"], 1)
            if r["id"].endswith("balanced"):
                self.assertEqual(r["search"]["status"], "best_found")
            else:
                self.assertIn(r["search"]["status"], ("optimal", "best_found"))
            self.assertNotIn("earliest", r["label"].lower())
        self.plan["quarters"]["Summer 2027"] = ["MAT 021A"]
        none = self.result(lockedCourses=["MAT 021A"])
        self.assertFalse(none["routes"])
        self.assertEqual(none["comparisons"][0]["search"]["status"], "infeasible")
        unmodeled = self.result(current="individual-ls-ab", targets=[])["comparisons"][0]
        self.assertEqual(unmodeled["search"]["status"], "insufficient_information")

    def test_late_posting_pushes_lottery_to_next_regular_quarter(self):
        self.plan["history"] = [done(c, term="Fall 2026") for c in
            ("ECS 032A", "ECS 032B", "MAT 021A", "MAT 021B", "MAT 021C", "MAT 022A", "STA 035A")]
        def dates():
            return self.result(targets=[DS], summers=True)["comparisons"][1]["milestones"]
        self.assertEqual(dates()["apply"]["term"], "Winter 2027")
        self.plan["history"][-1]["gradePostedTerm"] = "Spring 2027"
        result = dates()
        self.assertEqual(result["prep"]["term"], "Spring 2027")
        self.assertIn("Later grade", result["prep"]["detail"])
        self.assertEqual(result["apply"]["term"], "Fall 2027")
        self.assertIn("10–20", result["apply"]["detail"])
        self.assertIn("10 business days", result["decision"]["detail"])
        self.assertNotEqual(result["decision"]["status"], "completed")
        self.plan["standing"] = "notice"
        self.assertIsNone(dates()["apply"]["term"])

    def test_all_statistics_tracks_and_transfer_footnotes(self):
        from backend.routes import tracks
        self.assertEqual(len(tracks()[STA_BS]), 4)
        for track, required in [("applied", "ECN 001A"), ("general", "MAT 127B"),
                                ("machine_learning", "STA 142B"), ("statistical_data_science", "STA 141C")]:
            result = self.result(targets=[STA_BS], tracks={STA_BS: track})
            r = next(r for r in result["routes"] if r["major"] == STA_BS)
            self.assertIn(required, r["reasons"])
            self.assertGreaterEqual(r["tally"]["planned"], 180)
            self.assertTrue(r["finishTerm"])
        self.plan.update(pathway="transfer", certification="igetc", certificationPosted=True)
        result = self.result(targets=[CE])
        ce = next(r for r in result["routes"] if r["major"] == CE)
        self.assertNotIn("EEC 001", ce["reasons"])
        self.assertIn("EEC 116", ce["reasons"])
        self.assertIsNone(ce["milestones"]["apply"]["term"])
        self.assertIn("transfer", ce["milestones"]["apply"]["detail"])

    def test_real_offerings_do_not_push_upper_division_fillers_into_first_quarter(self):
        from backend.seed import availability
        self.plan.update(history=[done("MAT 021A", "C-", term="Fall 2026")],
                         exams=[dict(name="English Language and Composition", year=2026, score=4, posted=True)])
        result = generate({**CATALOG, **availability(REAL_OFFERINGS)}, self.plan, {**self.goals, "targets": [STA_BS]})
        options = [r for r in result["routes"] if r["major"] == STA_BS]
        self.assertTrue(options)
        for route in options:
            self.assertTrue(all(c.split()[1].startswith("0") for c in route["quarters"]["Winter 2027"]))
            self.assertEqual(route["tally"]["ucd"], 4)
            self.assertEqual(route["tally"]["exam"], 8)
            self.assertIn("3.33", route["milestones"]["prep"]["detail"])
        self.assertEqual(options[0]["milestones"]["prep"]["term"], "Fall 2027")
        self.assertEqual(options[0]["milestones"]["apply"]["term"], "Winter 2028")
        self.assertTrue(any("elective" in r.lower() for r in options[0]["reasons"].values()))

    def test_small_search_matches_independent_exhaustive_enum(self):
        from itertools import product
        from backend.search import schedule
        terms = ["Q1", "Q2", "Q3", "Q4"]
        loads = {"A": 4, "B": 3, "C": 3, "D": 2}
        def ready(code, term, before, same):
            return ((code != "B" or "A" in before) and
                    (code != "C" or "A" in before or "A" in same) and
                    (code != "D" or "B" in before))
        for cap in (4, 5, 7, 9):
            for breaks in ([], ["Q2"]):
                valid = []
                for dates in product(range(len(terms)), repeat=len(loads)):
                    assignment = dict(zip(loads, dates))
                    if any(terms[d] in breaks for d in dates):
                        continue
                    if not (assignment["A"] < assignment["B"] < assignment["D"]
                            and assignment["A"] <= assignment["C"]):
                        continue
                    if all(sum(loads[c] for c, d in assignment.items() if d == i) <= cap for i in range(4)):
                        valid.append((assignment["B"], max(dates)))
                result, info = schedule(terms, loads, cap, ready, priority={"B"}, breaks=breaks, limit=20000)
                if valid:
                    self.assertEqual(info["status"], "optimal")
                    dates = {c: i for i, ids in enumerate(result.values()) for c in ids}
                    self.assertEqual((dates["B"], max(dates.values())), min(valid))
                else:
                    self.assertIsNone(result)
                    self.assertEqual(info["status"], "infeasible")
        # One state is the greedy plan. At cap 7 the A -> B -> D chain proves it
        # fastest; at cap 4 the bound can't, so the limit is reported.
        _, proven = schedule(terms, loads, 7, ready, priority={"B"}, limit=1)
        self.assertEqual((proven["status"], proven["visited"]), ("optimal", 1))
        _, limited = schedule(terms, loads, 4, ready, priority={"B"}, limit=1)
        self.assertEqual(limited["status"], "best_found")
        self.assertIn("Search limit reached", limited["detail"])
