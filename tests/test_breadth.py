"""Offline breadth and residence regression checks using 2026–27 catalog facts."""

from copy import deepcopy
from importlib.util import find_spec
from itertools import product
import unittest

from backend import breadth as b
from backend.seed import CATALOG

CS = "computer-science-bs"
LS = "statistics-bs"
AB = "statistics-ab"
FALL = "Fall 2026"
WINTER = "Winter 2027"
SPRING = "Spring 2027"


def done(code, term=FALL, grade="B", **fields):
    return dict(course=code, status="completed", term=term, grade=grade, **fields)


def audit(history=(), major=CS, quarters=None, **fields):
    data = b.evaluate(CATALOG, dict(history=list(history), quarters=quarters or {}, **fields), major)
    return {row["id"]: row for row in data["rows"]}


class DesignationTests(unittest.TestCase):
    def test_inventory_and_boundary_changes(self):
        self.assertEqual(b.DATA["coverage"], dict(subjects=230, courses=5602, versions=6290,
                                                 withGE=4184, changed=106, needsReview=2))
        self.assertEqual(b.designations("AHI 178B", WINTER), ["AH", "WE", "VL"])
        self.assertEqual(b.designations("AHI 178B", SPRING), ["AH", "VL", "WC"])
        self.assertNotIn("DD", b.designations("ASA 112", WINTER))
        self.assertIn("DD", b.designations("ASA 112", FALL))
        self.assertEqual(b.designations("STA 012", SPRING), [])
        self.assertEqual(b.designations("ANT 001", "Fall 2025"), [])
        self.assertEqual(b.designations("ANT 001", None), [])
        self.assertEqual(b.designations("XXX 001", FALL), [])
        self.assertEqual(b.designations("ECS 115", FALL), ["SE"])

    def test_mark_historical_ambiguity_and_future_projection(self):
        rows = audit([done("AHI 178B", "Fall 2025"), done("HDE 133V")],
                     quarters={"Winter 2029": ["ANT 001"]})
        self.assertEqual(rows["ge-evidence"]["status"], "review")
        self.assertIn("HDE 133V", rows["ge-evidence"]["detail"])
        self.assertIn("AHI 178B", rows["ge-evidence"]["detail"])
        self.assertNotIn("AHI 178B", rows["ge-topical"]["counted"])
        self.assertIn("projected", rows["ge-se"]["detail"])

    @unittest.skipUnless(find_spec("lxml"), "Install the import dependency for the HTML test")
    def test_parser_distinguishes_unknown_literacy_from_correctable_label(self):
        from scripts.import_ge import parse_page, read_ge
        self.assertEqual(read_ge("Social Sciences (S)."), (["SS"], False))
        self.assertEqual(read_ge("Diversity Literacy (DL), Social Sciences (SS)."), (["SS"], True))
        page = """<div class="courseblock"><h3><span>ABC 003</span><span>— Test</span><span>(4 units)</span></h3>
          <ul><li>General Education: Arts &amp; Humanities (AH).</li></ul>
          <ul><li>General Education: Domestic Diversity (DD; Writing Experience (WE).</li>
          <li>This course version is effective from, and including: Winter Quarter 2027.</li></ul></div>"""
        self.assertEqual(dict(parse_page(page))["ABC 003"]["versions"],
                         [{"ge": ["AH"]}, {"from": WINTER, "ge": ["WE", "DD"]}])


