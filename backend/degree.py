"""Pure, deterministic evaluation of the v1 checklist and prerequisite language.

A course ID earns credit once within a rule. Independent groups can reuse the
same credit (e.g. a major course also contributes to total degree units).
Completed evidence always wins over a projection when selecting alternatives.
"""

from collections import Counter
from math import isfinite
import re

AREAS = ("major", "college", "university")
GRADES = "F D- D D+ C- C C+ B- B B+ A- A A+".split()
NO_CREDIT = {"F", "NP", "W", "I"}
STATES = ("met", "conditional", "review", "missing")
RULE_VERSION = 1


def credit_units(course, entered):
    """Return supported units and any discrepancy to display for review."""
    default = course.get("units", 0)
    if entered is None:
        return default, ("Variable units. Confirm actual credit." if course.get("variableUnits") else "")
    if entered == 0 and default == 0 and course.get("status") == "imported":
        return 0, ""
    if type(entered) not in (int, float) or not isfinite(entered) or entered <= 0:
        return 0, "Enter positive units. No credit counted."
    if course.get("variableUnits"):
        bounds = re.findall(r"\d+(?:\.\d+)?", course.get("unitsText", ""))
        if len(bounds) >= 2 and float(bounds[0]) <= entered <= float(bounds[1]):
            return entered, ""
    if entered != default:
        return min(default, entered), "Units differ from the catalog. Only the lower value counts pending review."
    return entered, ""


def _validate_expr(expr, courses, owner, depth=0):
    """Reject malformed alternatives, even when another branch might pass."""
    if expr is None and not depth:
        return
    if depth > 24 or not isinstance(expr, dict):
        raise ValueError("Malformed or excessively nested prerequisite.")
    if "course" in expr:
        code = expr["course"]
        if not isinstance(code, str) or code not in courses:
            raise ValueError(f"Unknown prerequisite {code}.")
        if code == owner:
            raise ValueError("A course cannot be its own prerequisite.")
        if set(expr) - {"course", "min_grade", "concurrent"}:
            raise ValueError(f"Unsupported condition on {code}.")
        if "min_grade" in expr and expr["min_grade"] not in GRADES[1:]:
            raise ValueError(f"Invalid minimum grade for {code}.")
        if not isinstance(expr.get("concurrent", False), bool):
            raise ValueError(f"Invalid concurrency flag for {code}.")
    elif set(expr) == {"review"}:
        if not isinstance(expr["review"], str) or not expr["review"].strip():
            raise ValueError("Missing prerequisite review explanation.")
    elif set(expr) in ({"all"}, {"any"}):
        children = next(iter(expr.values()))
        if not isinstance(children, list) or not children:
            raise ValueError("Empty prerequisite group.")
        for child in children:
            _validate_expr(child, courses, owner, depth + 1)
    else:
        raise ValueError("Unknown prerequisite expression.")


def _can_start(expr, earlier, current):
    """For cycle detection only, assume an unresolved exception could pass."""
    if expr is None or "review" in expr:
        return True
    if "course" in expr:
        return expr["course"] in earlier or (
            expr.get("concurrent", False) and expr["course"] in current
        )
    key, children = next(iter(expr.items()))
    combine = all if key == "all" else any
    return combine(_can_start(child, earlier, current) for child in children)


def _valid_units(data):
    units = data.get("units") if isinstance(data, dict) else None
    zero_credit = (units == 0 and data.get("status") == "imported" and data.get("maxUnits") == 0)
    return type(units) in (int, float) and isfinite(units) and (units > 0 or zero_credit)


def term_rank(term):
    """Sort season/year labels chronologically. Omitted history precedes the plan."""
    if not term:
        return -1
    season, *_, year = term.split()  # The catalog can say "Summer Session 1 2027".
    return 4 * int(year) + ("Winter", "Spring", "Summer", "Fall").index(season)


