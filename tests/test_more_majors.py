"""Economics A.B., Mathematics B.S., Applied Mathematics B.S. and Psychology A.B.: their catalog rules, plans and steps to switch."""
import os
import re
import unittest
from pathlib import Path
from unittest import mock

from streamlit.testing.v1 import AppTest

from backend import choices, milestones, routes, search, switch
from backend.routes import CS, DS
from backend.seed import CATALOG, empty_draft
from tests.test_next_class import done, planned, route

APP = str(Path(__file__).resolve().parents[1] / "streamlit_app.py")
ECN, MAT, APPLIED, PSC = "economics-ab", "mathematics-bs", "applied-mathematics-bs", "psychology-ab"
NEW = (ECN, MAT, APPLIED, PSC)
TRACKS = [(major, track) for major in NEW for track in routes.tracks().get(major, {None: None})]
SETTINGS = dict(summers=False, breaks=[], searchLimit=2000, tracks={}, current=DS, targets=[], lockedTerms=[], lockedCourses=[],
                start="Winter 2027", graduation="Spring 2030", load=16, year=CATALOG["year"])


def audit(major, finished, quarters=None, track=None):
    plan = {**empty_draft()["plan"], "history": done(*finished), "tracks": {major: track}}
    plan["quarters"] = {**plan["quarters"], **(quarters or {})}
    return {r["label"]: r for r in routes.evaluate_selected(CATALOG, plan, major)["requirements"]}


def named_with(codes):
    """The classes and their other names. ECN 107 is also PSC 133 and CGS 107."""
    return {name for c in codes for name in (c, *(CATALOG["courses"].get(c) or {}).get("aliases", ()))}


def petition(major, history, current=DS):
    return switch.summary(CATALOG, {**empty_draft()["plan"], "history": history}, current, major, SETTINGS)


class PlanTest(unittest.TestCase):
    def test_a_whole_degree_fits(self):
        for major, track in TRACKS:
            for finished in ([], ["MAT 021A", "ECS 032A", "STA 035A"]):
                with self.subTest(major=major, track=track, finished=finished):
                    found = route(major, finished, current=DS if finished else major, tracks={major: track} if track else {})
                    rows = audit(major, finished, found["quarters"], track)
                    if not finished:  # With STA 035A, Economics has a statistics class to ask the department about.
                        self.assertGreaterEqual(rows["Major unit minimum"]["planned"], routes.PROGRAMS[major]["minimum"])
                    self.assertEqual([k for k, r in rows.items() if r["status"] == "remaining"], [])
                    self.assertEqual(found["tally"]["remaining"], 0)
                    self.assertTrue(found["finishTerm"])
                    self.assertFalse([c for c in planned(found) if choices.worthless(c, finished)])

    def test_every_rule_names_its_catalog_page(self):
        for major in NEW:
            program = routes.PROGRAMS[major]
            self.assertEqual(program["source"], CATALOG["majors"][major]["source"])
            self.assertTrue(program["checked"])
            for rule in routes.major_rules(CATALOG, empty_draft()["plan"], major):
                self.assertEqual(rule["source"], program["source"])

    def test_the_classes_are_on_the_catalog_page(self):
        """Every class a rule names is in the catalog snapshot of that major's page."""
        extra = {"ECN 107", "HDE 117", "ENT 117", "CGS 107", "NPB 150", "NPB 152", "NPB 124", "ESP 175", "MAT 027A", "MAT 027B", "BIS 027A", "BIS 027B", "CMN 012Y",
                 "POL 012Y", "EPS 150A", "GEL 183"}  # Cross-listed names of a class on the page.
        any_upper = {ECN: "More upper-division economics", MAT: "Enrichment courses", APPLIED: "Enrichment courses", PSC: "Major electives"}
        for major, track in TRACKS:
            program = routes._program(major, {"tracks": {major: track}})
            listed = named_with({c for g in CATALOG["majors"][major]["groups"] for c in g["courses"]}) | extra
            named = {c for g in program["groups"] for c in g[1:]}
            named |= {c for options in program["instead"].values() for o in options for c in o} if "instead" in program else set()
            for label, _, *ids in program["choices"]:
                if label != any_upper[major]:  # This list is "any upper-division class", not a set of names.
                    named.update(ids, program["accept"].get(label, {}).get("classes", ()))
            self.assertEqual(sorted(named - listed), [], (major, track))
            self.assertLessEqual({c for pool in program["change"]["prep"] for c in pool}, listed, major)

    def test_program_minimums(self):
        self.assertEqual([routes.PROGRAMS[m]["minimum"] for m in NEW], [64, 82, 91, 56])


