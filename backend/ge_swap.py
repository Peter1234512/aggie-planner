"""Trade a GE class for another one in the same quarter, only when nothing gets worse.

Every trade is checked by the same audit the plan page uses (routes.evaluate_selected), so a trade can't
open a GE type, drop American History & Institutions, leave the plan short of 180 units or put a class
before one it needs. The class stays in its quarter, so the finish quarter never moves.
"""
from __future__ import annotations

from . import breadth, ge_likes, routes
from .sections import REAL_OFFERINGS


OKAY = {"met": 0, "conditional": 0, "review": 1, "missing": 2}


def out_of_order(before, after):
    """Checks a change makes worse: a planned class loses one it needs first, or a new class doesn't have one."""
    was = {(c["course"], c["term"]): OKAY[c["status"]] for c in before["checks"]}
    return [c for c in after["checks"] if OKAY[c["status"]] > was.get((c["course"], c["term"]), 1)]


def uncovered(row):
    """True for an open requirement, and for a GE one that's short of units while something else about it needs review."""
    return row["status"] == "remaining" or (row["status"] == "review" and row["id"].startswith("ge-")
                                            and row.get("target", 0) > row.get("completed", 0) + row.get("planned", 0))


def facts(evaluation):
    """What a trade must not make worse: open requirements, classes out of order, and units short of 180."""
    return dict(open={r["id"] for r in evaluation["requirements"] if uncovered(r)},
                checks=[dict(course=c["course"], term=c["term"], status=c["status"]) for c in evaluation["checks"]],
                short=max(0, evaluation["ledger"].get("remaining", 0)))


def worse(before, after):
    return bool(after["open"] - before["open"] or out_of_order(before, after) or after["short"] > before["short"])


def open_classes(catalog, plan):
    """GE classes that are easy to add: 3 to 5 units, no prerequisites, no credit limits, not taken, planned or skipped."""
    return [code for code, *_ in breadth._pool(catalog, plan, breadth.OPEN)[1]]


def put(plan, term, old, new):
    return dict(plan, quarters={t: [new if t == term and c == old else c for c in q] for t, q in plan["quarters"].items()})


def _quick(catalog, plan, major):
    """The GE, history, writing and unit rows alone: ten times faster than the full audit, and enough to say no."""
    rows = breadth.evaluate(catalog, plan, major)["rows"]
    return {r["id"] for r in rows if uncovered(r)}


def _units(catalog, codes):
    return sum(catalog["courses"].get(c, {}).get("units") or 0 for c in codes)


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


def like(catalog, plan, major, spots, likes, limit, fits=None, rated=None):
    """Trade app-picked GEs for classes the student likes. (plan, {old: new}, {class that stays: why}).

    A trade keeps the class's quarter, and is only made when the full audit gets no worse and the quarter stays
    within `limit` units (or doesn't grow). In a quarter with posted classes, only posted ones are used.
    fits(quarter, classes, class): whether posted times fit the week. A class that fits is only traded for one that does.
    rated: {class: average rating}, for Easiest first.
    """
    liked = set(ge_likes.liked(catalog, likes, rated))
    if likes.get("intro"):
        liked = {c for c in liked if ge_likes._lower(c)}
    courses, stays, todo = catalog["courses"], {}, []
    for term, code in spots:
        if code in liked:
            stays[code] = "liked"
        else:
            todo.append((term, code))
    now, bad, traded = facts(routes.evaluate_selected(catalog, plan, major)), _quick(catalog, plan, major), {}
    order = list(ge_likes.chosen(catalog, likes, ge_likes.pool(catalog, plan, likes), rated))
    for term, code in todo:
        room = max(limit, _units(catalog, plan["quarters"][term])) - _units(catalog, plan["quarters"][term]) + courses[code]["units"]
        posted = set(catalog.get("available", {}).get(term, ())) if term in REAL_OFFERINGS else None
        taken = {ge_likes.base(c, courses) for q in plan["quarters"].values() for c in q}
        in_time = bool(fits and posted is not None and fits(term, plan["quarters"][term], code))
        for other in order:
            if (ge_likes.base(other, courses) in taken or courses[other]["units"] > room
                    or (posted is not None and other not in posted) or not breadth.designations(other, term)):
                continue
            trial = put(plan, term, code, other)
            if _quick(catalog, trial, major) - bad or (in_time and not fits(term, trial["quarters"][term], other)):
                continue
            audit = routes.evaluate_selected(catalog, trial, major)
            after = facts(audit)
            # "review" can mean a prerequisite the student hasn't planned, so only a class that's clearly okay is used.
            clear = all(c["status"] in ("met", "conditional") for c in audit["checks"] if c["course"] == other)
            if clear and not worse(now, after):
                plan, now, traded[code] = trial, after, other
                bad = _quick(catalog, plan, major)
                order.remove(other)
                break
    # What only this class covers: the rules that open up in the final plan when it's taken out.
    for term, code in todo:
        if code not in traded:
            without = dict(plan, quarters={t: [c for c in q if c != code] for t, q in plan["quarters"].items()})
            stays[code] = sorted(_quick(catalog, without, major) - bad)
    return plan, traded, stays