def _catalog_errors(courses):
    errors = {}
    for code, data in courses.items():
        try:
            if not _valid_units(data):
                raise ValueError("Invalid unit value.")
            offered = data.get("offered", [])
            if not isinstance(offered, list) or not all(isinstance(t, str) for t in offered):
                raise ValueError("Invalid offering terms.")
            _validate_expr(data.get("prereq"), courses, code)
        except ValueError as error:
            errors[code] = str(error)

    # Build theoretical quarters. Mutual corequisites can start together and
    # an OR branch may break a cycle that a simple graph walk would reject.
    earlier = set(errors)
    while pending := set(courses) - earlier:
        current = pending
        while True:
            allowed = {c for c in current if _can_start(courses[c].get("prereq"), earlier, current)}
            if allowed == current:
                break
            current = allowed
        if not current:
            for code in sorted(pending):
                errors[code] = "Prerequisite cycle or dependency on a cycle."
            break
        earlier.update(current)
    return errors


def _enough(grade, minimum):
    return grade not in NO_CREDIT and (not minimum or grade not in GRADES or GRADES.index(grade) >= GRADES.index(minimum))


def _check(expr, grades, prior, current, uncertain, beside=()):
    """Return a proof state and the relevant branches of its explanation.

    beside: every option of the choice this is part of, for credits.stands_in.
    """
    if expr is None:
        return "met", "No prerequisite is modeled for this course."
    if "review" in expr:
        return "review", expr["review"]
    if "course" in expr:
        code = expr["course"]
        minimum = expr.get("min_grade")
        needed = f"{code} with {minimum} or better" if minimum else code
        if code in grades:
            grade = grades[code]
            if minimum and grade not in GRADES:
                return "review", f"Confirm {needed}. The recorded grade is {grade or 'missing'}."
            if minimum and GRADES.index(grade) < GRADES.index(minimum):
                return "missing", f"Requires {needed}. Recorded {grade}."
            evidence = f" with {grade}" if grade else ""
            return "met", f"Completed {code}{evidence}."
        if code in current and not expr.get("concurrent"):
            return "missing", f"Finish {needed} before this quarter. Concurrent enrollment does not count."
        if code not in prior and code not in current:
            from .credits import stands_in
            other = stands_in(code, prior, beside) or stands_in(code, grades, beside)
            if other and (other in prior or _enough(grades[other], minimum)):
                return "review", f"{needed} is asked for, and {other} covers it. Ask the department if {other} counts here."
            when = "before or alongside this course" if expr.get("concurrent") else "in an earlier quarter"
            return "missing", f"Take {needed} {when}."
        if code in uncertain:
            return "review", f"Resolve the prerequisite issue for {code} before relying on it."
        when = "concurrently" if code in current else f"({prior[code]})"
        return "conditional", f"Depends on completing {needed} {when}."

    key, children = next(iter(expr.items()))
    results = [_check(child, grades, prior, current, uncertain, children if key == "any" else beside) for child in children]
    if key == "any":
        best = min(results, key=lambda result: STATES.index(result[0]))
        if best[0] in ("met", "conditional"):
            return best
        return best[0], "One option is needed. " + " OR ".join(msg for _, msg in results)
    state = max((status for status, _ in results), key=STATES.index)
    return state, " ".join(msg for _, msg in results if msg)