class EconomicsTest(unittest.TestCase):
    def test_at_most_two_economics_classes_a_quarter(self):
        for finished in ([], ["ECN 001A", "ECN 001B", "MAT 021A", "MAT 021B", "STA 013"]):
            found = route(ECN, finished)
            for term, codes in found["quarters"].items():
                self.assertLessEqual(sum(c.startswith("ECN") for c in codes), 2, term)

    def test_the_limit_stops_the_search_not_the_student(self):
        room = lambda c, chosen: c[0] != "A" or not any(d[0] == "A" for d in chosen if d != c)  # noqa: E731
        loads = dict.fromkeys(("A1", "A2", "B1"), 4)
        rows, info = search.schedule(["Q1", "Q2"], loads, 12, lambda *_: True, room_for=room)
        self.assertEqual(sorted(map(sorted, rows.values())), [["A1", "B1"], ["A2"]])
        self.assertEqual(info["status"], "optimal")
        rows, _ = search.schedule(["Q1", "Q2"], loads, 12, lambda *_: True, room_for=room, fixed={"Q1": ["A1", "A2"]})
        self.assertLessEqual({"A1", "A2"}, set(rows["Q1"]))  # A locked quarter stays.

    def test_a_started_calculus_series_goes_on(self):
        for finished, expected in ((["MAT 017A"], {"MAT 017B"}), (["MAT 019A"], {"MAT 019B", "MAT 019C"}), ([], {"MAT 021A", "MAT 021B"}),
                                   (["MAT 017A", "MAT 017B"], set())):
            new = {c for c in planned(route(ECN, finished)) if c.startswith("MAT")}
            self.assertEqual(new, expected, finished)
        self.assertEqual(audit(ECN, ["MAT 017A", "MAT 017B", "MAT 021A"])["Calculus series"]["status"], "completed")
        self.assertEqual(audit(ECN, ["MAT 019A", "MAT 019B"])["Calculus series"]["remaining"], ["MAT 019C"])

    def test_a_version_isnt_planned_twice(self):
        for finished, twin in ((["ECN 001AV"], "ECN 001A"), (["ECN 100AV"], "ECN 100A"), (["ECN 130Y"], "ECN 130")):
            self.assertNotIn(twin, planned(route(ECN, finished)))

    def test_sta_35a_is_a_question_for_the_department(self):
        found = route(ECN, ["MAT 021A", "STA 035A"], current=DS)
        self.assertFalse([c for c in planned(found) if c.startswith("STA")])
        row = audit(ECN, ["MAT 021A", "STA 035A"], found["quarters"])["Statistics"]
        self.assertEqual(row["status"], "review")
        self.assertIn("Ask the department", row["detail"])
        # ECN 102 asks for STA 13 or 32, "or consent of instructor". Consent is the only way left.
        self.assertEqual(next(c["status"] for c in found["checks"] if c["course"] == "ECN 102"), "review")

    def test_consent_is_never_a_shortcut(self):
        gone = lambda c: c == "STA 013"  # noqa: E731
        consent = {"review": "consent of instructor"}
        blocked, open_ = {"course": "STA 013"}, {"course": "STA 032"}
        self.assertEqual(routes._by_consent({"any": [blocked, consent]}, gone), consent)
        for expr in (None, consent, blocked, {"any": [blocked, open_, consent]}, {"any": [{"any": [blocked, open_]}, consent]}):
            self.assertEqual(routes._by_consent(expr, gone), expr)


