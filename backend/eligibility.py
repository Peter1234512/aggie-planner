"""2026–27 course decisions shared by searches, edits and section checks.

Catalog version rows are ordered by their effective quarter. We only reuse a
structured expression across versions when the prerequisite is unchanged.
"""
from .degree import _check, term_rank
from . import prereqs

VERSION = "ucd-2026-27.3"
STANDING = "https://registrar.ucdavis.edu/faculty-staff/faculty/registration"
WRITING = "https://catalog.ucdavis.edu/undergraduate-education/university-degree-requirements/entry-level-writing/"
LOWER_WRITING = {"ENL 003", "UWP 001", "UWP 001Y", "UWP 001V"}
STANDING_MINIMUM = {"ECS 188": 90, "ECS 193A": 90, "EEC 196": 135, "UWP 101": 90, "UWP 102E": 90}
REPEATS = "https://registrar.ucdavis.edu/records/grades"
MAJORS = "https://cs.ucdavis.edu/majors"
RULES = {
    "MAT 021B": {"any": [{"course": "MAT " + code, "min_grade": grade}
                         for code, grade in (("021A", "C-"), ("021AH", "C-"), ("017A", "B"), ("019A", "B"))]},
    "MAT 021C": {"any": [{"course": "MAT " + code, "min_grade": grade}
                         for code, grade in (("021B", "C-"), ("021BH", "C-"), ("017C", "C-"),
                                             ("017B", "B"), ("019C", "C-"))] +
                        [{"review": "Confirm legacy MAT 016C with C- or better."}]},
    "MAT 021D": {"any": [{"course": "MAT " + code, "min_grade": grade}
                         for code, grade in (("021C", "C-"), ("021CH", "C-"), ("017C", "B"))]},
    "ECS 020": {"any": [{"course": "MAT " + code, "min_grade": "C-"} for code in ("021A", "017A", "019A")] +
                [{"review": "Confirm legacy MAT 016A with C- or better."}]},
}


def retake_allowed(grade):
    return grade in ("W", "D+", "D", "D-", "F", "NP")


def active(course, term):
    versions = course.get("versions", [])
    if not versions:
        return course
    return max((v for v in versions if term_rank(v.get("effectiveFrom")) <= term_rank(term)),
               key=lambda v: term_rank(v.get("effectiveFrom")), default=None)


def expression(code, course, term):
    rule = RULES.get(code, course.get("prereq"))
    row = active(course, term)
    if row is None or (row.get("effectiveFrom") and term_rank(row["effectiveFrom"]) > term_rank(term)):
        return {"review": f"Verify whether {code} existed and which prerequisites applied in {term}."}
    if rule and rule == prereqs.latest(code) and code not in ("ECS 036B", "ECS 036C"):  # Read from the catalog, one rule for each dated version.
        return (prereqs.at(code, term) or (rule, 0))[0]
    if row.get("prerequisiteText") != course.get("prerequisiteText"):
        if code in ("ECS 036B", "ECS 036C") and term == "Fall 2026":
            first, alternative = ("036A", "030") if code.endswith("B") else ("036B", "040")
            sequence = {"any": [{"course": "ECS " + first, "min_grade": "C-"},
                                 {"review": f"Confirm legacy ECS {alternative} with C- or better."}]}
            if code.endswith("C"):
                return {"all": [sequence, {"course": "ECS 020", "min_grade": "C-"}]}
            return sequence
        dated = prereqs.at(code, term)
        if dated:
            return dated[0]
        text = row.get("prerequisiteText")
        return {"review": f"Verify the {term} version. {text or 'Earlier text unavailable.'}"}
    return rule


def metadata(code, course, term):
    row = active(course, term) or {}
    start = row.get("effectiveFrom") or "Fall 2026"
    ends = [v["effectiveFrom"] for v in course.get("versions", []) if v.get("effectiveFrom")
            and term_rank(v["effectiveFrom"]) > term_rank(term)]
    end = "before " + min(ends, key=term_rank) if ends else "through Summer 2027"
    from .breadth import _version, designations
    revision = _version(code, term_rank(term)) or {}
    return dict(ge=designations(code, term), registrationRule=revision.get("restrictionType"), source=course.get("source", "https://catalog.ucdavis.edu/"),
                effective=f"{start} {end}", ruleVersion=VERSION,
                projected=term_rank(term) > term_rank("Summer 2027"),
                offered=isinstance(course.get("offered"), list) and term in course["offered"])


def _exam(expr, waived):
    if not expr or not waived:
        return expr
    if expr.get("course") in waived:
        return None
    for key in ("any", "all"):
        if key in expr:
            return {key: [_exam(branch, waived) for branch in expr[key]]}
    return expr


def _named(expr):
    """Every course a prerequisite expression mentions."""
    if not isinstance(expr, dict):
        return set()
    found = {expr["course"]} if "course" in expr else set()
    for key in ("any", "all"):
        for branch in expr.get(key, ()):
            found |= _named(branch)
    return found


