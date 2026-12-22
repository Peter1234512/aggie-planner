"""The weekly reset: once a week, look back, look ahead, and pick when and where for each step.

There is no study of the popular "Sunday reset" itself. Its parts come from research that does
exist. Time management is moderately related to academic achievement and well-being (Aeon, Faber
& Panaccio, 2021, 158 studies). Saying exactly when and where you'll act ("if it's Tuesday at 2,
then I'll do practice test 1 at the library") helped people reach their goals, with an average
effect of d = .65 across 94 tests (Gollwitzer & Sheeran, 2006). The rest is plain bookkeeping:
what was left over, what's coming, and grades to enter once a quarter is over.
"""
from __future__ import annotations

import collections
import datetime as dt

from . import deadlines
from .degree import term_rank

GOLLWITZER = "https://doi.org/10.1016/S0065-2601(06)38002-1"  # Adv. Exp. Soc. Psychol. 38, 69-119
AEON = "https://doi.org/10.1371/journal.pone.0245066"  # PLOS ONE 16(1), e0245066
EVERY = 7  # days between resets
PLAN_CHARS = 60


def is_due(last, today=None):
    """True when there's no reset yet or the last one was a week or more ago."""
    today = today or dt.date.today()
    return last is None or (today - deadlines.parse_date(last)).days >= EVERY


def next_one(last):
    return deadlines.parse_date(last) + dt.timedelta(days=EVERY)


def review(items, *, per_day=2.0, today=None):
    """Last 7 days and the next 7, from the due dates and their steps."""
    today = today or dt.date.today()
    back, ahead = today - dt.timedelta(days=EVERY), today + dt.timedelta(days=EVERY - 1)
    past_steps = done_steps = 0
    coming = []
    for item in items:
        plan = deadlines.schedule(item, items, per_day=per_day, today=today)
        for step in plan["steps"]:
            if back <= step["date"] < today:
                past_steps += 1
                done_steps += bool(item.get("done") or step["done"])
            elif today <= step["date"] <= ahead and not item.get("done") and not step["done"]:
                coming.append({"item": item, "step": step, "plan": (item.get("plans") or {}).get(str(step["index"]), "")})
    coming.sort(key=lambda r: (r["step"]["date"], r["item"]["title"]))
    left_over = sorted((i for i in items if not i.get("done") and deadlines.parse_date(i["due"]) < today),
                       key=lambda i: i["due"])
    due_soon = sorted((i for i in items if not i.get("done") and today <= deadlines.parse_date(i["due"]) <= ahead),
                      key=lambda i: i["due"])
    per_date = collections.Counter(r["step"]["date"] for r in coming)
    busiest = max(per_date.items(), key=lambda kv: (kv[1], -kv[0].toordinal()), default=None)
    return {"past_steps": past_steps, "done_steps": done_steps, "left_over": left_over, "due_soon": due_soon,
            "coming": coming, "busiest": busiest if busiest and busiest[1] >= 2 else None,
            "planned": sum(1 for r in coming if r["plan"])}


def grades_to_enter(plan, over):
    """Quarters that are over but still have classes marked "taking now" or planned.

    `over(term)` says whether a quarter has ended. Returns [{term, taking, planned}], oldest first.
    """
    rows = {}
    for h in plan.get("history", []):
        if h.get("status") == "in_progress" and h.get("term") and over(h["term"]):
            rows.setdefault(h["term"], {"term": h["term"], "taking": [], "planned": []})["taking"].append(h["course"])
    for term, codes in plan.get("quarters", {}).items():
        if codes and over(term):
            rows.setdefault(term, {"term": term, "taking": [], "planned": []})["planned"].extend(codes)
    return sorted(rows.values(), key=lambda r: term_rank(r["term"]))