class SpecializationTest(unittest.TestCase):
    """The seven specializations of Economics A.B., picked like a track."""

    ASK = {"ECN 190", "ECN 194HA", "ECN 194HB"}  # These need the department's approval, so the row says to ask.
    WORTH = {"Industry or game theory": 1, "Behavior and strategy classes": 2, "Data and analysis classes": 2, "Macro and finance classes": 3,
             "Policy classes": 3, "Poverty and inequality classes": 3, "Three economic history classes": 3}

    def rows(self, track, *finished):
        return audit(ECN, finished, track=track)

    def test_every_list_is_the_catalogs(self):
        """The classes in a specialization's own lists are the ones its part of the catalog page names. No more, no less."""
        groups = {g["label"].removeprefix("Specialization: "): set(g["courses"]) for g in CATALOG["majors"][ECN]["groups"]}
        self.assertEqual(len(routes.tracks()[ECN]), 7)
        for track, name in routes.tracks()[ECN].items():
            program = routes._program(ECN, {"tracks": {ECN: track}})
            self.assertTrue(program["label"].endswith("· " + name))
            self.assertTrue(program["review"].startswith(name + " specialization"))
            own = {c for label, *ids in program["groups"] if label == "Econometrics" for c in ids}
            for label, _, *ids in program["choices"][5:]:
                if label != "More upper-division economics":
                    own.update(choices.full(CATALOG["courses"], program, label, ids))
            self.assertEqual(sorted(own - named_with(groups[name])), [], name)
            self.assertEqual(sorted(groups[name] - own - self.ASK), [], name)

    def test_each_adds_up_to_24_units(self):
        for track in routes.tracks()[ECN]:
            program = routes._program(ECN, {"tracks": {ECN: track}})
            counts = {label: target for label, target, *_ in program["choices"][5:]}
            self.assertEqual(sum(counts.values()) + (len(program["groups"]) - 2), 6, track)
            self.assertEqual({k: v for k, v in counts.items() if k in self.WORTH}, {k: v for k, v in self.WORTH.items() if k in counts}, track)

    def test_the_limit_of_two_a_quarter_holds(self):
        for track in ("data", "history"):
            for term, codes in route(ECN, [], tracks={ECN: track})["quarters"].items():
                self.assertLessEqual(sum(c.startswith("ECN") for c in codes), 2, (track, term))

    def test_a_required_class_doesnt_count_twice(self):
        rows = self.rows("data", "ECN 140", "ECN 122")
        self.assertEqual((rows["Econometrics"]["completed"], rows["Data and analysis classes"]["completed"]), (1, 1))

    def test_a_class_is_the_history_class_or_the_specialization(self):
        rows = self.rows("history", "ECN 110A", "ECN 110B", "ECN 117", "ECN 111B")
        self.assertEqual((rows["Economic history"]["completed"], rows["Three economic history classes"]["completed"]), (1, 3))
        rows = self.rows("poverty", "ECN 117")
        self.assertEqual(rows["Economic history"]["completed"] + rows["Poverty and inequality classes"]["completed"], 1)

    def test_only_one_history_department_class_counts(self):
        rows = self.rows("history", "HIS 107", "HIS 108", "HIS 120")
        self.assertEqual((rows["Economic history"]["completed"], rows["Three economic history classes"]["completed"]), (0, 1))
        spec = routes._program(ECN, {"tracks": {ECN: "history"}})["accept"]["Three economic history classes"]
        self.assertEqual([c for c in spec["classes"] if not c.startswith("ECN")], spec["one"][-1])

    def test_ecn_145_isnt_a_poverty_elective(self):
        self.assertEqual(self.rows("poverty", "ECN 145")["Economics electives"]["completed"], 0)
        self.assertEqual(self.rows("finance", "ECN 145")["Economics electives"]["completed"], 1)

    def test_one_version_of_a_class_counts(self):
        self.assertEqual(self.rows("finance", "ECN 135", "ECN 135Y")["Macro and finance classes"]["completed"], 1)
        self.assertEqual(self.rows("poverty", "ECN 115B", "ARE 115BY")["Poverty and inequality classes"]["completed"], 1)


