"""Trade a GE class for another one in the same quarter, only when nothing gets worse.

Every trade is checked by the same audit the plan page uses (routes.evaluate_selected), so a trade can't
open a GE type, drop American History & Institutions, leave the plan short of 180 units or put a class
before one it needs. The class stays in its quarter, so the finish quarter never moves.
"""
from __future__ import annotations

from . import breadth, routes


def facts(evaluation):
    """What a trade must not make worse: open requirements, classes out of order, and units short of 180."""
    return dict(open={r["id"] for r in evaluation["requirements"] if r["status"] == "remaining"},
                order={(c["course"], c["term"]) for c in evaluation["checks"] if c["status"] == "missing"},
                short=max(0, evaluation["ledger"].get("remaining", 0)))


def worse(before, after):
    return bool(after["open"] - before["open"] or after["order"] - before["order"] or after["short"] > before["short"])


def open_classes(catalog, plan):
    """GE classes that are easy to add: 3 to 5 units, no prerequisites, no credit limits, not taken, planned or skipped."""
    return [code for code, *_ in breadth._pool(catalog, plan, breadth.OPEN)[1]]


def put(plan, term, old, new):
    return dict(plan, quarters={t: [new if t == term and c == old else c for c in q] for t, q in plan["quarters"].items()})


def trade(catalog, plan, major, spots, choices, tries=150):
    """(plan, {old class: new class}) after trading each (quarter, class) spot for the first choice that works.

    choices(plan, quarter, class): the classes to try, best first. A spot with no choice that works stays.
    tries: the most audits to run, so a long list can't make the page slow.
    """
    now, traded = facts(routes.evaluate_selected(catalog, plan, major)), {}
    for term, code in spots:
        for other in choices(plan, term, code):
            if tries <= 0:
                return plan, traded
            tries -= 1
            trial = put(plan, term, code, other)
            after = facts(routes.evaluate_selected(catalog, trial, major))
            if not worse(now, after):
                plan, now, traded[code] = trial, after, other
                break
    return plan, traded
