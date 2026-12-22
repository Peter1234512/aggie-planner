"""'What if I switch to ___?' in plain terms, for every catalog major.

Seven majors have full petition rules in the route engine. For those, this
reuses the engine's comparison: the preparation courses, GPA minimums with
your actual GPA, when you could apply, and when you could graduate.

The other majors only have the catalog's "Preparatory Subject Matter" lists.
Those still answer the most common question ("which classes do I need before
I can switch?"), with a clear note to confirm the details with the department.
"""
from __future__ import annotations

import re

from . import routes
from .credits import POINTS
from .degree import term_rank

PASSING = 1.7  # C- is the usual floor for preparation courses.
PLAIN = {
    "Preparation GPA": "GPA in the prep classes",
    "Overall UC GPA": "Overall UC Davis GPA",
    "Recorded major GPA": "GPA in major classes",
    "Upper-division major GPA": "GPA in upper-division major classes",
    "Required sciences and math": "GPA in required math and science",
    "Other required sciences and math": "GPA in other required math and science",
    "All engineering coursework": "GPA in engineering classes",
}


def course_state(code, plan):
    """done, low, in_progress, planned or needed, with the term and grade."""
    attempts = sorted((h for h in plan.get("history", []) if h["course"] == code),
                      key=lambda h: term_rank(h.get("term")))
    if attempts:
        latest = attempts[-1]
        grade = latest.get("grade")
        if latest.get("status") == "in_progress":
            return dict(state="in_progress", term=latest.get("term"), grade=None)
        if grade == "P" or (grade in POINTS and POINTS[grade] >= PASSING):
            return dict(state="done", term=latest.get("term"), grade=grade)
        if grade in POINTS or grade == "NP":
            planned = _planned_term(code, plan)
            return dict(state="planned" if planned else "low", term=planned or latest.get("term"),
                        grade=grade, retake=bool(planned))
    planned = _planned_term(code, plan)
    if planned:
        return dict(state="planned", term=planned, grade=None)
    return dict(state="needed", term=None, grade=None)


def _planned_term(code, plan):
    return next((t for t, codes in plan.get("quarters", {}).items() if code in codes), None)


def _course(catalog, code, plan, route_terms=None):
    course = catalog["courses"].get(code, {})
    row = dict(code=code, title=course.get("title", ""), units=course.get("units", 0),
               **course_state(code, plan))
    if route_terms and row["state"] == "needed" and code in route_terms:
        row["suggested"] = route_terms[code]
    return row


def _clean(label):
    label = re.sub(r"\s*·?\s*Preparatory Subject Matter\s*·?\s*", " · ", label)
    return label.strip(" ·") or "Preparation"


def _catalog_groups(catalog, plan, major):
    """Preparatory lists from the catalog, grouped by emphasis or track."""
    groups = []
    for group in major.get("groups", []):
        if "Preparatory" not in group["label"]:
            continue
        codes = group["courses"]
        # Online (V) and other variants: show the base course when it exists.
        visible = [c for c in codes if not (c[-1] in "VY" and c[:-1] in codes)]
        parts = [p.strip() for p in group["label"].split("·")]
        emphasis = parts[0] if len(parts) > 1 and "Preparatory" not in parts[0] else ""
        topic = parts[-1] if "Preparatory" not in parts[-1] else ""
        groups.append(dict(label=topic or _clean(group["label"]), emphasis=emphasis, pick="ask",
                           courses=[_course(catalog, c, plan) for c in visible]))
    return groups


def summary(catalog, plan, current, target, settings):
    """Everything needed to decide on a switch, as plain data."""
    major = catalog["majors"].get(target)
    if not major:
        raise ValueError("Choose a catalog major.")
    out = dict(id=target, name=" ".join(filter(None, [major.get("title"), major.get("degree")])),
               college=major.get("college", ""), source=major.get("source"),
               modeled=target in routes.PROGRAMS, current=target == current,
               groups=[], gpa=[], steps=[], milestones=None, finish=None, onTime=None,
               lottery=target == routes.DS, fastest=None, speed=None)
    if not out["modeled"]:
        out["groups"] = _catalog_groups(catalog, plan, major)
        out["steps"] = [
            dict(label="Ask the department", status="review",
                 detail="This app has the catalog's prep class list for this major but not its GPA "
                        "minimums or deadlines. Ask the department's advisors before you apply."),
            dict(label="File a change-of-major petition", status="review",
                 detail="Apply in OASIS after your first quarter. Only one petition can be open at a time."),
        ]
        return out

    goals = dict(settings, current=current or target, targets=[] if target == current else [target])
    goals["tracks"] = {k: v for k, v in (settings.get("tracks") or {}).items()
                       if k in (current, target)}
    record = dict(plan, currentMajor=current or target, tracks=goals["tracks"])
    result = routes.generate(catalog, record, goals)
    comparison = next((c for c in result["comparisons"] if c["id"] == target), None)
    if comparison is None:
        return out
    # The recommended route is the fastest: apply soonest, then graduate soonest.
    route = next((r for r in result["routes"] if r["id"] == comparison.get("recommended")), None)
    out["fastest"] = comparison.get("fastest")
    out["speed"] = comparison.get("speed")
    route_terms = {c: t for t, codes in (route or {}).get("quarters", {}).items() for c in codes}

    rows = comparison["petition"]
    prep = next((r for r in rows if r["id"] == "prep"), None)
    if prep:
        codes = list(dict.fromkeys(prep["counted"] + prep["remaining"]))
        out["groups"] = [dict(label="Classes to finish before you apply", emphasis="", pick="all",
                              courses=[_course(catalog, c, plan, route_terms) for c in codes])]
    for row in rows:
        if "minimum" in row:
            value = row.get("value")
            out["gpa"].append(dict(
                label=PLAIN.get(row["label"], row["label"]), minimum=row["minimum"], value=value,
                floor=row.get("gradeFloor", False), low=row.get("low", []),
                met=None if value is None else value >= row["minimum"] - 1e-9))
        elif row["id"] not in ("prep", "stay"):
            out["steps"].append(dict(label=row["label"], detail=row["detail"], status=row["status"]))
    milestones = comparison.get("milestones") or {}
    out["milestones"] = {k: dict(term=v.get("term"), status=v.get("status"), detail=v.get("detail"))
                         for k, v in milestones.items()}
    out["finish"] = (milestones.get("degree") or {}).get("term")
    graduation = settings.get("graduation")
    if out["finish"] and graduation:
        out["onTime"] = term_rank(out["finish"]) <= term_rank(graduation)
    out["route"] = dict(id=route["id"], label=route["label"], quarters=route["quarters"]) if route else None
    return out