class MathematicsTest(unittest.TestCase):
    def test_linear_algebra_and_proofs(self):
        label = "Linear algebra and proofs"
        for finished in (["MAT 067"], ["MAT 022A", "MAT 108"], ["MAT 022A", "MAT 108V"], ["BIS 027A", "MAT 108"]):
            self.assertEqual(audit(MAT, finished)[label]["status"], "completed", finished)
        self.assertEqual(audit(MAT, ["BIS 027A"])[label]["remaining"], ["MAT 108"])
        self.assertNotIn("MAT 108", planned(route(MAT, ["MAT 021A", "MAT 021B", "MAT 021C", "MAT 067"])))

    def test_programming_and_matlab(self):
        self.assertEqual(audit(MAT, ["ENG 006"])["Programming and MATLAB"]["status"], "completed")
        self.assertEqual(audit(MAT, ["ECS 032AV"])["Programming and MATLAB"]["remaining"], ["MAT 022AL"])

    def test_a_way_with_no_credit_left_is_the_last_choice(self):
        """ECS 032A gives no credit after ECS 036A, so ENG 006 is the way that's sure to count."""
        self.assertEqual(audit(MAT, ["ECS 036A"])["Programming and MATLAB"]["remaining"], ["ENG 006"])
        found = route(MAT, ["MAT 021A", "ECS 036A"], current=CS)
        self.assertIn("ENG 006", planned(found))
        self.assertFalse({"ECS 032A", "MAT 022AL"} & set(planned(found)))

    def test_a_class_is_enrichment_or_the_capstone(self):
        rows = audit(MAT, ["MAT 135B"])
        self.assertEqual((rows["Capstone"]["completed"], rows["Enrichment courses"]["completed"]), (1, 0))
        rows = audit(MAT, ["MAT 135B", "MAT 119B", "MAT 180", "MAT 127A"])
        self.assertEqual((rows["Capstone"]["completed"], rows["Enrichment courses"]["completed"]), (1, 2))
        rows = audit(MAT, ["MAT 167", "MAT 167V", "MAT 108"])
        self.assertEqual(rows["Enrichment courses"]["completed"], 1)


class SecondaryTeachingTest(unittest.TestCase):
    """Plan 2 of Mathematics B.S."""

    def rows(self, *finished):
        return audit(MAT, finished, track="teaching")

    def test_it_asks_for_other_core_classes(self):
        core = ["MAT 111", "MAT 115A", "MAT 127A", "MAT 127B", "MAT 127C", "MAT 135A", "MAT 141", "MAT 150A"]
        self.assertEqual(self.rows()["Core courses"]["remaining"], core)
        self.assertNotIn("Physics", self.rows())
        found = route(MAT, [], tracks={MAT: "teaching"})
        self.assertLessEqual({*core, "MAT 021D", "MAT 108"}, set(planned(found)))
        self.assertFalse({"MAT 150C", "MAT 185A"} & set(planned(found)))

    def test_physics_or_statistics(self):
        for code in ("PHY 007A", "PHY 009A", "STA 013", "STA 013V", "STA 013Y", "STA 032", "STA 100"):
            self.assertEqual(self.rows(code)["Physics or statistics"]["status"], "completed", code)
        self.assertEqual(audit(MAT, ["STA 013"])["Physics"]["remaining"], ["PHY 009A"])  # Plan 1 needs physics.

    def test_core_classes_arent_enrichment(self):
        rows = self.rows("MAT 111", "MAT 115A", "MAT 141", "MAT 185A", "MAT 150B", "MAT 150C")
        self.assertEqual((rows["Core courses"]["completed"], rows["Enrichment courses"]["completed"], rows["Capstone"]["completed"]), (3, 2, 1))
        self.assertEqual(self.rows("EDU 183")["Capstone"]["completed"], 1)
        self.assertEqual(audit(MAT, ["EDU 183", "MAT 150C"])["Capstone"]["completed"], 0)


