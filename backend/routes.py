"""Deterministic, bounded route suggestions over reviewed course groups.

Only the selected major's compact graph participates in grading and planning.
Catalog heading matches are evidence for review, never executable degree rules.
"""

from collections import Counter
from pathlib import Path
import json
from math import ceil

from .degree import GRADES, NO_CREDIT, _check, credit_units, evaluate, term_rank

RULES = json.loads((Path(__file__).resolve().parents[1] / "data/rules.v2.json").read_text())
PROGRAMS, SOURCES = RULES["programs"], RULES["sources"]
CS, CSE = "computer-science-bs", "computer-science-engineering-bs"
CE, EE = "computer-engineering-bs", "electrical-engineering-bs"
DS, STA_AB, STA_BS = "data-science-bs", "statistics-ab", "statistics-bs"
STATS = {STA_AB, STA_BS}
LETTERS = STATS | {DS}
CS_MAJORS = {CS, CSE}
SERIES_36 = ["ECS 036A", "ECS 036B", "ECS 036C"]
SERIES_32 = ["ECS 032A", "ECS 032B", "ECS 032C", "ECS 034"]
ENGINEERING = set("ENG ECS MAE EEC EAE EBS BIM ECH ECM ECI EMS EME".split())
POINTS = dict(zip(GRADES, [0, .7, 1, 1.3, 1.7, 2, 2.3, 2.7, 3, 3.3, 3.7, 4, 4]))
OVERLAPS = [
    {"EEC 173A", "ECS 152A"}, {"BIS 027A", "MAT 027A"}, {"BIS 027B", "MAT 027B"},
    {"ENG 017", "ENG 017V"}, {"ECS 032A", "ECS 032AV"}, {"MAT 022A", "MAT 067"},
    {"ECS 032B", "ECS 036B"}, {"ECS 032C", "ECS 036C"},
    {"STA 035A", "STA 032"}, {"STA 035A", "STA 100"},
    {"ECS 117", "ECS 122A"}, {"ECS 116", "ECS 165A"}, {"ECS 116", "ECS 165B"},
]
STRATEGIES = {
    "early": ("Earliest path", "Prioritize petition courses and long prerequisite chains within your load."),
    "balanced": ("Balanced path", "Spread the modeled coursework across your remaining quarters."),
    "shared": ("Keep options open", "Prioritize courses shared by your selected majors."),
}


def covered():
    return list(PROGRAMS)


def structured_prereqs():
    expr = dict(RULES["prerequisites"])
    expr["EEC 173A"] = expr["ECS 152A"]
    expr["EEC 140AV"] = expr["EEC 140A"]
    return expr


def _refs(expr):
    if isinstance(expr, dict):
        if "course" in expr:
            yield expr["course"]
        for child in expr.get("any", expr.get("all", [])):
            yield from _refs(child)


def _series(plan, current):
    recorded = {h["course"] for h in plan["history"]}
    recorded.update(c for q in plan.get("quarters", {}).values() for c in q)
    if recorded.intersection(SERIES_36[1:]):
        return SERIES_36
    if recorded.intersection(SERIES_32[1:]) or current not in CS_MAJORS | {CE}:
        intro = next((c for c in ("ECS 032A", "ECS 032AV", "ECS 036A") if c in recorded), "ECS 032A")
        return [intro, *SERIES_32[1:]]
    return SERIES_36


def _rule(key, label, source, kind="review", codes=(), area="major", note="", target=None):
    row = dict(id=key, label=label, source=source, kind=kind, area=area, courses=list(codes), note=note)
    if target is not None:
        row["target"] = target
    return row


