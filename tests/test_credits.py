"""End-to-end evidence cases for the independent quarter-unit ledger."""
from copy import deepcopy
from unittest import TestCase

from backend.credits import EXAM_YEARS, RULES, exam_options, normalize
from backend.seed import CATALOG, CS


def attempt(course="MAT 021A", grade="A", term="Fall 2026", status="completed", **kwargs):
    return dict(course=course, grade=grade, term=term, status=status, **kwargs)


def exam(name, score=5, year=2026, posted=True):
    return dict(name=name, score=score, year=year, posted=posted)


def external(label, units, code=None, kind="transfer", approved=True, posted=True, **kwargs):
    return dict(label=label, units=units, course=code, kind=kind, approved=approved, posted=posted, **kwargs)


def calculate(**plan):
    immutable = deepcopy(plan)
    normalized, ledger = normalize(CATALOG, plan, CS)
    assert plan == immutable
    return normalized, ledger


class Exams(TestCase):
    def test_complete_chart_has_provenance_and_totals_for_every_threshold(self):
        self.assertEqual(EXAM_YEARS, (2022, 2023, 2024, 2025, 2026))
        verified = [n for n in exam_options() if not RULES["exams"][n].get("review")]
        self.assertEqual(len(verified), 39)
        for name in verified:
            for year in EXAM_YEARS:
                for score in (3, 4, 5):
                    with self.subTest(name=name, year=year, score=score):
                        plan, ledger = calculate(exams=[exam(name, score, year)])
                        entry, = ledger["entries"]
                        self.assertTrue(entry["source"].startswith("https://"))
                        self.assertTrue(entry["effective"])
                        self.assertIsNone(ledger["gpa"])
                        self.assertEqual(ledger["earned"], ledger["exam"])
                        self.assertEqual(ledger["earned"], ledger["extraUnits"] +
                                         sum(h["earnedUnits"] for h in plan["history"]))
                        if name == "African American Studies" and year < 2024:
                            self.assertEqual(entry["status"], "review")
                        elif name in ("Seminar", "Research"):
                            self.assertEqual(ledger["exam"], 0)
                            self.assertEqual(plan["apCredit"][name], score)
                        else:
                            self.assertIn(ledger["exam"], (4, 8))

    def test_no_fallback_for_unknown_year_failed_or_unknown_subject(self):
        # An unposted qualifying score is expected credit now: see tests/test_ap_credit.py.
        for item in (exam("Physics 1", 2), exam("Biology", 5, 2021),
                     exam("Biology", 5, 2027), exam("Biology", 4, None), exam("Mystery"),
                     exam("Calculus AB", True), exam("African American Studies", 5, 2023)):
            with self.subTest(item=item):
                plan, ledger = calculate(exams=[item])
                self.assertFalse(plan["apCredit"])
                self.assertFalse(plan["history"])
                self.assertEqual(ledger["earned"], 0)
                self.assertTrue(ledger["entries"][0]["detail"])

    def test_exam_only_receives_units_unless_equivalence_is_explicit(self):
        plan, ledger = calculate(exams=[exam("Computer Science Principles"),
                                        exam("Calculus AB", 3), exam("Psychology", 4)])
        self.assertEqual(ledger["exam"], 16)
        self.assertEqual(ledger["extraUnits"], 16)
        self.assertFalse(plan["history"])
        self.assertFalse(plan["examPrereqs"])

    def test_pre_admission_exam_gate_and_legacy_language_pool(self):
        plan, ledger = calculate(admissionTerm="Fall 2025", exams=[exam("Art History", year=2026)])
        self.assertFalse(plan["apCredit"])
        self.assertEqual(ledger["exam"], 0)
        self.assertIn("high school", ledger["messages"][0])
        for year, units in [(2024, 8), (2026, 16)]:
            _, ledger = calculate(exams=[exam("French Language and Culture", year=year),
                                         exam("Italian Language and Culture", year=year)])
            self.assertEqual(ledger["exam"], units)

    def test_calculus_sequence_uses_exam_year_and_one_alternative_without_letter_grade(self):
        for year, score, codes in [(2023, 3, ["MAT 021A"]), (2024, 3, []), (2026, 3, []),
                                   (2026, 4, ["MAT 021A"]), (2026, 5, ["MAT 021A", "MAT 021B"])]:
            with self.subTest(year=year, score=score):
                plan, ledger = calculate(exams=[exam("Calculus BC", score, year)])
                self.assertEqual(plan["examCourses"], codes)
                self.assertTrue(all(h["grade"] is None for h in plan["history"]))
                self.assertEqual(ledger["exam"], 8)
                self.assertEqual(plan["examPrereqs"].get("MAT 021B"), ["MAT 021A"] if codes else None)
                self.assertIn(str(year), ledger["entries"][0]["effective"])
        plan, ledger = calculate(exams=[exam("Calculus BC", 3), exam("Calculus AB", 4)])
        self.assertEqual(plan["examCourses"], ["MAT 021A"])
        self.assertEqual(ledger["exam"], 8)

    def test_shared_exam_caps_and_duplicate_attempts_do_not_depend_on_order(self):
        for items, expected in [
            ([exam("English Language and Composition", 3),
              exam("English Literature and Composition", 4)], 8),
            ([exam("Drawing"), exam("2-D Art and Design"), exam("3-D Art and Design")], 8),
            ([exam("Calculus AB"), exam("Calculus BC")], 8),
            ([exam("Physics C: Mechanics"), exam("Physics C: Electricity and Magnetism")], 8),
            ([exam("Physics 1"), exam("Physics 2"), exam("Physics C: Mechanics")], 8),
            ([exam("Psychology", 3, 2023), exam("Psychology")], 4),
            ([exam("Macroeconomics"), exam("Microeconomics")], 8),
        ]:
            with self.subTest(exams=items):
                plan, ledger = calculate(exams=items)
                reverse, other = calculate(exams=items[::-1])
                self.assertEqual(ledger["exam"], expected)
                self.assertEqual(other, ledger)
                self.assertEqual(plan["history"], reverse["history"])
        self.assertEqual(calculate(exams=[exam("Psychology", 3), exam("Psychology")])[0]["examCourses"],
                         ["PSC 001"])

    def test_exam_and_course_duplicates_use_exact_chart_exception(self):
        for name, code, exam_units, extra in [
            ("Computer Science A", "ECS 032A", 8, 0), ("Computer Science A", "ECS 032AV", 8, 0),
            ("Biology", "BIS 010", 8, 0), ("English Language and Composition", "ENL 003", 8, 0),
            ("Chemistry", "CHE 002A", 8, 5), ("Calculus AB", "MAT 021A", 4, 4),
            ("Calculus AB", "MAT 012", 4, 0), ("Statistics", "STA 013", 4, 4),
        ]:
            with self.subTest(name=name, code=code):
                plan, ledger = calculate(exams=[exam(name)], history=[attempt(code)])
                self.assertEqual(ledger["earned"], exam_units + extra)
                self.assertEqual(ledger["ucd"], extra)
                self.assertEqual(len(plan["history"]), len(set(h["course"] for h in plan["history"])))
                _, projected = calculate(exams=[exam(name)], quarters={"Winter 2027": [code]})
                self.assertEqual(projected["planned"], extra)
        self.assertEqual(calculate(exams=[exam("Microeconomics", 4, 2022)],
                                   history=[attempt("ECN 001A")])[1]["ucd"], 0)
        self.assertEqual(calculate(exams=[exam("Microeconomics", 4, 2023)],
                                   history=[attempt("ECN 001A")])[1]["ucd"], 4)