class AppliedMathematicsTest(unittest.TestCase):
    def test_the_core_and_both_programming_classes_are_required(self):
        needs = {r["label"]: r["courses"] for r in routes.major_rules(CATALOG, empty_draft()["plan"], APPLIED) if r["kind"] == "required"}
        self.assertEqual(needs["Core courses"], ["MAT 119A", "MAT 127A", "MAT 127B", "MAT 127C", "MAT 135A", "MAT 150A", "MAT 185A"])
        self.assertEqual(needs["Programming and MATLAB"], ["ECS 032A", "ENG 006"])  # The catalog asks for both.
        self.assertLessEqual({*needs["Core courses"], "ECS 032A", "ENG 006"}, set(planned(route(APPLIED, []))))

    def test_a_two_quarter_sequence_goes_on(self):
        label = "Two-quarter sequence"
        for finished, left in (([], ["ECN 001A", "ECN 001B"]), (["PHY 009A"], ["PHY 009B"]), (["CHE 002A"], ["CHE 002B"]), (["BIS 002A"], ["BIS 002B"]),
                               (["BIO 001"], ["BIO 002"]), (["STA 032"], ["STA 100"]), (["ECN 001AV"], ["ECN 001B"]), (["ECN 001A", "ECN 001BV"], [])):
            with self.subTest(finished=finished):
                self.assertEqual(audit(APPLIED, finished)[label].get("remaining", []), left)
        # STA 032 gives no credit after STA 100, so that pair can't be finished.
        self.assertEqual(audit(APPLIED, ["STA 100"])[label]["remaining"], ["ECN 001A", "ECN 001B"])

    def test_choices(self):
        rows = audit(APPLIED, ["MAT 128A", "MAT 128B", "MAT 128C", "MAT 119B", "MAT 135B", "MAT 180", "MAT 119A", "STA 141A"])
        self.assertEqual({k: rows[k]["completed"] for k in ("Numerical analysis", "Capstone", "Enrichment courses", "Class outside Mathematics")},
                         {"Numerical analysis": 2, "Capstone": 1, "Enrichment courses": 2, "Class outside Mathematics": 1})  # MAT 180 is the capstone.
        pool = next(r for r in routes.major_rules(CATALOG, empty_draft()["plan"], APPLIED) if r["label"] == "Class outside Mathematics")
        listed = next(g["courses"] for g in CATALOG["majors"][APPLIED]["groups"] if "PHY 104A" in g["courses"])
        self.assertEqual(len(pool["courses"]), 45)  # The catalog's 44, and EPS 150A, the same class as ESP 150A.
        self.assertLessEqual(set(pool["courses"]) - {"EPS 150A"}, set(listed))

    def test_the_older_worksheet_needs_review(self):
        row = audit(APPLIED, ["ECS 036A"])["Programming and MATLAB"]
        self.assertEqual(row["remaining"], ["ECS 032A", "ENG 006"])  # Never counted without an advisor.
        note = audit(APPLIED, [])["Other major requirements"]
        self.assertEqual(note["status"], "review")
        self.assertIn("Applied_Math.pdf", note["detail"])