def _rules(catalog, major, series, known=()):
    p = PROGRAMS.get(major)
    raw = catalog.get("majors", {}).get(major, {})
    source = p["source"] if p else raw.get("source", SOURCES["catalog"])
    rows = []
    if p:
        groups = p["groups"] + ([["Programming sequence", *series]] if p.get("series") else [])
        for i, (label, *ids) in enumerate(groups):
            rows.append(_rule(f"required-{i}", label, source, "required", ids))
        for i, (label, target, *ids) in enumerate(p["choices"]):
            rows.append(_rule(f"choice-{i}", label, source, "any" if target == 1 else "pick",
                              ids, target=target, note="Choose " + str(target) + " from " + ", ".join(ids) + "."))
        if major in STATS:
            intro = ["STA 032", "STA 100", "STA 013", "STA 013V", "STA 013Y"]
            pair = ["STA 035A", "STA 035B"]
            choose_pair = set(known).intersection(pair) and not set(known).intersection(intro)
            rows.append(_rule("intro", "Introductory statistics", source,
                              "required" if choose_pair else "any", pair if choose_pair else intro,
                              note="Use STA 032, 100, 013 or both 035A and 035B. Check online variants with advising."))
        rows.append(_rule("other", "Other major requirements", source, note=p["review"]))
        if major in LETTERS:
            language = " Verify three quarters of a foreign language or equivalent." if major == STA_AB else ""
            rows.append(_rule("college", "Letters & Science requirements", SOURCES["letters"], area="college",
                              note="Confirm 64 upper-division units, composition, area requirements, residence and the 225-unit limit." + language))
        else:
            rows.append(_rule("college", "Engineering requirements", SOURCES["college"], area="college",
                              note="Check composition, minimum grades, 2.0 Engineering GPA, letter grading and catalog rights. Use the graduation year or the preceding year for major requirements."))
    else:
        groups = raw.get("groups", [])
        for i, group in enumerate(groups):
            ids = group.get("courses", [])
            rows.append(_rule(f"import-{i}", group["label"], source, codes=ids,
                              note="Catalog references only. Confirm combinations, options and exclusions. " + ", ".join(ids)))
        if not rows:
            rows.append(_rule("major", "Major requirements", source, note="Confirm the curriculum and track with advising."))
        rows.append(_rule("college", raw.get("college") or "College requirements", source, area="college",
                          note="Confirm college composition, GPA, residence and transfer credit requirements."))
    rows.append(_rule("units", "Degree units", SOURCES["university"], "units", area="university", target=180,
                      note="Raw credit estimate. Review overlaps, repeated work and transfer limits."))
    rows.append(_rule("university", "University requirements", SOURCES["university"], area="university",
                      note="Check general education, writing, history and institutions, scholarship, residence and degree credit."))
    return rows


def _scope(catalog, plan, rules):
    """Copy only relevant records and the transitive leaves of their expressions."""
    stack = [c for r in rules if r["kind"] != "review" for c in r["courses"]]
    stack += [h["course"] for h in plan["history"]]
    stack += [c for q in plan.get("quarters", {}).values() for c in q]
    extra = structured_prereqs()
    courses = {}
    while stack:
        c = stack.pop()
        if c in courses or c not in catalog["courses"]:
            continue
        row = dict(catalog["courses"][c])
        if c in extra:
            row["prereq"] = extra[c]
        elif "prereq" not in row and row.get("prerequisiteText"):
            row["prereq"] = {"review": "Check the catalog prerequisite. " + row["prerequisiteText"]}
        row["offered"] = [t for t in catalog["terms"] if c in catalog.get("available", {}).get(t, ())]
        courses[c] = row
        stack.extend(_refs(row.get("prereq")))
    # A completed STA 013 limits subsequent STA 035A and 032 to two units.
    # Keep the full registration load separate from projected degree credit.
    prior = {h["course"] for h in plan["history"]
             if h["status"] == "completed" and h.get("grade") not in NO_CREDIT}
    if "STA 013" in prior:
        for c in ("STA 035A", "STA 032"):
            if c in courses and c not in prior:
                courses[c]["units"] = min(courses[c]["units"], 2)
    return {"terms": catalog["terms"], "courses": courses, "rules": rules}


def _distinct(plan, terms, courses):
    """Prefer earned evidence over projected duplicate or cross-listed credit."""
    seen = set()
    conflicts = []

    def keep(c):
        other = next((k for group in OVERLAPS if c in group for k in sorted(group & seen)), None)
        if not other:
            other = next((k for k in courses.get(c, {}).get("aliases", []) if k in seen), None)
        if other:
            conflicts.append(f"Check overlapping credit for {other} and {c}. Only {other} is counted.")
            return False
        seen.add(c)
        return True

    history = [h for h in sorted(plan["history"], key=lambda h: h["status"] != "completed")
               if h.get("grade") in NO_CREDIT or keep(h["course"])]
    quarters = {t: [c for c in plan.get("quarters", {}).get(t, []) if keep(c)] for t in terms}
    return {**plan, "history": history, "quarters": quarters}, conflicts