class AllocationTests(unittest.TestCase):
    def test_single_topical_single_core_and_global_reassignment(self):
        # AHI 001A is flexible VL or WC. AHI 121 supplies VL but cannot do WC.
        rows = audit([done("AHI 001A"), done("AHI 121")])
        self.assertEqual(rows["ge-vl"]["counted"], ["AHI 121"])
        self.assertEqual(rows["ge-wc"]["counted"], ["AHI 001A"])
        self.assertEqual(rows["ge-ah"]["completed"], 8)
        flexible = audit([done("ASA 001")], elwrTerm="prior")
        for slots in (b.TOP, b.CORE):
            self.assertEqual(sum(len(flexible["ge-" + key.lower()]["counted"]) for key in slots), 1)

    def test_assignment_matches_small_exhaustive_search(self):
        fixture = ((4, True, (0, 1)), (4, True, (0, 2)), (3, False, (0, 1)),
                   (2, False, (0, 1, 2)), (1, False, (1, 2)))
        for caps in ((6, 3, 3, 3), (5, 3, 3, 4), (2, 3, 5, 4)):
            allocation = b._allocate(fixture, caps)
            max_utility = max(sum(min(cap, sum(fixture[i][0] for i, slot in enumerate(assignment) if slot == idx))
                                  for idx, cap in enumerate(caps))
                              for assignment in product(*(r[2] for r in fixture)))
            self.assertEqual(sum(u for _, _, u in allocation), max_utility)

    def test_topical_cap_softens_overflow_but_never_double_counts(self):
        rows = audit([done(c) for c in ("ECN 001A", "ECN 001B", "SOC 001", "SOC 002", "POL 001", "AAS 010")])
        self.assertEqual(rows["ge-ss"]["completed"], 20)
        self.assertEqual(rows["ge-topical"]["completed"], 20)
        self.assertEqual(rows["ge-topical"]["status"], "remaining")

    def test_no_ap_or_ib_for_ge_and_partial_planned_credit(self):
        rows = audit([done("MAT 021A", grade=None, origin="exam"), done("POL 001", grade=None, origin="ib"),
                      done("ASA 001", grade="W"), done("HIS 017A", grade="F")],
                     quarters={WINTER: ["STA 032", "ENG 017V"]},
                     projectedCredit={"STA 032": 2, "ENG 017V": 0})
        self.assertEqual(rows["ge-topical"]["completed"], 0)
        self.assertEqual(rows["ge-topical"]["planned"], 2)
        self.assertEqual(rows["ge-ql"]["planned"], 2)
        self.assertEqual(rows["ahi"]["status"], "remaining")

    def test_earned_and_in_progress_are_separate(self):
        rows = audit([done("SOC 001", grade="P"), done("SOC 002", grade=None),
                      dict(course="ECN 001A", term=WINTER, status="in_progress", progressUnits=4)])
        self.assertEqual((rows["ge-ss"]["completed"], rows["ge-ss"]["planned"]), (5, 4))
        self.assertIn("SOC 002", rows["ge-evidence"]["detail"])


