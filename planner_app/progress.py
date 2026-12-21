"""Turn engine results into the few answers a student needs."""
from __future__ import annotations

from backend.degree import term_rank

from . import engine
from .engine import TERMS

KINDS = {"major": "Major", "ge": "GE", "college": "College rule", "university": "UC rule"}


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