class PsychologyTest(unittest.TestCase):
    GROUPS = {k[11]: k for k in (c[0] for c in routes.PROGRAMS[PSC]["choices"]) if k.startswith("Core group")}

    def targets(self, rows):
        return {k: rows[label]["target"] for k, label in self.GROUPS.items()}

    def test_two_from_two_core_groups_and_one_from_the_others(self):
        for finished, double in (([], "AC"), (["PSC 101", "PSC 121"], "BC"), (["PSC 101", "PSC 121", "PSC 140", "PSC 142"], "BD")):
            with self.subTest(finished):
                self.assertEqual(self.targets(audit(PSC, finished)), {k: 1 + (k in double) for k in "ABCD"})

    def test_a_third_class_from_a_group_is_an_elective(self):
        rows = audit(PSC, ["PSC 100", "PSC 130", "PSC 131", "PSC 101", "PSC 121", "PSC 162", "PSC 152"])
        self.assertEqual(sum(rows[label]["completed"] for label in self.GROUPS.values()), 5)
        self.assertEqual(rows["Major electives"]["completed"], 2)

    def test_forty_upper_division_units(self):
        """A plan always reaches the catalog's 40 units, also after three-unit classes."""
        for finished in ([], ["PSC 101", "NPB 101", "PSC 123", "PSC 121", "PSC 124"], ["PSC 150V"], ["HDE 100B"]):
            with self.subTest(finished):
                found = route(PSC, ["PSC 001", "PSC 041", *finished])
                rows = audit(PSC, ["PSC 001", "PSC 041", *finished], found["quarters"])
                counted = [c for label in [*self.GROUPS.values(), "Major electives"] for c in rows[label]["counted"]]
                self.assertEqual(len(counted), len(set(counted)))
                self.assertGreaterEqual(sum(CATALOG["courses"][c]["units"] for c in counted), 40)
                self.assertFalse([k for k, r in rows.items() if r["status"] == "remaining"])

    def test_only_one_developmental_survey(self):
        rows = audit(PSC, ["PSC 140", "HDE 100A"])
        self.assertEqual(rows[self.GROUPS["D"]]["completed"], 1)
        self.assertEqual(rows["Major electives"]["completed"], 1)

    def test_biology_options(self):
        for finished, count in ((["BIS 010"], 0), (["BIS 010", "NPB 010"], 1), (["ANT 001"], 0), (["BIO 001"], 1), (["BIS 002A"], 1)):
            self.assertEqual(audit(PSC, finished)["Biology"]["completed"], count, finished)


class SwitchTest(unittest.TestCase):
    def test_psychology_rules_come_from_the_catalog(self):
        self.assertEqual(milestones.CHANGE[PSC]["status"], "verified")
        rows = petition(PSC, done("MAT 021A"))
        self.assertEqual([c["code"] for c in rows["groups"][0]["courses"]], ["PSC 001", "PSC 041"])
        self.assertEqual([(g["minimum"], g["floor"]) for g in rows["gpa"] if g["label"] == "GPA in the prep classes"], [(2.5, False)])
        self.assertEqual(rows["milestones"]["apply"]["term"], "Fall 2027")
        self.assertIn("2.5 GPA", rows["milestones"]["apply"]["detail"])

    def test_a_grade_below_the_minimum(self):
        low = [dict(h, grade="C") for h in done("PSC 001", "PSC 041")]
        rows = petition(PSC, low)
        self.assertIsNone(rows["milestones"]["apply"]["term"])
        self.assertFalse(next(g["met"] for g in rows["gpa"] if g["minimum"] == 2.5))
        mixed = [dict(h, grade=g) for h, g in zip(done("PSC 001", "PSC 041"), ("A", "C"))]
        self.assertTrue(petition(PSC, mixed)["milestones"]["apply"]["term"])

    def test_unchecked_rules_say_needs_review(self):
        for major in (ECN, MAT, APPLIED):
            self.assertEqual(milestones.CHANGE[major]["status"], "needs review")
            comparison = routes.generate(CATALOG, {**empty_draft()["plan"], "history": done("MAT 021A")},
                                         {**SETTINGS, "targets": [major]})["comparisons"][1]
            rows = {r["id"]: r for r in comparison["petition"]}
            self.assertIn("Needs review", rows["prep"]["detail"])
            self.assertIn("Needs review", rows["gpa-review"]["detail"])
            self.assertNotIn("Preparation GPA", rows)  # No made-up minimum.
            self.assertEqual(rows["prep"]["source"], milestones.CHANGE[major]["ask"])
            self.assertIn("need review", comparison["milestones"]["apply"]["detail"])
            self.assertNotIn("C-", comparison["milestones"]["apply"]["detail"])

    def test_prep_is_never_certain_until_a_person_checks_it(self):
        ready = done("MAT 021A", "MAT 021B", "ECN 001A", "ECN 001B")
        comparison = routes.generate(CATALOG, {**empty_draft()["plan"], "history": ready}, {**SETTINGS, "targets": [ECN]})["comparisons"][1]
        self.assertEqual(comparison["petition"][0]["status"], "review")

    def test_from_computer_science(self):
        self.assertTrue(route(MAT, ["MAT 021A", "ECS 036A"], current=CS)["finishTerm"])