class Attempts(TestCase):
    def test_missing_weak_noncredit_and_passing_grades_are_distinct(self):
        for grade, earned, can_repeat, gpa in [
            ("D+", 4, True, 1.3), ("C-", 4, False, 1.7), ("F", 0, True, 0),
            ("W", 0, True, None), ("I", 0, False, None), ("P", 4, False, None),
            ("NP", 0, True, None), (None, 4, False, None),
        ]:
            with self.subTest(grade=grade):
                plan, ledger = calculate(history=[attempt(grade=grade)])
                h, = plan["history"]
                self.assertEqual((h["grade"], h["retake"]), (grade, can_repeat))
                self.assertEqual(ledger["earned"], earned)
                self.assertEqual(ledger["gpa"], gpa)
                if grade is None or grade == "I":
                    self.assertTrue(ledger["messages"])

    def test_latest_permitted_attempt_supplies_grade_and_keeps_posting_date(self):
        earlier = attempt(grade="D+", id="low")
        later = attempt(grade="C-", term="Winter 2027", gradePostedTerm="Spring 2027", id="high")
        plan, ledger = calculate(history=[later, earlier])
        h, = plan["history"]
        self.assertEqual((h["grade"], h["gradePostedTerm"]), ("C-", "Spring 2027"))
        self.assertEqual(ledger["gpa"], 1.7)
        self.assertEqual(ledger["earned"], 4)
        self.assertEqual([e["attemptId"] for e in ledger["entries"]], ["low", "high"])
        self.assertTrue(h["repeatApproval"])
        self.assertEqual(ledger["gpaAttempts"][0]["gradePostedTerm"], "Spring 2027")

    def test_repeat_replacement_limit_does_not_partially_erase_gpa(self):
        courses = ["MAT 021A", "MAT 021B", "MAT 021C", "MAT 021D", "ECS 020"]
        history = [attempt(c, "F") for c in courses] + [attempt(c, "A", "Winter 2027") for c in courses]
        _, ledger = calculate(history=history)
        self.assertEqual((ledger["earned"], ledger["repeatUnits"]), (20, 20))
        self.assertEqual(len(ledger["gpaAttempts"]), 6)
        self.assertEqual(ledger["gpa"], round(20 * 4 / 24, 5))

    def test_passing_repeat_and_illegal_pnp_repeat_require_review(self):
        for old, new in [("C-", "A"), ("D", "P"), ("I", "B")]:
            with self.subTest(old=old, new=new):
                plan, ledger = calculate(history=[attempt(grade=old), attempt(grade=new, term="Winter 2027")])
                self.assertEqual(plan["history"][0]["grade"], old)
                self.assertTrue(ledger["messages"])

    def test_third_enrollment_needs_approval_and_withdrawal_is_not_a_repeat(self):
        cases = [attempt(grade="F"), attempt(grade="D", term="Winter 2027"),
                 attempt(grade="B", term="Spring 2027")]
        plan, ledger = calculate(history=cases)
        self.assertEqual(plan["history"][0]["grade"], "D")
        self.assertIn("dean approval", " ".join(ledger["messages"]))
        plan, ledger = calculate(history=cases, approvals=[dict(kind="restriction", course="MAT 021A",
                                                               term="Spring 2027", note="Reported approval")])
        self.assertEqual(plan["history"][0]["grade"], "B")
        self.assertEqual(ledger["earned"], 4)
        self.assertEqual(calculate(history=[attempt(grade="W"), cases[1], cases[2]])[1]["gpa"], 3)

    def test_planned_and_current_repeats_add_only_new_degree_units(self):
        for grade, earned, future in [("D+", 4, 0), ("F", 0, 4)]:
            with self.subTest(grade=grade):
                plan, ledger = calculate(history=[attempt(grade=grade),
                                                  attempt(grade=None, status="in_progress", term="Winter 2027")])
                self.assertEqual((ledger["earned"], ledger["inProgress"], ledger["enrolled"]),
                                 (earned, future, 4))
                self.assertEqual(plan["history"][0]["previousGrade"], grade)
                plan, ledger = calculate(history=[attempt(grade=grade)], quarters={"Winter 2027": ["MAT 021A"]})
                self.assertEqual((ledger["planned"], plan["projectedCredit"]["MAT 021A"]), (future, future))
                self.assertEqual(ledger["remaining"], 176)

    def test_cross_listing_and_directional_partial_credit_affect_net_units(self):
        for first, later, amount in [("EEC 173A", "ECS 152A", 0), ("ECS 032A", "ECS 036A", 2),
                                     ("MAT 022A", "MAT 067", 1), ("MAT 067", "MAT 022A", 0),
                                     ("MAT 017A", "MAT 021A", 2), ("STA 013", "STA 035A", 2),
                                     ("STA 013", "STA 032", 2), ("STA 032", "STA 035A", 0)]:
            with self.subTest(first=first, later=later):
                plan, ledger = calculate(history=[attempt(first)], quarters={"Winter 2027": [later]})
                self.assertEqual(plan["projectedCredit"][later], amount)
                self.assertEqual(ledger["planned"], amount)
                _, ledger = calculate(history=[attempt(first), attempt(later, term="Winter 2027")])
                self.assertEqual(ledger["earned"], CATALOG["courses"][first]["units"] + amount)

    def test_advanced_study_requires_prior_units_and_respects_variable_credit(self):
        h = [attempt("AAS 199", "P", units=2.5)]
        self.assertEqual(calculate(history=h)[1]["earned"], 0)
        _, ledger = calculate(history=h, external=[external("Transfer statement", 84)])
        self.assertEqual(ledger["earned"], 86.5)

    def test_term_and_cumulative_special_course_caps(self):
        _, ledger = calculate(history=[attempt("AAS 099", "P", units=4), attempt("ECS 099", "P", units=3)])
        self.assertEqual(ledger["earned"], 5)
        _, ledger = calculate(history=[attempt("AAS 192", "P", units=8),
                                       attempt("HIS 192", "P", "Winter 2027", units=8)],
                              external=[external("Transfer statement", 84)])
        self.assertEqual(ledger["ucd"], 15)
        self.assertIn("15 units", " ".join(ledger["messages"]))

    def test_past_and_projected_rules_have_distinct_effective_labels(self):
        _, ledger = calculate(history=[attempt("MAT 017A", term="Winter 2025"),
                                       attempt("MAT 021A", term="Spring 2025")],
                              quarters={"Fall 2028": ["STA 013"]})
        self.assertIn("historical", ledger["entries"][1]["effective"])
        self.assertIn("withheld", ledger["entries"][1]["detail"])
        self.assertIn("projected", ledger["entries"][-1]["effective"])