class WritingAndTransferTests(unittest.TestCase):
    def test_we_requires_earlier_elwr_unless_before_admission(self):
        rows = audit([done("PHI 001"), done("UWP 007", grade="C")])
        self.assertEqual(rows["elwr"]["status"], "completed")
        self.assertEqual(rows["ge-we"]["completed"], 0)
        self.assertEqual(audit([done("UWP 007", grade="C-")])["elwr"]["status"], "review")
        before = audit([done("PHI 001")], admissionTerm=WINTER)
        self.assertEqual(before["ge-we"]["completed"], 4)
        after = audit([done("PHI 001", WINTER)], elwrTerm=FALL)
        self.assertEqual(after["ge-we"]["completed"], 4)

    def test_composition_excluded_from_all_other_ge(self):
        rows = audit([done("UWP 001", grade="C-")], elwrTerm="prior")
        self.assertEqual(rows["writing-lower"]["completed"], 4)
        self.assertEqual(rows["ge-ah"]["completed"], 0)
        self.assertEqual(rows["ge-we"]["completed"], 0)
        self.assertNotEqual(audit([done("UWP 001", grade="D+")], elwrTerm="prior")["writing-lower"]["status"], "completed")
        self.assertEqual(audit([done("UWP 001", grade="P")], major=LS, elwrTerm="prior")["writing-lower"]["status"], "completed")

    def test_exam_role_changes_with_score(self):
        for score in (3, 4, 5):
            rows = audit(apCredit={"English Language and Composition": score, "United States History": 4})
            self.assertEqual(rows["elwr"]["status"], "completed")
            self.assertEqual(rows["writing-lower"]["completed"], 4 if score >= 4 else 0)
            self.assertEqual(rows["ahi"]["status"], "completed")
            self.assertEqual(rows["ge-topical"]["completed"], 0)
        self.assertEqual(audit(apCredit={"Seminar": 3})["elwr"]["status"], "completed")
        self.assertEqual(audit(apCredit={"United States Government and Politics": 5})["ahi"]["status"], "remaining")

    def test_upper_writing_prior_units_exclude_same_term(self):
        def upper(n):
            return audit([done("UWP 001")], major=LS, elwrTerm="prior", _earnedUnits=n,
                         quarters={WINTER: ["UWP 101", "STA 013"]})["writing-upper"]
        self.assertEqual(upper(83)["status"], "review")
        self.assertEqual(upper(84)["status"], "planned")

    def test_full_certificates_keep_separate_degree_checks(self):
        for cert in ("igetc", "cal_getc"):
            rows = audit(major=LS, pathway="transfer", certification=cert, certificationPosted=True)
            self.assertEqual(rows["ge-cert"]["status"], "completed")
            self.assertNotIn("ge-topical", rows)
            self.assertEqual(rows["ls-area"]["status"], "completed")
            for key in ("ahi", "writing-upper", "college-upper", "residence-units"):
                self.assertNotEqual(rows[key]["status"], "completed")
            if cert == "igetc":
                self.assertEqual(rows["writing-lower"]["status"], "completed")
        for cert, posted in (("igetc", False), ("partial", True), ("cal_getc", False)):
            rows = audit(major=LS, pathway="transfer", certification=cert, certificationPosted=posted)
            self.assertEqual(rows["ge-cert"]["status"], "review")
            self.assertEqual(rows["ge-topical"]["status"], "remaining")
        for posted, expected in ((True, "completed"), (False, "remaining")):
            rows = audit(major=AB, pathway="transfer", certification="cal_getc", certificationLote=True,
                         certificationPosted=posted)
            self.assertEqual(rows["ls-language"]["status"], expected)
        rows = audit(pathway="first_year", certification="igetc", certificationPosted=True)
        self.assertEqual(rows["ge-cert"]["status"], "review")

    def test_transfer_articulation_requires_independent_ge_evaluation(self):
        rows = audit([done("MAT 021A", origin="transfer")], major=LS, pathway="transfer")
        self.assertEqual(rows["ls-area"]["completed"], 4)
        self.assertEqual(rows["ge-se"]["completed"], 0)
        self.assertIn("college", rows["ge-evidence"]["detail"])