def _evaluation(catalog, plan, major, series):
    recorded = {h["course"] for h in plan["history"]} | {c for q in plan["quarters"].values() for c in q}
    rules = _rules(catalog, major, series, recorded)
    scoped = _scope(catalog, plan, rules)
    distinct, conflicts = _distinct(plan, catalog["terms"], catalog["courses"])
    result = evaluate(scoped, distinct)
    # Board headers show registration loads. Degree totals above can be lower
    # when two registrations overlap or prior work reduces the credit earned.
    result["units"]["by_term"] = {
        t: sum(catalog["courses"].get(c, {}).get("units", 0) for c in plan["quarters"].get(t, ()))
        for t in catalog["terms"]
    }
    for t, ids in distinct["quarters"].items():
        for c in ids:
            if c in scoped["courses"] and scoped["courses"][c]["units"] < catalog["courses"][c]["units"]:
                result["issues"].append(dict(term=t, course=c, status="review",
                    message="Only two units count toward degree credit after STA 013. Confirm the registration load."))
    for h in distinct["history"]:
        if catalog["courses"].get(h["course"], {}).get("undergraduate") is False:
            result["issues"].append(dict(term="History", course=h["course"], status="review",
                                         message="Confirm how graduate or professional units apply to this degree."))
    for note in conflicts:
        result["issues"].append(dict(term="History", course="", status="review", message=note))
    removed = set(c for q in plan["quarters"].values() for c in q) - set(c for q in distinct["quarters"].values() for c in q)
    for term, ids in plan["quarters"].items():
        for c in ids:
            if c in removed:
                result["checks"].append(dict(term=term, course=c, status="review",
                                             message="Confirm the overlapping course credit with advising."))
    history = {h["course"]: h for h in distinct["history"] if h["status"] == "completed"}
    for row, rule in zip(result["requirements"], rules):
        row["source"] = rule["source"]
        if major not in PROGRAMS and row["area"] == "major":
            row["counted"] = [c for c in rule["courses"] if c in history and history[c].get("grade") not in NO_CREDIT]
        if major in PROGRAMS and major not in LETTERS and row["area"] == "major":
            passed = [c for c in row["counted"] if history.get(c, {}).get("grade") == "P"]
            substitution = major == CS and series != SERIES_36 and row["label"] == "Programming sequence"
            if passed or substitution:
                counts = result["coverage"]["major"]
                counts[row["status"]] -= 1
                counts["review"] += 1
                row["status"] = "review"
                if passed:
                    row["detail"] += " Confirm letter-grade rules or exceptions for " + ", ".join(passed) + "."
                if substitution:
                    row["detail"] += " The CS catalog lists the 036 sequence. Confirm the department’s 032/034 substitution."
    return result


def evaluate_selected(catalog, plan, major_id):
    return _evaluation(catalog, plan, major_id, _series(plan, major_id))


def _row(key, label, detail, source="department", status="review", **values):
    row = dict(id=key, label=label, area="petition", detail=detail, source=SOURCES[source], status=status,
               counted=[], remaining=[], target=0, completed=0, planned=0)
    row.update(values)
    return row


def _gpa(label, records, threshold, catalog, source, minimum=False):
    total, units = 0, 0
    omitted, low = [], []
    for h in records:
        c, grade = h["course"], h.get("grade")
        load, warning = credit_units(catalog["courses"][c], h.get("units"))
        if grade not in POINTS or warning:
            omitted.append(c)
            continue
        if minimum and POINTS[grade] < 1.7:
            low.append(c)
        total += load * POINTS[grade]
        units += load
    status = "review"
    text = f"Minimum {threshold:.1f}" + (" with C- or higher in each course." if minimum else ".")
    if units:
        text += f" Recorded GPA {total / units:.3f} across {units:g} graded units."
        if not omitted:
            status = "completed" if total >= threshold * units - 1e-9 else "remaining"
    else:
        text += " No confirmed letter-grade evidence."
    if omitted:
        text += " Confirm grade or units for " + ", ".join(omitted) + "."
    if low:
        text += " Below C- in " + ", ".join(low) + "."
        status = "remaining"
    return _row(label, label, text, source, status)


def _letters_targets(major, codes):
    """Resolve each preparation choice from the evidence in priority order."""
    def pick(pool):
        return next((c for c in codes if c in pool), pool[0])

    linear = pick(["MAT 022A", "MAT 067", "MAT 027A", "BIS 027A"])
    if major == DS:
        return [*PROGRAMS[DS]["petition"], linear, pick(["ECS 032A", "ECS 036A"]),
                pick(["ECS 032B", "ECS 036C"])]
    calculus = [pick(["MAT 021" + i, "MAT 019" + i, "MAT 017" + i]) for i in "ABC"]
    intro = ["STA 032", "STA 100", "STA 013", "STA 013V", "STA 013Y"]
    pair = ["STA 035A", "STA 035B"]
    chosen = pair if set(codes).intersection(pair) and not set(codes).intersection(intro) else [pick(intro)]
    return [*calculus, linear, *chosen]