class PostedCredit(TestCase):
    def test_external_units_require_posting_and_approval_controls_course_evidence(self):
        plan, ledger = calculate(external=[
            external("School A credit", 4.5, "MAT 021A", grade="A"),
            external("College seminar", 3, "ECS 020", kind="dual", approved=False),
            external("Pending", 4, "ECS 036A", posted=False),
            external("IB Literature HL", 8, kind="ib"),
            external("Other posted credit", 2, kind="other"),
        ])
        self.assertEqual([h["course"] for h in plan["history"]], ["MAT 021A"])
        self.assertEqual(plan["history"][0]["grade"], "A")
        self.assertEqual((ledger["transfer"], ledger["exam"], ledger["extraUnits"]), (9.5, 8, 13))
        self.assertEqual(ledger["earned"], 17.5)
        self.assertIsNone(ledger["gpa"])

    def test_lower_division_cap_preserves_subject_evidence_and_exempts_exams_and_upper_work(self):
        plan, ledger = calculate(external=[external("Other coursework", 105),
                                            external("Math", 4, "MAT 021A", grade="C-"),
                                            external("Upper", 3, "ECS 122A", grade="A"),
                                            external("IB Math", 8, kind="ib")])
        self.assertEqual((ledger["earned"], ledger["transfer"], ledger["exam"]), (116, 108, 8))
        self.assertEqual(plan["history"][0]["course"], "MAT 021A")
        self.assertEqual(plan["history"][0]["earnedUnits"], 0)
        self.assertIn("105-unit", " ".join(ledger["messages"]))

    def test_ap_ib_and_reentered_outside_credit_do_not_count_twice(self):
        posting = external("College course", 4, "MAT 021A", grade="C")
        plan, ledger = calculate(exams=[exam("Biology")], external=[
            external("IB Biology", 8, "BIS 010", kind="ib"), posting, posting,
        ])
        self.assertEqual(ledger["earned"], 12)
        self.assertEqual(len(plan["history"]), 2)
        self.assertTrue(any("AP/IB" in m for m in ledger["messages"]))

    def test_empty_record_has_no_credit_and_repeated_calls_are_deterministic(self):
        plan, ledger = calculate()
        self.assertEqual((ledger["earned"], ledger["inProgress"], ledger["planned"], ledger["remaining"]),
                         (0, 0, 0, 180))
        self.assertFalse(plan["history"])
        raw = dict(history=[attempt()], exams=[exam("Art History")])
        self.assertEqual(calculate(**raw), calculate(**raw))
