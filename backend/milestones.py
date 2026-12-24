"""Quarter estimates kept separate from permission to file or approval."""
from math import ceil
from pathlib import Path
import json

from .degree import GRADES, term_rank

DS = "data-science-bs"
CS = {"computer-science-bs", "computer-science-engineering-bs"}
STATS = {"statistics-bs", "statistics-ab"}
_PROGRAMS = json.loads((Path(__file__).resolve().parents[1] / "data/rules.v2.json").read_text())["programs"]
CHANGE = {major: p["change"] for major, p in _PROGRAMS.items() if "change" in p}  # Petition rules kept as data.
POINTS = dict(zip(GRADES, [0, .7, 1, 1.3, 1.7, 2, 2.3, 2.7, 3, 3.3, 3.7, 4, 4]))


def row(term, status, detail, source):
    return dict(term=term, status=status, detail=detail, source=source, effective="2026–27")


def unknown(source, reason, current=False):
    result = {k: row(None, "review", reason, source) for k in ("prep", "apply", "decision", "degree")}
    if current:
        for k in ("prep", "apply", "decision"):
            result[k] = row(None, "completed", "Already in this major. No petition is required.", source)
    return result


def estimate(catalog, plan, settings, major, prep, quarters, tally, sources, degree_ready, limited=False):
    """A grade posting *in* a quarter cannot establish eligibility at its start."""
    current = settings["current"] == major
    change = CHANGE.get(major)
    letters = major in STATS | {DS} or bool(change)
    policy = ("lottery" if major == DS else "statistics" if major in STATS else
              "department" if major in CS else "engineering")
    source = change.get("ask", change["source"]) if change else sources[policy]
    result = unknown(sources["registrar"], "Consult advising for a dated petition window.", current)
    terms = catalog["terms"]
    when = {c: t for t, q in quarters.items() for c in q}
    finish = max(when.values(), key=term_rank, default=None)
    goal = settings["graduation"]
    late = finish and term_rank(finish) > term_rank(goal)
    if not degree_ready or tally["remaining"]:
        reason = (f'{tally["remaining"]:g} units remain toward 180. ' if tally["remaining"] else "")
        reason += "Open coursework could change the completion quarter. Verify the remaining requirements."
        result["degree"] = row(None, "review", reason, sources["university"])
    else:
        last = ", ".join(quarters[finish]) if finish else "remaining approval checks"
        detail = ("Best route found. " if limited else "") + f"Last planned work: {last}. "
        if late:
            detail += f"After {goal}. Check summer availability, adjust your load or release a lock. "
        elif finish:
            detail += f"Within your {goal} target. "
        detail += "Assumes passing grades, projected offerings and clearance of remaining advisor checks."
        result["degree"] = row(finish, "conditional", detail, sources["university"])
    if current:
        return result
    records = {h["course"]: h for h in plan["history"]}
    latest = {}
    unknown_grades, lower = [], []
    numerator = completed = pending = 0
    threshold = change["gpa"] or 0 if change else 3.2 if major == DS else 3 if major in CS | STATS else 2
    for c in sorted(prep):
        h = records.get(c, {})
        grade = h.get("grade")
        amount = h.get("units") or catalog["courses"][c]["units"]
        if c in when:
            latest[c] = when[c]
            pending += amount
        elif h.get("status") == "in_progress":
            latest[c] = h.get("gradePostedTerm") or h.get("term")
            pending += amount
        elif not h or grade not in POINTS:
            unknown_grades.append(c)
        else:
            latest[c] = h.get("gradePostedTerm") or h.get("term")
            completed += amount
            numerator += amount * POINTS[grade]
            if POINTS[grade] < 1.7 and not change:
                lower.append(c)
    last = max((t for t in latest.values() if t), key=term_rank, default=None)
    constraints = []
    if unknown_grades:
        constraints.append("Obtain qualifying grades or approved credit for " + ", ".join(unknown_grades) + ".")
    if lower:
        constraints.append("Below C- in " + ", ".join(lower) + ". Confirm repeat eligibility.")
    if pending * 4 + numerator + 1e-8 < threshold * (completed + pending):
        constraints.append(f"The current preparation grades cannot reach {threshold:g} without a grade change or approved repeat.")
    if constraints:
        result["prep"] = row(None, "review", " ".join(constraints), source)
        result["apply"] = row(None, "review", "Resolve preparation evidence before relying on a petition date.", source)
        return result
    latest_codes = [c for c in sorted(latest) if latest[c] == last]
    evidence = "Grade timing depends on " + ", ".join(latest_codes) + "." if last else "Preparation is recorded."
    if not last and pending:
        evidence = "Confirm when in-progress grades will post before applying."
    if pending and threshold:
        need = max(0, (threshold * (completed + pending) - numerator) / pending)
        evidence += f" Need at least {ceil(need * 100 - 1e-8)/100:.2f} on remaining preparation" + ("." if change else ", with C- or higher per course.")
    delayed = [c for c in latest if records.get(c, {}).get("gradePostedTerm") and c not in when and
               term_rank(records[c]["gradePostedTerm"]) > term_rank(records[c].get("term"))]
    if delayed:
        evidence += " Later grade posting delays eligibility for " + ", ".join(sorted(delayed)) + "."
    result["prep"] = row(last, "conditional" if pending or delayed else "completed", evidence, source)
    earliest = max(term_rank(last), term_rank(plan.get("admissionTerm")))
    start = term_rank(settings["start"])
    window = next((t for t in terms if term_rank(t) >= start and term_rank(t) > earliest
                   and not t.startswith("Summer") and t not in settings.get("breaks", ())), None)
    projected_units = tally["earned"] - tally["exam"] + tally["inProgress"]
    if window:
        projected_units += sum(amount for term, amount in plan["_plannedByTerm"].items()
                               if term_rank(term) < term_rank(window))
    approval = []
    if plan.get("pathway") == "transfer" and not letters:
        approval.append("Verify admission-year transfer prerequisites and GPA with Engineering.")
    if plan.get("standing") == "notice":
        approval.append("Confirm return to good standing before filing.")
    if major == DS and projected_units >= 135:
        approval.append("Projected non-exam units reach 135. Check exclusions before lottery entry.")
    if not letters and projected_units > 135:
        approval.append("Above 135 estimated non-exam units. Confirm exclusions and an Engineering appeal.")
    if not window:
        approval.append("No later regular petition quarter is inside the planning horizon.")
    if major == DS and "STA 035A" not in prep and term_rank(window) >= term_rank("Fall 2027"):
        approval.append("The 2026–27 statistics substitution cannot establish eligibility for this lottery.")
    if not letters and not any(h.get("origin", "ucd") == "ucd" and h.get("status") == "completed"
                               for h in plan["history"]) and window:
        loads = [sum(catalog["courses"][c]["units"] for c in q) for t, q in quarters.items()
                 if term_rank(t) < term_rank(window)]
        if not loads or max(loads) < 12:
            approval.append("Document a completed UC Davis quarter of at least 12 units.")
    grade_notes = []
    attempts = plan.get("_gpaAttempts", [])
    major_codes = plan.get("_majorCodes", set())
    groups = []
    if major in STATS | CS:
        groups.append(("overall UC", 3 if major in CS else 2, lambda c: True))
    if major in STATS:
        groups.extend([("major", 2, lambda c: c in major_codes),
                       ("upper-division major", 2, lambda c: c in major_codes and c.split()[-1].startswith("1"))])
    if not letters:
        groups.append(("engineering", 2, lambda c: c.split()[0] in {"BIM", "BPT", "EAE", "EAD", "EBS", "ECH", "ECI", "ECS", "EEC", "EME", "EMS", "ENG", "MAE", "MDD", "STE", "WRE"}))
    for name, floor, include in groups:
        evidence = [a for a in attempts if include(a["course"])]
        graded = sum(a["units"] for a in evidence)
        pts = sum(POINTS[a["grade"]] * a["units"] for a in evidence)
        if not graded or pts + 1e-8 >= floor * graded:
            continue
        future = sum(catalog["courses"][c]["units"] for c, t in when.items()
                     if include(c) and window and term_rank(t) < term_rank(window))
        if future and pts + 4 * future >= floor * (graded + future):
            need = (floor * (graded + future) - pts) / future
            grade_notes.append(f"The recorded {name} GPA is below {floor:.1f}. Aim for {ceil(need * 100 - 1e-8)/100:.2f} or better "
                               "in the projected graded work and recheck posted GPA before filing.")
        else:
            approval.append(f"The recorded {name} GPA is below {floor:.1f}. Confirm repeats and recheck after grades post.")
    entry = ("Lottery on instructional days 10–20. All preparation must be graded before entry. " if major == DS else
             "First modeled regular quarter after grade posting. Verify the OASIS filing window. ")
    entry += (f"Requires qualifying grades, {threshold:g} GPA for the modeled group and good standing. " if threshold else
              "The department's own classes and minimum GPA need review. ")
    if major in CS:
        entry += "Also requires a 3.0 overall UC GPA. "
    if major in STATS:
        entry += "Verify 2.0 overall UC, major and upper-division major GPAs. Save the track and eligibility worksheets and submit a plan in OASIS. "
    if not plan.get("advising") and major != DS:
        entry += "Meet a Statistics peer advisor first. " if major in STATS else "Complete department advising first. "
    if grade_notes:
        entry += " ".join(grade_notes) + " "
    if plan.get("standing", "unknown") == "unknown" or not plan.get("admissionTerm"):
        entry += "Confirm standing and the first completed Davis quarter. "
    if not letters:
        entry += "Verify a 12-unit Davis quarter and Engineering limits. "
    if approval:
        entry += " ".join(approval)
        window = None
    result["apply"] = row(window, "conditional" if window else "review", entry.strip(), source)
    if major == DS:
        decision = ("Lottery results by email within 10 business days of close. Selection is random. "
                    "If selected, meet the staff advisor by the stated deadline to submit the petition.")
        result["decision"] = row(window, "conditional" if window else "review", decision, source)
    else:
        result["decision"] = row(None, "review", "Department and college approvals follow filing. "
                                 "No confirmed processing time or decision date.", sources["registrar"])
    return result