def _letters_petition(catalog, plan, major, degree, start):
    source = "lottery" if major == DS else "statistics"
    records = [h for h in plan["history"] if h["status"] == "completed"]
    earned = [h["course"] for h in records if h.get("grade") not in NO_CREDIT]
    future = [h["course"] for h in plan["history"] if h["status"] == "in_progress"]
    future += [c for q in plan["quarters"].values() for c in q]
    target = _letters_targets(major, earned + future)
    legacy_review = False
    if major == DS and "STA 035A" not in earned:
        alternate = next((c for c in ("STA 032", "STA 100", "STA 013") if c in earned), None)
        if alternate:
            # Spring is the last lottery in 2026–27. Coursework completed
            # during Spring cannot have grades by its application window.
            last = term_rank("Spring 2027")
            candidate = [alternate if c == "STA 035A" else c for c in target]
            ready = {h["course"] for h in plan["history"]
                     if term_rank(h.get("term")) < last and
                     ((h["status"] == "completed" and h.get("grade") in POINTS and h["course"] in earned)
                      or (h["status"] == "in_progress" and h.get("term")))}
            ready.update(c for t, q in plan["quarters"].items() if term_rank(t) < last for c in q)
            if term_rank(start) <= last and set(candidate) <= ready:
                target = candidate
            elif "STA 035A" not in future:
                legacy_review = alternate != "STA 013" or term_rank(start) <= last
    done = [c for c in target if c in earned]
    planned = [c for c in target if c in future]
    left = [c for c in target if c not in done + planned]
    status = "remaining" if left else "planned" if planned else "completed"
    detail = "Modeled preparation uses " + ", ".join(target) + "."
    if major == DS:
        detail += " STA 013, 032 or 100 can replace 035A for the 2026–27 lottery only. From Fall 2027, 013 ends and 032/100 require individual review. Degree rules differ."
        if legacy_review:
            detail += " Confirm lottery timing and substitution with Statistics before counting the alternative."
            if left == ["STA 035A"]:
                status = "review"
    else:
        detail += " Alternatives include MAT 017 or 019, MAT 067 or 027A, and STA 013, 032, 100 or both 035A and 035B."
    courses = _row("prep", "Preparatory coursework", detail, source, status, counted=done + planned,
                   remaining=left, target=len(target), completed=len(done), planned=len(planned))
    gpa = _gpa("Preparation GPA", [h for h in records if h["course"] in target],
               3.2 if major == DS else 3.0, catalog, source, True)
    if gpa["status"] == "completed" and status != "completed":
        gpa["status"] = "review"
    gpa["detail"] += " Use the underlying UC Davis letter grade for P/NP and letter grades for transfer courses."
    rows = [courses, gpa]
    units = sum(credit_units(catalog["courses"][h["course"]], h.get("units"))[0]
                for h in records if h["course"] in earned)
    if major == DS:
        rows.append(_row("lottery", "Capped lottery · admission not guaranteed",
                         f"{units:g} recorded units. Stay below 135 excluding AP, IB and A-Level work. All prerequisites must be graded before entering. Apply on instructional days 10–20 of a non-summer quarter. Keep a backup major.", source))
        rows.append(_row("advisor", "After lottery selection",
                         "Meet a Statistics staff advisor by the given deadline to build a plan. The advisor files the petition. Verify college rules. No double major with CS, CSE or Statistics.", source))
    else:
        major_courses = {c for r in degree if r["area"] == "major" for c in r["counted"]}
        applied = [h for h in records if h["course"] in major_courses]
        upper = [h for h in applied if h["course"].split()[-1].startswith("1")]
        rows.append(_gpa("Overall UC GPA", records, 2, catalog, source))
        rows.append(_gpa("Recorded major GPA", applied, 2, catalog, source))
        if upper:
            rows.append(_gpa("Upper-division major GPA", upper, 2, catalog, source))
        rows.append(_row("limit", "Good standing and unit limits",
                         f"{units:g} recorded units. Confirm good standing and completion within the 225-unit college limit.", source))
        rows.append(_row("advisor", "Advising and OASIS",
                         "Meet a Statistics peer advisor. Save track and change worksheets, submit a plan to Statistics and file a Change of Program petition. At 90 units or less a three-quarter plan is sufficient. B.S. students select one track.", source))
    return rows


