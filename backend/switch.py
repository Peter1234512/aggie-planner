"""'What if I switch to ___?' in plain terms, for every catalog major.

Most majors have full degree rules in the route engine. For those, this
reuses the engine's comparison: the preparation courses, GPA minimums with
your actual GPA, when you could apply, and when you could graduate.

The other majors only have the catalog's "Preparatory Subject Matter" lists.
Those still answer the most common question ("which classes do I need before
I can switch?"), with a clear note to confirm the details with the department.
"""
from __future__ import annotations

import re

from . import prereqs, routes
from .breadth import ELWR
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
               lottery=target == routes.DS, fastest=None, speed=None, chain=[])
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
    out["chain"] = routes.held_by(catalog, route["prep"], route["quarters"]) if route else []
    graduation = settings.get("graduation")
    if out["finish"] and graduation:
        out["onTime"] = term_rank(out["finish"]) <= term_rank(graduation)
    out["route"] = dict(id=route["id"], label=route["label"], quarters=route["quarters"]) if route else None
    return out


# ---- What a switch does to the classes already planned

# Rows that ask for particular classes. The others (180 units, upper-division units,
# residence and so on) add up units, so nearly any class counts for them.
OTHER_RULES = {"writing-lower", "writing-upper", "ahi", "elwr"}


def roles(evaluation):
    """{class: {"major": [labels], "minor": [...], "other": [...]}} for rows that ask for particular classes."""
    found = {}
    for row in evaluation["requirements"]:
        if row["area"] == "major" and row["id"] != "major-units":
            kind = "major"
        elif row["area"] == "minor" and row["kind"] in ("pick", "prep"):
            kind = "minor"
        elif row["id"].startswith("ge-") or row["id"] in OTHER_RULES:
            kind = "other"
        else:
            continue
        for code in row["counted"]:
            labels = found.setdefault(code, dict(major=[], minor=[], other=[]))[kind]
            if row["label"] not in labels and row["id"] != "ge-topical":
                labels.append(row["label"])
    return found


def _planned(plan, start):
    """{class: quarter} from `start` on, soonest first."""
    return {c: t for t in sorted(plan.get("quarters", {}), key=term_rank) if term_rank(t) >= term_rank(start)
            for c in plan["quarters"][t]}


def _left(evaluation):
    """What the degree still misses, in the checklist's own words."""
    return [r["label"] for r in evaluation["requirements"] if r["status"] == "remaining"]


STATUS = ("met", "conditional", "review", "missing")


def _checks(catalog, plan, major):
    return {c["course"]: STATUS.index(c["status"]) for c in routes.evaluate_selected(catalog, plan, major)["checks"]}


def _needed_for(catalog, plan, major, code, before=None):
    """Classes whose prerequisites get worse when `code` leaves the plan."""
    less = dict(plan, quarters={t: [c for c in codes if c != code] for t, codes in plan["quarters"].items()})
    before, after = before or _checks(catalog, plan, major), _checks(catalog, less, major)
    return {c for c, level in after.items() if level >= 2 and level > before.get(c, 0)}


def _waited_on(catalog, plan, major, mine, codes):
    """{planned class: which of `codes` wait on it}. Those can't stay in the plan without it."""
    if not codes:
        return {}
    before = _checks(catalog, plan, major)
    found = {c: _needed_for(catalog, plan, major, c, before) & set(codes) for c in mine if c not in codes}
    return {c: sorted(waiting) for c, waiting in found.items() if waiting}


def needed_first(catalog, plan, major, start, codes):
    """Every planned class these ones wait on."""
    mine = _planned(plan, start)
    return set(_waited_on(catalog, plan, major, mine, set(codes) & mine.keys()))


def _candidates(catalog, plan, now, target, settings, keeps, locked=()):
    """Every plan the route engine makes for the new major.

    `now` is the major the student is in. When it isn't the new one, they're still applying: prep
    classes come first, and classes held for the new major's own students aren't planned.
    A kept class that isn't `locked` can still trade quarters to sit next to a minor's classes.
    """
    found = []
    for keep in keeps:
        goals = dict(settings, current=now, targets=[] if target == now else [target], only=[target],
                     lockedCourses=sorted(keep), movable=sorted(set(keep) - set(locked)))
        found += routes.generate(catalog, dict(plan, currentMajor=now, tracks=goals["tracks"]), goals)["routes"]
    return found


