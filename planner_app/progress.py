"""Turn engine results into the few answers a student needs."""
from __future__ import annotations

from backend.degree import term_rank
from backend.ge_picker import AREAS

from . import engine
from .engine import TERMS

KINDS = {"major": "Major", "minor": "Minor", "ge": "GE", "college": "College rule", "university": "UC rule"}


def future_terms(plan, profile):
    start = engine.start_term(plan, profile["summers"])
    return [t for t in TERMS[TERMS.index(start):] if plan["quarters"].get(t)]


def finish(plan, profile, evaluation):
    """Does the plan finish the degree, and when?"""
    quarters = future_terms(plan, profile)
    missing = [r for r in evaluation["requirements"] if r["status"] == "remaining"]
    units_left = max(0, evaluation["ledger"].get("remaining", 0))
    complete = bool(quarters) and not missing and units_left <= 0
    last = quarters[-1] if quarters else None
    on_time = bool(complete and term_rank(last) <= term_rank(profile["graduation"]))
    return dict(complete=complete, last=last, on_time=on_time, missing=missing,
                units_left=units_left, quarters=quarters)


def problems(evaluation):
    """Planned classes the student can't take yet (a real prerequisite gap)."""
    return [c for c in evaluation["checks"] if c["status"] == "missing"]


def double_checks(evaluation):
    return [c for c in evaluation["checks"] if c["status"] == "review"]


# Rules that count nearly every class. They don't say what a class is for.
EVERY = {"units", "college-upper", "residence-terms", "residence-units", "ls-residence", "ls-major-residence", "ls-area",
         "gpa-university", "gpa-major", "gpa-upper-major"}


def roles(evaluation):
    """What each planned or finished class counts for, in plain words."""
    found = {}
    for row in evaluation["requirements"] + evaluation.get("breadth", {}).get("rows", []):
        if row.get("id") in EVERY:
            continue
        kind = KINDS.get(row.get("area"), "")
        if row.get("id", "").startswith("ge-"):
            kind = "GE"
        for code in row.get("counted", []):
            found.setdefault(code, set()).add(kind or "Degree rule")
    return {code: sorted(k for k in kinds if k) for code, kinds in found.items()}


def counts_for(evaluation):
    """{class: [what it fills, in plain words]}, from the rows that really counted it."""
    names = {"ge-" + code.lower(): name for code, (name, _) in AREAS.items()}
    names.update({"writing-lower": "English Composition", "writing-upper": "English Composition",
                  "ahi": "American History & Institutions"})
    found = {}
    for row in evaluation["requirements"]:
        name = {"major": "Major", "minor": "Minor"}.get(row["area"]) or names.get(row["id"])
        for code in row.get("counted", []) if name else ():
            if name not in found.setdefault(code, []):
                found[code].append(name)
    first = ["Major", "Minor"]
    return {code: sorted(said, key=lambda n: first.index(n) if n in first else 2) for code, said in found.items()}


def kind(code, roles, reasons, retakes=()):
    """(role, words) for one planned class: Major, Minor, GE, Writing, Retake or Free choice."""
    found = roles.get(code, [])
    reason = reasons.get(code, "")
    if code in retakes:
        return "retake", "Retake"
    if "Major" in found:
        return "major", "Major · Minor" if "Minor" in found else "Major · GE" if "GE" in found else "Major"
    if "Minor" in found:
        return "minor", "Minor · GE" if "GE" in found else "Minor"
    if code.startswith("UWP") or "composition" in reason.lower():
        return "writing", "Writing"
    if "GE" in found or reason.startswith("Covers "):  # A GE pick is still one when another class fills its area.
        return "ge", "GE"
    if reason.startswith("Preparation for "):
        goal = reason.removeprefix("Preparation for ").split(" · ")[0]
        return "minor" if kind(goal, roles, reasons, retakes)[0] == "minor" else "major", "Prep for " + goal
    if reason.startswith("Elective") or not found:
        return "free", "Free choice"
    return "major", "Required"


def retakes(plan):
    """Classes with a grade low enough to plan a retake."""
    return {h["course"] for h in plan["history"] if h.get("grade") in ("F", "NP", "D+", "D", "D-")}


def to_fix(gpa):
    return [row for row in gpa["problems"] if row["state"] == "action"]


def grades_to_enter(plan, today=None):
    """Quarters that are over but still have classes marked "taking now" or planned: [{term, courses}], oldest first."""
    rows = [(h["term"], h["course"]) for h in plan["history"] if h.get("status") == "in_progress" and h.get("term")]
    rows += [(term, code) for term, codes in plan["quarters"].items() for code in codes]
    over = {}
    for term, code in rows:
        if engine.quarter_over(term, today):
            over.setdefault(term, []).append(code)
    return [dict(term=t, courses=over[t]) for t in sorted(over, key=term_rank)]


def school_terms(first, last):
    """Every quarter label from `first` to `last`, in order."""
    out = []
    for year in range(int(first.split()[1]), int(last.split()[1]) + 1):
        for season in ("Winter", "Spring", "Summer", "Fall"):
            term = f"{season} {year}"
            if term_rank(first) <= term_rank(term) <= term_rank(last):
                out.append(term)
    return out


def timeline(plan, profile, quarters=None):
    """Quarters already taken (with their grades), then planned ones through graduation.

    Returns (rows, start). Each row: term, past, history (past only) and codes
    (future only). Summers show only when they have classes or summers are okay.
    """
    quarters = plan["quarters"] if quarters is None else quarters
    start = engine.start_term(plan, profile["summers"])
    taken = {}
    for item in plan["history"]:
        if item.get("term"):
            taken.setdefault(item["term"], []).append(item)
    planned = [t for t in TERMS[TERMS.index(start):] if quarters.get(t)]
    last = max([profile["graduation"], start, *planned], key=term_rank)
    first = min([start, *taken], key=term_rank)
    rows = []
    for term in school_terms(first, last):
        summer = term.startswith("Summer")
        if term_rank(term) < term_rank(start):
            if summer and not taken.get(term):
                continue
            rows.append(dict(term=term, past=True, history=taken.get(term, []), codes=[]))
        else:
            codes = list(quarters.get(term, []))
            if summer and not profile["summers"] and not codes:
                continue
            rows.append(dict(term=term, past=False, history=[], codes=codes))
    return rows, start


def quarter_state(row, start, goal):
    """done, next, plan, empty or late: how a quarter looks in the pictures."""
    if row["past"]:
        return "done"
    if row["term"] == start:
        return "next"
    if term_rank(row["term"]) > term_rank(goal):
        return "late" if row["codes"] else "plan"
    return "plan" if row["codes"] else "empty"