def _petition(catalog, plan, major, current, degree, series, start):
    if current == major:
        return [_row("stay", "Current major", "No change-of-major petition is needed to stay.", "registrar", "completed")]
    rows = []
    if major in LETTERS:
        rows.extend(_letters_petition(catalog, plan, major, degree, start))
    elif major in PROGRAMS:
        p = PROGRAMS[major]
        cs = major in CS_MAJORS
        target = p["petition"] + (series if cs else [])
        source = "department" if cs else "engineering"
        records = [h for h in plan["history"] if h["status"] == "completed"]
        earned = [h["course"] for h in records if h.get("grade") not in NO_CREDIT]
        progress = [h["course"] for h in plan["history"] if h["status"] == "in_progress"]
        progress += [c for q in plan["quarters"].values() for c in q]
        done = [c for c in target if c in earned]
        future = [c for c in target if c in progress]
        left = [c for c in target if c not in done + future]
        status = "remaining" if left else "planned" if future else "completed"
        detail = "First-year admission pathway. Complete " + ", ".join(target) + "."
        if cs:
            detail += " Use one full ECS sequence, 032A/B/C plus 034 or 036A/B/C. The 036 sequence is restricted. Confirm substitutions."
        rows.append(_row("prep", "Preparatory coursework", detail, source, status,
                         counted=done + future, remaining=left, target=len(target), completed=len(done), planned=len(future)))
        if cs:
            prep = _gpa("Preparation GPA", [h for h in records if h["course"] in target], 3, catalog, source, True)
            if prep["status"] == "completed" and status != "completed":
                prep.update(status="review", detail=prep["detail"] + " Recalculate after the full sequence.")
            rows += [prep, _gpa("Overall UC GPA", records, 3, catalog, source)]
        required = {c for r in degree if r["area"] == "major" for c in r["counted"]}
        science = [h for h in records if h["course"] in required | set(target)
                   and h["course"].split()[0] in {"MAT", "PHY", "CHE", "BIS"}
                   and (not cs or h["course"] not in target)]
        rows.append(_gpa("Other required sciences and math" if cs else "Required sciences and math",
                         science, 2, catalog, source, True))
        eng = [h for h in records if h["course"].split()[0] in ENGINEERING]
        rows.append(_gpa("All engineering coursework", eng, 2, catalog, source))
        problems = [h["course"] for h in records if h["course"] in required | set(target)
                    and (h.get("grade") not in POINTS or h["course"].split()[0] in ENGINEERING and POINTS[h["grade"]] < 1.7)]
        rows.append(_row("grades", "Letter grades and credit", "Engineering degree credit requires letter grades. Required UC Davis engineering courses need C- or better."
                         + (" Verify " + ", ".join(problems) + "." if problems else " Check exclusions, cross-listings and mandatory pass-only courses."), source))
        amount = sum(credit_units(catalog["courses"][h["course"]], h.get("units"))[0]
                     for h in records if h["course"] in earned)
        rows.append(_row("limits", "Quarter and unit limits",
                         f"{amount:g} recorded units. Complete one UC Davis quarter with at least 12 units. "
                         "Above 135 cumulative units requires individual review. Exclude AP, IB and A-Level credit. "
                         "Confirm registration, good standing and minimum progress.", source))
        if cs:
            advice = ("Book an advising appointment to switch between CS and CSE." if current in CS_MAJORS else
                      "Attend a mandatory change-of-major session before the department reviews your plan.")
            rows.append(_row("advising", "CS advising", advice + " CS and CSE cannot be a double major.", source))
            rows.append(_row("scope", "Verify the applicable preparation list",
                             "The general college FAQ lists chemistry and calculus preparation beyond the department list. Confirm which apply before filing.", "engineering"))
        rows.append(_row("transfers", "Transfer admission and exceptions",
                         "Transfers must also verify the admission-year courses and GPA for the intended major. Confirm substitutions and prior college work.", "engineering"))
    else:
        rows.append(_row("review", "Department eligibility", "Ask the department about preparation, grade and GPA minimums, unit deadlines and advising before applying.", "registrar"))
    rows.append(_row("file", "OASIS application and approvals",
                     "After the first UC Davis quarter, only one petition can be pending. File before applying to graduate. Obtain new-major and dean approval. Within a college, also obtain the current advisor’s approval.", "registrar"))
    return rows