class PageTest(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if k != "APP_PASSWORD"}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def open(self, major):
        at = AppTest.from_file(APP, default_timeout=60).run()
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.switch_page("app_pages/switch.py").run()
        at.selectbox(key="w_switch_target").select(major).run()
        self.assertFalse(at.exception)
        return " ".join(str(e.value) for kind in (at.header, at.subheader, at.markdown, at.caption, at.info) for e in kind)

    def test_the_list_doesnt_claim_unchecked_rules(self):
        at = AppTest.from_file(APP, default_timeout=60).run()
        next(b for b in at.button if b.label == "Try a sample student").click().run()
        at.switch_page("app_pages/switch.py").run()
        text = next(c.value for c in at.caption if "We know every rule" in c.value)
        planned, known, unsure = re.match(r"(.*)We know every rule(.*)For the rest(.*)", text).groups()
        self.assertIn("Psychology A.B.", known)
        for name in ("Economics A.B.", "Applied Mathematics B.S.", "Mathematics B.S.", "Neurobiology"):
            self.assertNotIn(name, known)
        self.assertIn("We can plan 115 of these 124 majors", planned)
        self.assertIn("couldn't check the GPA", unsure)
        self.assertIn("The last 9", unsure)

    def test_switch_major(self):
        for major, name in ((ECN, "Economics"), (MAT, "Mathematics"), (APPLIED, "Applied Mathematics"), (PSC, "Psychology")):
            with self.subTest(major):
                text = self.open(major)
                self.assertIn(f"You could be in {name}", text)
                self.assertEqual("couldn't check this department's rules" in text, major != PSC)

    def test_switch_with_a_track(self):
        """The track picked on the page sets the plan's classes, and the plan keeps it."""
        for major, track, needed in ((MAT, "teaching", {"MAT 111", "MAT 115A", "MAT 141"}), (ECN, "data", {"ECN 140"})):
            with self.subTest(major=major):
                at = AppTest.from_file(APP, default_timeout=60).run()
                next(b for b in at.button if b.label == "Try a sample student").click().run()
                at.switch_page("app_pages/switch.py").run()
                at.selectbox(key="w_switch_target").select(major).run()
                picker = at.segmented_control(key=f"w_switch_track_{major}")
                self.assertEqual(picker.options, list(routes.tracks()[major].values()))
                picker.set_value(track).run()
                next(b for b in at.button if b.label == "Switch my plan to this major").click().run()
                next(b for b in at.button if b.label == "Switch my plan").click().run()
                self.assertFalse(at.exception)
                self.assertEqual(at.session_state.profile["tracks"][major], track)
                self.assertLessEqual(needed, {c for codes in at.session_state.plan["quarters"].values() for c in codes})
                at.switch_page("app_pages/advisor.py").run()
                self.assertFalse(at.exception)
                self.assertIn(routes.tracks()[major][track], " ".join(str(e.value) for kind in (at.markdown, at.caption) for e in kind))


class TrackNameTest(unittest.TestCase):
    def test_the_plan_says_which_track_it_is_for(self):
        from planner_app import words
        for major, tracks, name in (("economics-ab", {}, "Economics A.B. (General)"), ("economics-ab", {"economics-ab": "policy"}, "Economics A.B. (Policy)"),
                                    ("mathematics-bs", {"mathematics-bs": "teaching"}, "Mathematics B.S. (Secondary Teaching)"),
                                    ("data-science-bs", {}, "Data Science B.S."), ("computer-science-bs", {}, "Computer Science B.S.")):
            with self.subTest(name):
                self.assertEqual(words.major_and_track({"major": major, "tracks": tracks}), name)
        self.assertEqual(words.plan_major({"major": "economics-ab", "tracks": None, "now": "data-science-bs"}),
                         "Economics A.B. (General) (switching from Data Science B.S.)")

if __name__ == "__main__":
    unittest.main()