def _requirement(rule, courses, grades, projected, uncertain):
    kind = rule.get("kind")
    pool = rule.get("courses", [])
    note = rule.get("note", "")
    if kind == "units" and pool == []:
        pool = list(courses)
    result = {
        "id": rule["id"], "label": rule["label"], "area": rule["area"], "kind": kind,
        "status": "review", "completed": 0, "planned": 0, "target": 0,
        "counted": [], "remaining": [], "detail": note or "Confirm with an advisor.",
    }

    def invalid(reason):
        return {**result, "detail": f"Check this rule. {reason}"}

    if kind == "review" or rule.get("status", "verified") != "verified":
        return result
    if kind not in ("required", "any", "pick", "units"):
        return invalid("Unsupported rule type.")
    if not isinstance(pool, list) or not pool or not all(isinstance(c, str) for c in pool):
        return invalid("Expected a nonempty course list.")
    if len(set(pool)) != len(pool) or not set(pool) <= courses.keys():
        return invalid("Duplicate or unknown course IDs.")
    target = {"any": 1, "required": len(pool)}.get(kind, rule.get("target"))
    if type(target) is not int or target < 1 or (kind != "units" and target > len(pool)):
        return invalid("Invalid target.")
    if "target" in rule and (type(rule["target"]) is not int or rule["target"] != target):
        return invalid("Target conflicts with this rule type.")

    # Credit earned first, followed by projections that have no known blocker.
    completed = [c for c in pool if c in grades]
    planned = sorted((c for c in pool if c in projected and c not in completed), key=uncertain.__contains__)
    if kind != "units":
        completed = completed[:target]
        planned = planned[:target - len(completed)]

    def count(ids):
        return sum(courses[c]["units"] for c in ids) if kind == "units" else len(ids)

    earned, future = count(completed), count(planned)
    trusted = count([c for c in planned if c not in uncertain])
    if earned >= target:
        status = "completed"
    elif earned + trusted >= target:
        status = "planned"
    elif earned + future >= target:
        status = "review"
    else:
        status = "remaining"
    counted = completed + planned
    remaining = [c for c in pool if c not in counted] if status == "remaining" and kind != "units" else []
    noun = "unit" if kind == "units" else "course"
    if target != 1:
        noun += "s"
    detail = f"{earned} completed + {future} projected toward {target} {noun}."
    if status == "review":
        detail += " Resolve prerequisite issues before counting this projection."
    return {
        **result, "status": status, "completed": earned, "planned": future, "target": target,
        "counted": counted, "remaining": remaining, "detail": f"{detail} {note}".strip(),
    }