def _goals(catalog, rules, known, overlap, strategy, major):
    """Choose one representative combination, honoring previously earned alternatives."""
    reasons = {}
    for rule in rules:
        if rule["kind"] in {"units", "review"}:
            continue
        pool = rule["courses"]
        candidates = sorted(pool, key=lambda c: (
            c not in known, -overlap[c] if strategy == "shared" and major not in LETTERS else 0,
            c not in catalog["courses"], pool.index(c)))
        needed = rule.get("target", len(pool))
        for c in candidates:
            if needed <= 0:
                break
            if any(c in group and (group - {c}) & (known | reasons.keys()) for group in OVERLAPS):
                continue
            if c not in known and (c == "CHE 002A" and {"CHE 004A", "CHE 004B"} & known):
                continue
            if c not in known and c == "ECS 111" and "ECS 171" in known:
                continue
            reasons[c] = rule["label"]
            needed -= 1
        if needed:
            return {}, "Confirm credit exclusions or an alternative for " + rule["label"] + "."
    if "PHY 009C" in reasons and "MAT 021D" not in reasons:
        reasons["MAT 021D"] = "Preparation for PHY 009C"
    if "EEC 100" in reasons and "EEC 100" not in known:
        reasons["EEC 010"] = "Standard preparation for EEC 100. Check consent or a substitution."
    if major == DS:
        if "MAT 168" in reasons and "MAT 168" not in known and not ({"MAT 067", "MAT 108V"} & (known | reasons.keys())):
            reasons["MAT 108"] = "Preparation for MAT 168"
        if "STA 035A" not in known and {"STA 032", "STA 100"} & known:
            return {}, "STA 035A has a credit exclusion with STA 032 or STA 100. Confirm the approved substitution with Statistics."
        if "ECS 036B" in known and "ECS 036C" in reasons and "ECS 036C" not in known:
            reasons.pop("ECS 017", None)
            reasons["ECS 020"] = "Discrete mathematics and preparation for ECS 036C"
    return reasons, None


def _ready(expr, grades, earlier, current):
    """Do not use a review-only OR branch to evade a known course dependency."""
    if not expr or "review" in expr:
        return True
    if "course" in expr:
        state, _ = _check(expr, grades, earlier, current, set())
        return state != "missing"
    if "all" in expr:
        return all(_ready(child, grades, earlier, current) for child in expr["all"])
    options = [child for child in expr["any"] if "review" not in child]
    return not options or any(_ready(child, grades, earlier, current) for child in options)


def _milestone(codes, terms, quarters, grades, progress):
    if set(codes) <= grades.keys():
        return "Met on record"
    met = set(grades) | set(progress)
    if set(codes) <= met:
        return "After in-progress courses"
    for term in terms:
        met.update(quarters[term])
        if set(codes) <= met:
            return term
    return None


