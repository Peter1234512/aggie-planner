"""Plain GPA answers built on the credit ledger.

The ledger already applies the UC Davis repeat rule: within the first 16
repeated units, only the latest letter grade counts. This module groups those
counted attempts into the numbers a student actually asks about, and runs
"what if" projections by re-running the same ledger with hypothetical grades.
"""
from __future__ import annotations

import copy

from .credits import POINTS, normalize
from .degree import term_rank

LOW = ("F", "NP", "D-", "D", "D+")
LABELS = {
    "F": "Failed", "NP": "Not passed", "D-": "Low grade", "D": "Low grade", "D+": "Low grade",
    "I": "Incomplete", "W": "Withdrew",
}
# Grades a student can pick in the what-if tool, best first.
CHOICES = ["A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "D-", "F"]


def _average(rows):
    units = sum(r["units"] for r in rows)
    points = sum(POINTS[r["grade"]] * r["units"] for r in rows)
    return (round(points / units, 3) if units else None), units, points


def major_courses(catalog, major_id):
    """Every course code named by the major's rules or catalog groups."""
    from . import routes
    codes = set()
    program = routes.PROGRAMS.get(major_id)
    if program:
        for group in program.get("groups", []):
            codes.update(group[1:])
        for choice in program.get("choices", []):
            codes.update(choice[2:])
        codes.update(program.get("petition", []))
    for group in catalog["majors"].get(major_id, {}).get("groups", []):
        codes.update(group.get("courses", []))
    return codes


def _planned_terms(plan):
    return {code: term for term, codes in plan.get("quarters", {}).items() for code in codes}


def trouble(plan):
    """Failed, low, incomplete or withdrawn attempts and what happens next."""
    history = plan.get("history", [])
    planned = _planned_terms(plan)
    rows = []
    for attempt in history:
        grade = attempt.get("grade")
        if attempt.get("status") != "completed" or grade not in (*LOW, "I", "W"):
            continue
        code, when = attempt["course"], term_rank(attempt.get("term"))
        later = [h for h in history if h["course"] == code and h is not attempt
                 and term_rank(h.get("term")) > when]
        if later:
            latest = max(later, key=lambda h: term_rank(h.get("term")))
            state = "in_progress" if latest.get("status") == "in_progress" else "retaken"
            detail = (f"You're retaking it in {latest.get('term') or 'a later quarter'}."
                      if state == "in_progress" else
                      f"You retook it in {latest.get('term') or 'a later quarter'}"
                      + (f" and got {latest['grade']}." if latest.get("grade") else "."))
        elif code in planned and term_rank(planned[code]) > when:
            state, detail = "planned", f"Retake planned for {planned[code]}."
        elif grade == "I":
            state, detail = "action", "Finish the work with your instructor so a grade can post."
        elif grade == "W":
            state, detail = "action", "No GPA effect. Take it again if you still need it."
        else:
            state, detail = "action", "Add a retake to your plan. A new grade replaces this one in your GPA."
        rows.append(dict(course=code, term=attempt.get("term"), grade=grade,
                         label=LABELS.get(grade, "Low grade"), state=state, detail=detail))
    return rows


def _gpa_of(catalog, plan, major_id):
    return normalize(catalog, plan, major_id)[1]


def _with_guesses(plan, guesses):
    """Turn planned courses with a guessed grade into completed history."""
    trial = copy.deepcopy(plan)
    planned = _planned_terms(trial)
    for code, grade in guesses.items():
        if grade not in POINTS or code not in planned:
            continue
        term = planned[code]
        trial["quarters"][term] = [c for c in trial["quarters"][term] if c != code]
        trial.setdefault("history", []).append(
            dict(course=code, status="completed", grade=grade, term=term, units=None))
    return trial


def what_if(catalog, plan, major_id, guesses):
    """GPA after the planned courses in `guesses` finish with those grades."""
    ledger = _gpa_of(catalog, _with_guesses(plan, guesses), major_id)
    return ledger.get("gpa")


def needed_average(current, units, target, future_units):
    """Average grade points needed on `future_units` to reach `target`."""
    if future_units <= 0:
        return None
    need = (target * (units + future_units) - (current or 0) * units) / future_units
    return round(need, 3)


def grade_for(points):
    """The lowest letter grade at or above a grade-point average."""
    if points is None:
        return None
    if points <= 0:
        return "F"
    for grade in reversed(CHOICES):
        if POINTS[grade] >= points - 1e-9:
            return grade
    return None  # Above 4.0: not reachable.


def _after_retakes(catalog, plan, ledger, major_id):
    """(average, units) that stay once the planned retakes replace the grades they can.

    The ledger decides which old grades go, so the 16-unit repeat limit holds.
    """
    tried = {h["course"] for h in plan.get("history", []) if h.get("grade") in POINTS}
    again = {c: term for c, term in _planned_terms(plan).items() if c in tried}  # In plan order, as the limit counts them.
    counted = ledger.get("gpaAttempts", [])
    if again:
        trial = _with_guesses(plan, dict.fromkeys(again, "A"))
        counted = [r for r in _gpa_of(catalog, trial, major_id).get("gpaAttempts", []) if again.get(r["course"], "") != r.get("term")]
    value, units, _ = _average(counted)
    return value, units


def summary(catalog, plan, ledger, major_id, targets=(2.0, 3.0, 3.2, 3.5)):
    """Overall, per-quarter and major GPA plus retake effects and targets."""
    counted = ledger.get("gpaAttempts", [])
    overall, units, points = _average(counted)

    by_term = {}
    for h in plan.get("history", []):
        if h.get("status") == "completed" and h.get("grade") in POINTS and h.get("term"):
            course = catalog["courses"].get(h["course"])
            amount = h.get("units") or (course or {}).get("units") or 0
            by_term.setdefault(h["term"], []).append(dict(grade=h["grade"], units=amount))
    terms = []
    for term in sorted(by_term, key=term_rank):
        value, term_units, _ = _average(by_term[term])
        terms.append(dict(term=term, gpa=value, units=term_units))

    major_codes = major_courses(catalog, major_id) if major_id else set()
    major_gpa, major_units, _ = _average([r for r in counted if r["course"] in major_codes])

    # Each low grade without a later attempt: what a B on the retake would do.
    problems = trouble(plan)
    planned = _planned_terms(plan)
    for row in problems:
        if row["state"] not in ("action", "planned") or row["grade"] not in LOW:
            continue
        trial = copy.deepcopy(plan)
        if row["course"] in planned:
            trial = _with_guesses(trial, {row["course"]: "B"})
        else:
            trial["history"].append(dict(course=row["course"], status="completed", grade="B",
                                         term="Summer 2099", units=None))
        row["gpaAfterB"] = _gpa_of(catalog, trial, major_id).get("gpa")

    future = sum(catalog["courses"][c]["units"] for codes in plan.get("quarters", {}).values()
                 for c in codes if c in catalog["courses"])
    goal = []
    stays, stays_units = _after_retakes(catalog, plan, ledger, major_id)
    for target in targets:
        need = needed_average(stays, stays_units, target, future) if units else None
        goal.append(dict(target=target, need=need,
                         grade=grade_for(need) if need is not None else None,
                         reached=bool(overall is not None and overall >= target)))
    return dict(overall=overall, units=units, points=round(points, 3), terms=terms,
                major=major_gpa, majorUnits=major_units, problems=problems,
                plannedUnits=future, stays=stays, staysUnits=stays_units, targets=goal, choices=CHOICES)