class CollegeAndSuggestionTests(unittest.TestCase):
    def test_residence_looks_only_at_last_45_and_counts_sessions(self):
        history = [done(code, FALL) for code in ("MAT 021A", "MAT 021B", "MAT 021C", "MAT 021D",
                                                "ECS 036A", "ECS 036B", "ECS 036C", "ECS 020",
                                                "ECN 001A", "ECN 001B", "SOC 001", "SOC 002")]
        history += [done("POL 001", WINTER, units=12, origin="transfer")]
        rows = audit(history, quarters={"Summer 2027": ["ANT 001"], SPRING: ["UWP 001"]})
        self.assertEqual(rows["residence-units"]["completed"] + rows["residence-units"]["planned"], 33)
        self.assertEqual(rows["residence-units"]["status"], "remaining")
        self.assertEqual(rows["residence-terms"]["planned"], 1.5)
        self.assertEqual(rows["residence-terms"]["completed"], 1)

    def test_college_specific_rules_and_AP_area(self):
        rows = audit([done("MAT 021A"), done("STA 100"), done("ECS 036C")], major=LS,
                     _ucGPA=1.95, apCredit={"Calculus BC": 5, "Statistics": 3})
        self.assertEqual(rows["ls-area"]["completed"], 24)
        self.assertEqual(rows["college-upper"]["completed"], 4)
        self.assertEqual(rows["gpa-university"]["status"], "remaining")
        self.assertNotIn("college-upper", audit(major=CS))
        self.assertEqual(audit(major=AB, pathway="transfer", certification="igetc",
                               certificationPosted=True)["ls-language"]["status"], "completed")
        self.assertNotEqual(audit(major=AB, pathway="transfer", certification="cal_getc",
                                  certificationPosted=True)["ls-language"]["status"], "completed")

    def test_college_gpa_uses_verified_subjects_and_weighted_active_attempts(self):
        attempts = [dict(course="ECS 036A", grade="A", units=4), dict(course="ECS 120", grade="F", units=4),
                    dict(course="ECS 122A", grade="D", units=2), dict(course="MAT 021B", grade="A", units=4)]
        rows = audit(_gpaAttempts=attempts)
        self.assertEqual(rows["gpa-engineering"]["completed"], 1.8)
        self.assertEqual(rows["gpa-engineering"]["status"], "remaining")
        pending = audit([done("ECS 020", grade=None)], _gpaAttempts=attempts, _ucGPA=2.2)
        self.assertEqual(pending["gpa-engineering"]["status"], "review")
        self.assertEqual(pending["gpa-university"]["status"], "review")
        evidence = dict(_gpaAttempts=attempts, _majors=["MAT 021B", "ECS 120"])
        self.assertEqual(audit(major=LS, **evidence)["gpa-major"]["status"], "review")
        rows = audit(major=LS, _majorProgramSupported=True, **evidence)
        self.assertEqual(rows["gpa-major"]["completed"], 2.0)
        self.assertEqual(rows["gpa-major"]["status"], "completed")
        self.assertEqual(rows["gpa-upper-major"]["status"], "remaining")

    def test_suggestions_cover_ge_and_swaps_use_open_courses(self):
        plan = {"history": [], "quarters": {}, "elwrTerm": "prior"}
        before = deepcopy(plan)
        for major in (CS, LS, AB):
            suggestions = b.suggestions(CATALOG, plan, major)
            ids = [item["course"] for item in suggestions]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertTrue(all(item["reason"] and item["source"].startswith("https:") for item in suggestions))
            self.assertTrue(any(item["swaps"] for item in suggestions))
            self.assertFalse(any(set(item["swaps"]) & set(ids) for item in suggestions))
            for item in suggestions:
                if item["course"] in b.OPEN:
                    for swap in item["swaps"]:
                        self.assertIn(swap, b.OPEN)
                        self.assertFalse(CATALOG["courses"][swap]["prerequisiteText"])
            rows = audit(major=major, quarters={WINTER: ids}, elwrTerm="prior")
            self.assertTrue(all(r["status"] == "planned" for r in rows.values() if r["area"] == "ge"))
            if major == AB:
                self.assertEqual(rows["ls-language"]["planned"], 15)
        self.assertEqual(before, plan)

    def test_suggestions_respect_certification_and_existing_courses(self):
        p = dict(history=[done("UWP 001")], quarters={}, pathway="transfer", certification="igetc",
                 certificationPosted=True, ahiSatisfied=True, elwrTerm="prior")
        items = b.suggestions(CATALOG, p, LS)
        self.assertEqual([item["course"] for item in items], ["UWP 101"])
        self.assertEqual(items[0]["minUnitsBefore"], 84)
        for major in CATALOG["majors"]:
            rows = b.evaluate(CATALOG, p, major)["rows"]
            self.assertTrue(all(r["effective"] and r["source"].startswith("https://") for r in rows))
            self.assertEqual(len({r["id"] for r in rows}), len(rows))