def _suggest(catalog, plan, settings, major, series, strategy, overlap):
    terms = catalog["terms"]
    start = terms.index(settings["start"])
    goal = terms.index(settings["graduation"])
    cap = settings["load"]
    frozen = set(settings["lockedTerms"])
    locks = set(settings["lockedCourses"])
    quarters = {term: [c for c in plan["quarters"].get(term, []) if term in frozen or c in locks] for term in terms}
    fixed = {c for q in quarters.values() for c in q}
    if locks - fixed:
        return None, "Replace or release a locked course that is no longer in the plan."
    if any(quarters[t] for t in terms[:start]):
        return None, "A locked course precedes your start. Move the start earlier or release that lock."
    grades = {h["course"]: h.get("grade") for h in plan["history"]
              if h["status"] == "completed" and h.get("grade") not in NO_CREDIT}
    progress = {h["course"]: "in progress" for h in plan["history"] if h["status"] == "in_progress"}
    known = set(grades) | set(progress) | fixed
    rules = _rules(catalog, major, series, known)
    reasons, error = _goals(catalog, rules, known, overlap, strategy, major)
    if error:
        return None, error
    p = PROGRAMS[major]
    prep = set(p["petition"] + (series if p.get("series") else []))
    if major in LETTERS:
        prep = set(_letters_targets(major, list(reasons)))
    core = set(reasons)
    for code in fixed:
        reasons.setdefault(code, "Kept by your lock")
    invalid = set(reasons) - catalog["courses"].keys()
    if invalid:
        return None, "Missing catalog data for " + ", ".join(sorted(invalid)) + ". Confirm an alternative."
    pending = set(reasons) - known
    repeats = pending & {h["course"] for h in plan["history"]}
    if repeats:
        return None, "Review repeat eligibility and update your record for " + ", ".join(sorted(repeats)) + "."
    if not pending and not fixed:
        return None, "All modeled core courses are recorded. Confirm remaining degree and elective credit with advising."
    if len(pending) > 80 or len(fixed) > 80 or len(terms) > 24:
        return None, "This request exceeds the route planner’s course or quarter limit."
    scope = _scope(catalog, {**plan, "quarters": {"goals": list(reasons)}}, rules)
    courses = scope["courses"]
    loads = {c: catalog["courses"][c]["units"] for c in reasons}
    hours = {t: sum(loads[c] for c in q) for t, q in quarters.items()}
    over = next((t for t in terms if hours[t] > cap), None)
    if over:
        return None, f"Locks in {over} exceed {cap} units. Unlock a course or raise the load."
    deps = {c: set(_refs(courses[c].get("prereq"))) & reasons.keys() for c in reasons}
    # Transitive reach gives long chains priority. Iterate only within named goals.
    for _ in range(len(deps)):
        expanded = {c: d.union(*(deps[x] for x in d)) for c, d in deps.items()}
        if expanded == deps:
            break
        deps = expanded
    unlocks = Counter(x for d in deps.values() for x in d)
    urgent = set().union(*(deps[c] for c in fixed))
    earlier = dict(progress)
    messages = []
    for i in range(start, len(terms)):
        term = terms[i]
        present = quarters[term]

        def prepared(c):
            if c in {"ECS 032C", "ECS 034"} and not term.startswith("Fall" if c == "ECS 032C" else "Winter"):
                return False
            if c == "CHE 002A" and "CHE 001" not in known:
                return True  # Placement still needs a human check.
            return _ready(courses[c].get("prereq"), grades, earlier, present)

        if term not in frozen:
            capacity = cap
            if strategy == "balanced" and i < goal:
                future = [t for t in terms[i:goal + 1] if t not in frozen]
                total = sum(loads[c] for c in pending) + sum(hours[t] for t in future)
                capacity = min(cap, max(5, 4 * ceil(total / max(1, 4 * len(future)))))
            while pending:
                def rank(c):
                    shared = -overlap[c] if strategy == "shared" else 0
                    offered = c in catalog.get("available", {}).get(term, [])
                    return (c not in urgent, not offered, shared, c not in prep, -unlocks[c], c)

                def eligible(c):
                    if hours[term] + loads[c] > capacity:
                        return False
                    if c == "ECS 188" and i - start < 3 and len(grades) < 20:
                        return False
                    return prepared(c)

                selected = min((c for c in pending if eligible(c)), key=rank, default=None)
                if selected is None:
                    break
                present.append(selected)
                hours[term] += loads[selected]
                pending.remove(selected)
        for c in present:
            if c in fixed and not prepared(c):
                return None, f"Check prerequisites and offering season for locked {c} in {term}. Move it or unlock it."
        earlier.update({c: term for c in present})
    if pending:
        return None, ("No complete path found within the available quarters. Check grades, unlock time, "
                      "or raise the load. Still open: " + ", ".join(sorted(pending)) + ".")
    check = _evaluation(catalog, {**plan, "quarters": quarters}, major, series)
    blockers = [i for i in check["checks"] if i["status"] == "missing"]
    if blockers:
        error = blockers[0]
        return None, f"{error['course']} in {error['term']} needs attention. {error['message']}"
    unresolved = [i["course"] for i in check["checks"] if i["status"] == "review"]
    if unresolved:
        messages.append("Check prerequisite or placement evidence for " + ", ".join(unresolved) + ".")
    if any(c not in catalog.get("available", {}).get(t, []) for t, q in quarters.items() for c in q):
        messages.append("Some offerings are unverified. Confirm each quarter in Schedule Builder.")
    future_codes = {c for q in quarters.values() for c in q}
    for c in future_codes:
        details = [reasons[c]]
        if c in prep and major != settings["current"]:
            details.append("petition preparation")
        if overlap[c] > 1:
            details.append(f"shared by {overlap[c]} selected majors")
        if c in fixed and not reasons[c].startswith("Kept"):
            details.append("locked")
        reasons[c] = " · ".join(details)
    finish = _milestone(core, terms, quarters, grades, progress)
    petition = "Already in major" if major == settings["current"] else _milestone(prep, terms, quarters, grades, progress)
    if finish in terms[goal + 1:]:
        messages.append("This core extends past your target. Raise the load or choose a later target.")
    if major != settings["current"]:
        messages.append("Petition timing assumes qualifying grades and GPA. Check advising, standing and unit limits.")
        if any(c in grades and grades[c] not in POINTS for c in prep):
            messages.append("Petition grades are incomplete. Supply letter grades before relying on the projected date.")
            if petition == "Met on record":
                petition = None
        if any(c in grades and POINTS.get(grades[c], 4) < 1.7 for c in prep):
            petition = None
            messages.append("A recorded preparation grade is below C-. Ask an advisor about repeats.")
        if prep <= grades.keys() and all(grades[c] in POINTS for c in prep):
            threshold = 3.2 if major == DS else 3 if major in CS_MAJORS | STATS else 2
            points = sum((POINTS[grades[c]] - threshold) * courses[c]["units"] for c in prep)
            if points < -1e-9:
                petition = None
                messages.append("Preparation GPA is below the entry threshold. Confirm options with an advisor.")
        earned = check["units"]["completed"]
        projected = earned + check["units"]["in_progress"]
        if petition in terms:
            projected += sum(courses[c]["units"] for t in terms[:terms.index(petition) + 1] for c in quarters[t])
        if major == DS and projected >= 135:
            petition = None
            messages.append("The projected record reaches 135 units. Confirm exclusions before planning a lottery entry.")
        elif major not in LETTERS and projected > 135:
            messages.append("Projected units exceed 135. Confirm exclusions and appeal requirements with Engineering.")
        if major == DS:
            messages.append("The Data Science lottery requires graded work and fewer than 135 eligible units. Entry is not guaranteed.")
            if "STA 013" in grades and "STA 035A" in future_codes:
                messages.append("STA 035A carries only two units after STA 013. Confirm your lottery term and remaining credit.")
    short = max(0, 180 - sum(check["units"][s] for s in ("completed", "in_progress", "planned")))
    if short:
        messages.append(f"At least {short:g} more units toward 180. Add approved electives and other degree work.")
    label, summary = STRATEGIES[strategy]
    return dict(id=major + "-" + strategy, major=major, label=label, summary=summary,
                quarters=quarters, units=hours, reasons={c: reasons[c] for c in sorted(future_codes)},
                petitionTerm=petition, finishTerm=finish, messages=messages,
                shared=sum(overlap[c] > 1 for c in future_codes)), None