def evaluate(catalog: dict, plan: dict) -> dict:
    """Evaluate the supplied snapshot. No database reads or draft mutations.

    In-progress entries precede the first future term, with conditional credit.
    A declared completion is credit evidence, but cannot prove a missing grade.
    Unverified offerings are advisory and never assert a class is unavailable.
    """
    from . import eligibility
    courses, terms = catalog["courses"].copy(), catalog["terms"]
    adjustments = {}
    for record in plan.get("history", []):
        code = record["course"]
        if isinstance(courses.get(code), dict):
            amount, warning = credit_units(courses[code], record.get("units"))
            courses[code] = {**courses[code], "units": amount}
            if warning:
                adjustments[code] = warning
            if amount == 0:
                adjustments[code] = "No degree units counted. Review zero-credit work with advising."
    errors = _catalog_errors(courses)
    issues, evidence = [], []
    version = catalog.get("rule_version", RULE_VERSION)
    supported = type(version) is int and version == RULE_VERSION

    def report(term, course, status, message):
        issues.append({"term": term, "course": course, "status": status, "message": message})

    if not supported:
        report("Catalog", "", "review", "Unsupported rule version. Confirm the checklist and prerequisites.")
    for code, message in errors.items():
        report("Catalog", code, "review", message)
    for code, message in adjustments.items():
        report("History", code, "review", message)
    for message in plan.get("exceptions", []):
        report("History", "", "review", f"Confirm this exception with an advisor. {message}")

    grades, projected, uncertain = {}, {}, set()
    units = {"completed": 0, "in_progress": 0, "planned": 0, "by_term": {}}

    history = {r["course"]: r for r in plan.get("history", [])}

    def available(code, term):
        if code not in courses:
            report(term, code, "review", "Unknown course. Confirm equivalency before counting credit.")
        elif code in projected or (code in grades and (term == "History" or
                not eligibility.retake_allowed(grades[code]))):
            report(term, code, "review", "Repeated course. Credit counted only once.")
        elif not _valid_units(courses[code]):
            report(term, code, "review", "Course excluded until its units can be verified.")
        else:
            return True
        return False

    for record in plan.get("history", []):
        code, status, grade = record["course"], record["status"], record.get("grade")
        if not available(code, "History"):
            continue
        if status == "completed":
            if grade in NO_CREDIT:
                report("History", code, "review", f"No credit counted for grade {grade}.")
                continue
            if grade and grade not in GRADES and grade != "P":
                report("History", code, "review", "Unrecognized grade. Confirm credit.")
                continue
            grades[code] = grade
        elif status == "in_progress":
            projected[code] = "in progress"
        else:
            report("History", code, "review", "Unknown coursework status.")
            continue
        units[status] += courses[code]["units"]

    quarters = plan.get("quarters", {})
    recorded = {c: term_rank(h.get("gradePostedTerm") or h.get("term")) for c, h in history.items()
                if h.get("gradePostedTerm") or h.get("term")}
    for term in quarters:
        if term not in terms:
            report(term, "", "review", "Unknown term. Move these courses into a modeled quarter.")
    for term in terms:
        current = []
        for code in quarters.get(term, []):
            if code in current:
                report(term, code, "review", "Repeated course. Credit counted only once.")
            elif available(code, term):
                current.append(code)
        units["by_term"][term] = sum(courses[code]["units"] for code in current)
        units["planned"] += sum(courses[c]["units"] for c in current if c not in grades)

        now = term_rank(term) if recorded or plan.get("prerequisiteOnly") else 0
        earlier_grades = {c: g for c, g in grades.items() if recorded.get(c, -1) < now}
        for c, proof in plan.get("prerequisiteOnly", {}).items():
            if term_rank(proof.get("gradePostedTerm") or proof.get("term")) < now:
                earlier_grades.setdefault(c, proof["grade"])
        earlier_work = {c: t for c, t in projected.items() if recorded.get(c, -1) < now}
        # A future successful repeat can replace weak prerequisite evidence,
        # but its units are already in the earned ledger.
        for repeated in earlier_work:
            if eligibility.retake_allowed(earlier_grades.get(repeated)):
                earlier_grades.pop(repeated)
        concurrent = set(current) | {c for c in grades.keys() | projected.keys() if recorded.get(c) == now}

        def check(code):
            if not supported:
                return "review", "Unsupported prerequisite version."
            if code in errors:
                return "review", errors[code]
            return eligibility.decision(code, courses[code], term, plan, earlier_grades,
                                        earlier_work, concurrent, uncertain, history.get(code))

        # Resolve concurrent dependency warnings independently of display order.
        while True:
            checks = {code: check(code) for code in current}
            blocked = {code for code, (state, _) in checks.items() if state in ("missing", "review")}
            if blocked <= uncertain:
                break
            uncertain.update(blocked)
        for code, (state, message) in checks.items():
            meta = eligibility.metadata(code, courses[code], term)
            sources = []
            if code in eligibility.LOWER_WRITING:
                sources.append(eligibility.WRITING)
            if code in eligibility.STANDING_MINIMUM:
                sources.append(eligibility.STANDING)
            if code in history:
                sources.append(eligibility.REPEATS)
            if code.startswith("ECS 036"):
                sources.append(eligibility.MAJORS)
            if code in plan.get("examPrereqs", {}):
                sources.append("https://www.math.ucdavis.edu/undergrad/math_readiness")
            evidence.append({"term": term, "course": code, "status": state, "message": message,
                             "sources": sources, **meta})
            if state != "met":
                report(term, code, state, message)
            offered = courses[code].get("offered", [])
            if not isinstance(offered, list) or term not in offered:
                report(term, code, "review", f"Offering unverified for {term}. Check Schedule Builder.")
            projected[code] = term

    requirements = []
    rules = catalog.get("rules")
    if not isinstance(rules, list) or not rules:
        rules = [None]
    ids = Counter(rule.get("id") for rule in rules if isinstance(rule, dict) and isinstance(rule.get("id"), str))
    for index, rule in enumerate(rules):
        if (not isinstance(rule, dict) or not isinstance(rule.get("id"), str)
                or not rule["id"] or ids[rule["id"]] != 1 or not rule.get("label")
                or rule.get("area") not in AREAS):
            rule = {"id": f"invalid-{index}", "label": "Invalid checklist entry",
                    "kind": "review", "area": "major", "note": "Check rule ID, label and area."}
        if not supported:
            rule = {**rule, "kind": "review", "note": "Unsupported rule version."}
        requirements.append(_requirement(rule, courses, grades, projected, uncertain))

    coverage = {}
    for area in AREAS:
        states = Counter(r["status"] for r in requirements if r["area"] == area)
        coverage[area] = {s: states[s] for s in ("completed", "planned", "remaining", "review")}
    return {"requirements": requirements, "issues": issues, "checks": evidence,
            "units": units, "coverage": coverage}