def decision(code, course, term, plan, grades, prior, concurrent, uncertain, previous=None):
    cutoff = course.get("unavailableFrom")
    if cutoff and term_rank(term) >= term_rank(cutoff):
        return "missing", f"Discontinued as of {cutoff}. Find a replacement with an advisor."
    approvals = {a["kind"]: a["note"] for a in plan.get("approvals", [])
                 if a["course"] == code and a.get("term") in (None, "", term)}
    expr = expression(code, course, term)
    waived = plan.get("examPrereqs", {}).get(code, [])
    state, reason = _check(_exam(expr, waived), grades, prior, concurrent, uncertain)
    if waived and state == "met" and "No prerequisite" in reason:
        reason = "Posted exam meets the " + " / ".join(waived) + " branch under Math Readiness."
    expected = sorted(c for c in {h["course"] for h in plan.get("history", ()) if h.get("expected")}
                      if c in waived or c in _named(expr))
    if state == "met" and expected:
        state, reason = "conditional", ("Met by expected AP credit for " + " / ".join(expected) +
                                        ". Confirm it posts to your UC Davis record before you enroll.")
    if expr is None:
        reason = "No prerequisite listed for this catalog version."
    if code in LOWER_WRITING and state == "review":
        from . import breadth
        # Include only earlier work, except for an explicitly allowed co-enrollment.
        records = [breadth.Credit(h["course"], h.get("term") or "", h.get("units") or 0,
                                  h["status"] == "completed", h.get("grade") or "", h.get("origin", "ucd"))
                   for h in plan.get("history", []) if h["course"] in grades or h["course"] in prior]
        when, done, why = breadth._entry(plan, records)
        if when is not None and when < term_rank(term):
            state, reason = ("met" if done else "conditional"), "Entry-level writing. " + why
        elif code == "ENL 003" and "ENL 003A" in concurrent:
            state, reason = "conditional", "Requires concurrent enrollment in ENL 003A."
        elif "UWP 007" in prior:
            state, reason = _check({"course": "UWP 007", "min_grade": "C"}, grades, prior, concurrent, uncertain)
    threshold = STANDING_MINIMUM.get(code) or prereqs.standing(code, term)
    if threshold and "_earnedUnits" in plan:
        projected = plan.get("projectedCredit", {})
        earned = plan["_earnedUnits"] - sum(h.get("earnedUnits", 0) for h in plan["history"]
                   if term_rank(h.get("gradePostedTerm") or h.get("term")) >= term_rank(term))
        earlier_units = earned + sum(projected.get(c, 0) for c in prior)
        earlier_units += sum(h.get("inProgressUnits", 0) for h in plan["history"] if h["course"] in prior)
        if earlier_units < threshold:
            state, reason = "missing", f"Requires {threshold} prior units. Only {earlier_units:g} projected before {term}."
        elif code == "ECS 188":
            state = "met" if earned >= threshold else "conditional"
            reason = f"Requires upper-division standing. {earlier_units:g} units by the preceding quarter."
        else:
            reason += f" Confirm {threshold} prior units at registration."
    if "equivalency" in approvals:
        state, reason = "met", "Reported prerequisite exception for this course. " + approvals["equivalency"]
    elif "placement" in approvals and code in {
        "MAT 012", "MAT 017A", "MAT 019A", "MAT 021A", "MAT 021AH", "ECS 036A", "CHE 002A", "UWP 007"
    }:
        state, reason = "met", "Reported placement and preparation clearance. " + approvals["placement"]
    if previous:
        grade = previous.get("grade")
        if previous.get("status") != "completed" or not retake_allowed(grade):
            return "review", f"Already in your record ({grade or 'grade pending'}). Verify repeat permission."
        if term_rank(previous.get("gradePostedTerm") or previous.get("term")) >= term_rank(term):
            return "missing", "Wait for the earlier attempt and its grade to post before repeating."
        if previous.get("origin", "ucd") != "ucd":
            return "review", "Ask advising whether the non-UC attempt may be repeated at Davis."
        if previous.get("repeatApproval") and "restriction" not in approvals:
            return "review", "An additional repeat needs dean approval."
        if grade != "W" and code in ("MAT 021A", "MAT 017A", "MAT 019A", "MAT 012") and state == "review":
            state, reason = "conditional", "Reconfirm prior math placement before registering."
        reason = (f"Retake after {grade}. " + ("Use a letter grade. " if grade not in ("W", "NP") else "")
                  + "Credit counts once. " + reason)
    if code in ("ECS 036A", "ECS 036B", "ECS 036C") and plan.get("currentMajor") not in (
        "computer-science-bs", "computer-science-engineering-bs"
    ):
        if "restriction" not in approvals:
            if state != "missing":
                state = "review"
            reason += " Verify declared CS/CSE status or department permission for the restricted 36 sequence."
        else:
            reason += " Reported registration permission. " + approvals["restriction"]
    from .breadth import _version
    catalog_rule = _version(code, term_rank(term)) or {}
    restriction = catalog_rule.get("restrictionType")
    restricted_36 = code in {"ECS 036A", "ECS 036B", "ECS 036C"}
    if restriction and "restriction" in approvals:
        if not restricted_36:
            reason += " Reported enrollment clearance. " + approvals["restriction"]
    elif restricted_36:
        reason += " Check the applicable registration pass and department rules."
    elif restriction == "undergraduate":
        reason += " Open to undergraduates."
    elif restriction == "firstPass":
        reason += " Pass One is restricted. Verify major access or later registration in Schedule Builder."
    elif restriction in ("passes", "review"):
        if code in ("ECS 032B", "ECS 034") and plan.get("currentMajor") in (
            "computer-science-bs", "computer-science-engineering-bs"
        ):
            reason += " The catalog excludes declared CS/CSE majors. Obtain department clearance."
        elif code in ("ECS 032B", "ECS 034") and plan.get("currentMajor"):
            return state, reason + " The declared major is outside the CS/CSE exclusion."
        else:
            reason += (" Check both registration passes and department permission." if restriction == "passes"
                       else " Confirm the enrollment restriction in the dated catalog entry with the department.")
        if state != "missing":
            state = "review"
    if state == "missing" and code == "MAT 021B" and retake_allowed(grades.get("MAT 021A")):
        reason += " Retake MAT 021A and earn C- or better before taking MAT 021B."
    return state, reason
