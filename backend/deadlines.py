"""Due dates, with a start date and steps worked out backward from each one.

People guess too low on how long their work will take (the planning fallacy: in one
study only about 30% of students finished their thesis by the date they predicted).
What helped in those studies was basing the guess on how long similar work took before
(Buehler, Griffin & Ross, 1994). So once a student finishes two pieces of the same kind
and says how long they really took, new guesses of that kind are multiplied by the
middle (median) of their own took-to-guessed ratios. With no history, the guess is used
as it is: the app never invents a padding factor.

Exams get steps built on practice tests spread over several days, the two study methods
rated most useful in a review of ten (Dunlosky et al., 2013).
"""
from __future__ import annotations

import datetime as dt
import math
import re
import statistics

BUEHLER = "https://doi.org/10.1037/0022-3514.67.3.366"  # J. Pers. Soc. Psychol. 67(3), 366-381
DUNLOSKY = "https://doi.org/10.1177/1529100612453266"  # Psychol. Sci. Public Interest 14(1), 4-58

# Each step: what to do, and how far through the working days it should be done (0 = start day,
# 1 = the last working day). Projects and homework finish the day before they're due.
KINDS = {
    "exam": {"label": "Exam", "plural": "exams", "guess": 6.0, "min_days": 4, "steps": [
        ("List the topics and gather practice problems", 0.0),
        ("Practice test 1, closed notes", 0.34),
        ("Redo what you got wrong", 0.67),
        ("Practice test 2, then a light review", 1.0)]},
    "project": {"label": "Paper or project", "plural": "papers and projects", "guess": 8.0, "min_days": 3, "steps": [
        ("Read the prompt and pick a topic", 0.0),
        ("Outline or plan", 0.3),
        ("First draft or first working version", 0.7),
        ("Revise, check the rubric, turn it in early", 1.0)]},
    "homework": {"label": "Problem set", "plural": "problem sets", "guess": 3.0, "min_days": 2, "steps": [
        ("Try every problem", 0.0),
        ("Get help on the stuck ones (office hours)", 0.5),
        ("Write it up and turn it in", 1.0)]},
    "other": {"label": "Other", "plural": "other pieces of work", "guess": 2.0, "min_days": 1, "steps": [
        ("Start", 0.0),
        ("Finish", 1.0)]},
}
YEARS = range(2000, 2100)  # Counting back from year 1 for a start date isn't possible.
LIMITS = {"title": 80, "course": 16, "hours": 200.0, "items": 200}
RATIO_RANGE = (0.5, 3.0)


def parse_date(value):
    return value if isinstance(value, dt.date) else dt.date.fromisoformat(str(value))


def correction(kind, items):
    """(ratio, how many finished pieces it's based on, "kind" | "all" | None).

    Two finished pieces of the same kind are enough; otherwise three of any kind.
    """
    finished = [i for i in items if i.get("done") and (i.get("hours") or 0) > 0 and (i.get("actual") or 0) > 0]
    same = [i for i in finished if i.get("kind") == kind]
    for group, scope in ((same, "kind"), (finished, "all")):
        if len(group) >= (2 if scope == "kind" else 3):
            ratio = statistics.median(i["actual"] / i["hours"] for i in group)
            return min(max(ratio, RATIO_RANGE[0]), RATIO_RANGE[1]), len(group), scope
    return 1.0, 0, None


def schedule(item, items, *, per_day=2.0, today=None):
    """When to start, the steps with dates, and whether the student is behind."""
    today = today or dt.date.today()
    kind = KINDS.get(item.get("kind"), KINDS["other"])
    due = parse_date(item["due"])
    ratio, based_on, scope = correction(item.get("kind"), [i for i in items if i is not item])
    hours = round(float(item.get("hours") or kind["guess"]) * ratio * 2) / 2
    finish = due - dt.timedelta(days=1)  # Exams: the last review is the day before. Work: done a day early.
    days = max(math.ceil(hours / per_day), kind["min_days"])
    start = finish - dt.timedelta(days=days - 1)
    span = (finish - start).days
    done = set(item.get("steps_done") or [])
    steps = [{"index": n, "what": what, "date": start + dt.timedelta(days=round(share * span)),
              "done": n in done} for n, (what, share) in enumerate(kind["steps"])]
    left_days = (finish - today).days + 1
    behind = not item.get("done") and today > start and due >= today
    return {"due": due, "start": start, "finish": finish, "hours": hours, "guess": float(item.get("hours") or 0),
            "ratio": ratio, "based_on": based_on, "scope": scope, "steps": steps, "behind": behind,
            "per_day_now": round(hours / left_days, 1) if behind and left_days > 0 else None,
            "days_left": (due - today).days}