def generate(catalog, plan, settings):
    """Compare the saved plan and propose alternatives without applying any."""
    result = {"comparisons": [], "routes": [], "messages": []}
    if settings["year"] != RULES["year"]:
        result["messages"].append("This year has no verified route rules. Choose " + RULES["year"] + ".")
        return result
    current = settings["current"]
    majors = list(dict.fromkeys([current, *settings["targets"]]))
    kept = {t: [c for c in q if t in settings["lockedTerms"] or c in settings["lockedCourses"]]
            for t, q in plan["quarters"].items()}
    series = _series({**plan, "quarters": kept}, current)
    dated = [h["course"] for h in plan["history"] if term_rank(h.get("term")) >= term_rank(settings["start"])]
    overlap = Counter()
    for major in majors:
        rules = _rules(catalog, major, series)
        if major in PROGRAMS:
            overlap.update({c for rule in rules if rule["area"] == "major" for c in rule["courses"]})
    distinct, conflicts = _distinct(plan, catalog["terms"], catalog["courses"])
    _, fixed_conflicts = _distinct({**plan, "quarters": kept}, catalog["terms"], catalog["courses"])
    for major in majors:
        supported = major in PROGRAMS
        raw = catalog.get("majors", {}).get(major, {})
        label = PROGRAMS[major]["label"] if supported else (raw.get("title", major) + " " + raw.get("degree", "")).strip()
        evaluation = _evaluation(catalog, plan, major, series)
        degree = evaluation["requirements"]
        petition = _petition(catalog, distinct, major, current, degree, series, settings["start"])
        matches = {c for row in degree if row["area"] == "major" for c in row["counted"]}
        carry = [h["course"] for h in distinct["history"] if h["course"] in matches
                 and h["status"] == "completed" and h.get("grade") not in NO_CREDIT]
        messages = list(conflicts)
        if raw.get("admissionNote"):
            messages.append(raw["admissionNote"])
        messages.extend(i["message"] for i in evaluation["issues"] if i["term"] == "History" and i["message"] not in messages)
        result["comparisons"].append(dict(id=major, label=label, current=major == current, supported=supported,
                                           degree=degree, petition=petition, carry=carry, messages=messages))
        if not supported:
            messages.append("Catalog matches need advisor review. No verified automatic path is available for this major.")
            continue
        if dated:
            messages.append("Choose a start after your dated coursework or correct the recorded terms for " + ", ".join(dated) + ".")
            if messages[-1] not in result["messages"]:
                result["messages"].append(messages[-1])
            continue
        if fixed_conflicts:
            messages.append("Resolve overlapping credit in your history or unlock conflicting courses before regenerating routes.")
            continue
        seen, errors = set(), set()
        for strategy in STRATEGIES:
            if strategy == "shared" and not any(n > 1 for n in overlap.values()):
                continue
            route, error = _suggest(catalog, plan, settings, major, series, strategy, overlap)
            if error:
                errors.add(error)
                continue
            key = tuple(tuple(sorted(ids)) for ids in route["quarters"].values())
            if key not in seen:
                result["routes"].append(route)
                seen.add(key)
        if not seen:
            messages.extend(sorted(errors))
            result["messages"].append(label + " · " + " ".join(sorted(errors)))
    return result