def switch_plan(catalog, plan, current, target, settings, locks=(), keep=(), prefer="switch"):
    """What happens to the planned classes in a switch, and a new plan for the target major.

    unneeded: planned classes for the current major that count for nothing in the new one,
              except as units toward 180, and that no needed class waits on.
    only_ge:  planned classes for the current major that would only count for a GE or a
              university rule. Classes for the student's minor (plan["minor"]) are in neither list.
    route:    the new plan. It keeps locked classes. It tries keeping every other class
              that still counts too, and picks the plan that is complete, lets the student apply
              first, finishes first, keeps the minor's classes and changes the fewest, in that order.
              With prefer="graduate", finishing comes before applying.
    apply:    the first quarter the student could apply with that plan.
    other:    {prefer, apply, finish} when the other way round gives different dates, else None.

    settings["current"] is the major the student is in now. It can differ from `current`, the major
    the plan is for, when they've planned a switch and haven't been approved yet.

    held:     {class: the locked or kept classes that need it first}, so it stays too.

    Each unneeded and only_ge row says whether the student can choose: `box` is True when nothing
    that stays needs the class first, and `repeats` names the required class it shares credit with.

    `keep` classes stay in the plan but can move to another quarter; `locks` don't move. Classes in
    plan["skipped"] stay out unless a rule can't be met without them.
    With target == current it fits a newly picked minor into the plan, the same way.
    """
    if target not in routes.PROGRAMS:
        return None
    start, now_in = settings["start"], settings["current"]
    record = dict(plan, currentMajor=now_in, tracks=settings["tracks"])
    mine = _planned(plan, start)
    before = roles(routes.evaluate_selected(catalog, record, current))
    if now_in not in (current, target):  # Classes left from the major they're still in.
        for code, found in roles(routes.evaluate_selected(catalog, record, now_in)).items():
            before.setdefault(code, dict(major=[], minor=[], other=[]))["major"] += found["major"]
    after = roles(routes.evaluate_selected(catalog, record, target))
    known = current in routes.PROGRAMS
    nothing = dict(major=[], minor=[], other=[])

    def was(code):
        return before.get(code, nothing)["major"]

    def useful(code):
        now = after.get(code, nothing)
        return now["major"] or now["minor"] or now["other"] and not was(code)

    stay = {c for c in mine if useful(c)}
    locked, wanted = {c for c in locks if c in mine}, {c for c in keep if c in mine}
    held = _waited_on(catalog, record, target, mine, locked)
    taken = {h["course"] for h in plan.get("history", []) if course_state(h["course"], plan)["state"]
             in ("done", "in_progress")}
    rules = routes.major_rules(catalog, record, target)
    must = taken | {c for r in rules if r["kind"] != "any" and r.get("target", len(r["courses"])) >= len(r["courses"])
                    for c in r["courses"]}
    repeats = {c: other for c in mine if (other := next((o for o in sorted(must - {c}) if _overlap(catalog, c, o)), None))}
    # The new major's own version of a class stands in for the one it repeats.
    also = {c: waiting for c, waiting in _waited_on(catalog, record, target, mine, wanted).items() if c not in repeats}
    fixed, wanted = locked | held.keys(), wanted | also.keys()
    settings = dict(settings, keepCourses=sorted(wanted))
    options = _candidates(catalog, plan, now_in, target, settings,
                                [fixed | stay | wanted, fixed | stay, fixed][not wanted:], locked)
    found = []
    for route in options:
        new = {c: t for t, codes in route["quarters"].items() for c in codes}
        trial = dict(record, quarters={t: list(route["quarters"].get(t, [])) if term_rank(t) >= term_rank(start) else codes
                                       for t, codes in plan["quarters"].items()})
        evaluation = routes.evaluate_selected(catalog, trial, target)
        missing = _left(evaluation)
        last = max(new.values(), key=term_rank, default=None)
        ready = None if now_in == target else max((new[c] for c in route["prep"] if c in new), key=term_rank, default="done")
        gone, added = [c for c in mine if c not in new], [c for c in new if c not in mine]
        moved = [c for c in new if c in mine and new[c] != mine[c]]
        found.append(dict(route=route, finish=last, missing=missing, prep_done=ready, removed=gone, added=added,
                          moved=moved, trial=trial, apply=(route["milestones"].get("apply") or {}).get("term"),
                          problems=[c for c in evaluation["checks"] if c["status"] == "missing"]))

    def rank(option, prefer):
        dates = [term_rank(option["apply"]) if option["apply"] else 10 ** 9, term_rank(option["finish"]) if option["finish"] else 0]
        dropped = sum(bool(after.get(c, nothing)["minor"]) for c in option["removed"])
        return (len(option["missing"]), *(dates if prefer == "switch" else dates[::-1]), dropped,
                len(option["removed"]) + len(option["added"]) + len(option["moved"]))

    best = min(found, key=lambda o: rank(o, prefer), default=None)
    out = dict(best or dict(route=None, apply=None), start=start, known=known, unneeded=[], only_ge=[], other=None,
               held={c: sorted({*held.get(c, ()), *also.get(c, ())}) for c in {**held, **also} if c not in locked | set(keep)})
    if best and now_in != target:
        flip = "graduate" if prefer == "switch" else "switch"
        second = min(found, key=lambda o: rank(o, flip))
        if (second["apply"], second["finish"]) != (best["apply"], best["finish"]):
            out["other"] = dict(prefer=flip, apply=second["apply"], finish=second["finish"])
    trial = out.pop("trial", None)
    pools = [(r["label"], r["courses"]) for r in rules]
    rows, placed = [], {c for q in trial["quarters"].values() for c in q} if trial else set()
    for code, term in mine.items():
        old, now = was(code), after.get(code, nothing)
        if now["major"] or now["minor"] or code in ELWR or known and not old:
            continue
        had = course_state(code, plan)
        row = dict(course=code, term=term, was=old[:1], locked=code in locked,
                   retake=had["grade"] if had.get("retake") else None,
                   repeats=repeats.get(code))
        if now["other"] and old:
            rows.append(dict(row, counts=now["other"]))
        elif not now["other"]:
            rows.append(dict(row, option=next((label for label, pool in pools if code in pool), None)))
    # A class can go when only classes that can go too wait on it. A locked class never goes.
    waiting = {r["course"]: _needed_for(catalog, trial, target, r["course"]) for r in rows if r["course"] in placed}
    free = {r["course"] for r in rows if not r["locked"]}
    while stuck := {c for c in free if waiting.get(c, set()) - free}:
        free -= stuck
    for row in rows:
        code = row["course"]
        row["box"] = bool(trial) and code in free and not row["repeats"]
        if "counts" in row:
            out["only_ge"].append(row)
        elif code in free or row["locked"]:
            out["unneeded"].append(row)
    return out


def _overlap(catalog, one, two):
    """True when UC Davis limits the credit for taking both classes."""
    return any({one, two} <= pair for pair in routes.OVERLAPS) or one in catalog["courses"].get(two, {}).get("aliases", ())


def dependents(catalog, plan, current, target, settings, codes, skip):
    """{class in `codes`: the skipped classes it needs first}. It can't stay when those go."""
    record = dict(plan, currentMajor=settings["current"], tracks=settings["tracks"])
    before, gone = _checks(catalog, record, target), set(skip)
    while True:
        less = dict(record, quarters={t: [c for c in q if c not in gone] for t, q in plan["quarters"].items()})
        after = _checks(catalog, less, target)
        new = {c for c in codes if c not in gone and after.get(c, 0) >= 2 and after[c] > before.get(c, 0)}
        if not new:
            break
        gone |= new
    expressions, found = routes.structured_prereqs(), {}
    for code in sorted(gone - set(skip)):
        refs = prereqs.refs(expressions.get(code) or catalog["courses"][code].get("prereq"))
        found[code] = [c for c in dict.fromkeys(refs) if c in gone]
    return found