def upcoming(items, *, per_day=2.0, today=None, within=7):
    """Steps and due dates in the next `within` days, plus earlier steps not checked off."""
    today = today or dt.date.today()
    rows = []
    for item in items:
        if item.get("done"):
            continue
        plan = schedule(item, items, per_day=per_day, today=today)
        if plan["due"] < today:
            continue
        for step in plan["steps"]:
            if not step["done"] and step["date"] <= today + dt.timedelta(days=within):
                rows.append({"item": item, "date": step["date"], "what": step["what"], "step": step["index"],
                             "late": step["date"] < today})
        if plan["due"] <= today + dt.timedelta(days=within):
            rows.append({"item": item, "date": plan["due"], "what": "Due", "step": None, "late": False})
    return sorted(rows, key=lambda r: (r["date"], r["step"] is None, r["item"].get("title", "")))


def check(items):
    """None when saved due dates are usable, else a sentence."""
    if not isinstance(items, list) or len(items) > LIMITS["items"]:
        return "Those due dates are damaged."
    ids = set()
    for i in items:
        if not isinstance(i, dict) or not isinstance(i.get("id"), str) or not re.fullmatch(r"[a-z0-9]{6,16}", i["id"]):
            return "Those due dates are damaged."
        if i["id"] in ids or i.get("kind") not in KINDS:
            return "Those due dates are damaged."
        ids.add(i["id"])
        if not isinstance(i.get("title"), str) or not 1 <= len(i["title"]) <= LIMITS["title"]:
            return "Each due date needs a name of 1–80 characters."
        if not isinstance(i.get("course", ""), str) or len(i.get("course", "")) > LIMITS["course"]:
            return "Those due dates are damaged."
        try:
            real = parse_date(i.get("due")).year in YEARS
        except (TypeError, ValueError):
            real = False
        if not real:
            return "A due date isn't a real date."
        for field in ("hours", "actual"):
            value = i.get(field)
            if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool)
                                      or not 0 <= value <= LIMITS["hours"]):
                return "Hours must be between 0 and 200."
        steps = i.get("steps_done", [])
        if not isinstance(steps, list) or any(not isinstance(s, int) or isinstance(s, bool)
                                              or not 0 <= s < len(KINDS[i["kind"]]["steps"]) for s in steps):
            return "Those due dates are damaged."
        if not isinstance(i.get("done", False), bool):
            return "Those due dates are damaged."
        plans = i.get("plans", {})  # When and where for each step, from the weekly reset.
        if not isinstance(plans, dict) or any(
                not isinstance(k, str) or not k.isdigit() or int(k) >= len(KINDS[i["kind"]]["steps"])
                or not isinstance(v, str) or len(v) > 60 for k, v in plans.items()):
            return "Those due dates are damaged."
    return None


def calendar_entries(items, *, per_day=2.0, today=None):
    """All-day calendar entries for the steps and due dates still ahead."""
    today = today or dt.date.today()
    entries = []
    for item in items:
        if item.get("done"):
            continue
        plan = schedule(item, items, per_day=per_day, today=today)
        name = " ".join(x for x in [item.get("course", ""), item["title"]] if x)
        for step in plan["steps"]:
            if not step["done"] and step["date"] >= today:
                where = (item.get("plans") or {}).get(str(step["index"]))
                entries.append({"date": step["date"], "summary": f"{step['what']}: {name}",
                                "key": f"{item['id']}-{step['index']}",
                                "description": (f"When and where: {where}. " if where else "")
                                + f"Step {step['index'] + 1} of {len(plan['steps'])}. "
                                f"Due {plan['due']:%a %b} {plan['due'].day}. Plan for {plan['hours']:g} hours in all."})
        if plan["due"] >= today:
            entries.append({"date": plan["due"], "summary": f"Due: {name}", "key": f"{item['id']}-due",
                            "description": f"Start by {plan['start']:%a %b} {plan['start'].day}."})
    return sorted(entries, key=lambda e: e["date"])
