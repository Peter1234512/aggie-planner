"""Turn engine results into the few answers a student needs."""
from __future__ import annotations

from backend.degree import term_rank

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


def roles(evaluation):
    """What each planned or finished class counts for, in plain words."""
    found = {}
    for row in evaluation["requirements"] + evaluation.get("breadth", {}).get("rows", []):
        kind = KINDS.get(row.get("area"), "")
        if row.get("id", "").startswith("ge-"):
            kind = "GE"
        for code in row.get("counted", []):
            found.setdefault(code, set()).add(kind or "Degree rule")
    return {code: sorted(k for k in kinds if k) for code, kinds in found.items()}


def to_fix(gpa):
    return [row for row in gpa["problems"] if row["state"] == "action"]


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
