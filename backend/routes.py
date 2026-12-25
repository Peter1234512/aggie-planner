"""Deterministic, bounded route suggestions over reviewed course groups.

Only the selected major's compact graph participates in grading and planning.
Catalog heading matches are evidence for review, never executable degree rules.
"""

from collections import Counter
from itertools import zip_longest
from math import ceil
from . import breadth, choices, credits, eligibility, majors, milestones, minors, offerings, prereqs, search

from .degree import GRADES, NO_CREDIT, _check, credit_units, evaluate, term_rank

RULES, PROGRAMS, COLLEGE = majors.RULES, majors.PROGRAMS, majors.COLLEGE
SOURCES = RULES["sources"]
CS, CSE = "computer-science-bs", "computer-science-engineering-bs"
CE, EE = "computer-engineering-bs", "electrical-engineering-bs"
DS, STA_AB, STA_BS = "data-science-bs", "statistics-ab", "statistics-bs"
STATS = {STA_AB, STA_BS}
LETTERS = {m for m, college in COLLEGE.items() if college == "letters"}
PLACED = "CHE 001"  # For students who miss the chemistry placement score, so a plan doesn't add it.
ENGINEERS = {m for m, college in COLLEGE.items() if college == "engineering"}
CHANGE = majors.CHANGE  # Majors whose change-of-major rules are data.
CS_MAJORS = {CS, CSE}
SERIES_36 = ["ECS 036A", "ECS 036B", "ECS 036C"]
SERIES_32 = ["ECS 032A", "ECS 032B", "ECS 032C", "ECS 034"]
ENGINEERING = set("BIM BPT EAE EAD EBS ECH ECI ECS EEC EME EMS ENG MAE MDD STE WRE".split())
POINTS = dict(zip(GRADES, [0, .7, 1, 1.3, 1.7, 2, 2.3, 2.7, 3, 3.3, 3.7, 4, 4]))
OVERLAPS = credits.OVERLAPS
STRATEGIES = {
    "early": ("Preparation first", "Prioritize petition courses and long prerequisite chains within your load."),
    "balanced": ("Balanced path", "Spread the modeled coursework across your remaining quarters."),
    "shared": ("Keep options open", "Prioritize courses shared by your selected majors."),
}


def covered():
    return list(PROGRAMS)


def tracks():
    """{major: {track: its name}}. A program's `tracks` start with the default one, which is the program's own rules."""
    return {m: {k: t["name"] for k, t in p["tracks"].items()} for m, p in PROGRAMS.items() if "tracks" in p}


def _program(major, plan):
    """A major's rules, with the student's track. A track holds only what's different from the major's own rules.

    Its `accept` adds to the major's, list by list.
    """
    program = PROGRAMS.get(major)
    track = (program or {}).get("tracks", {}).get((plan.get("tracks") or {}).get(major))
    if not track:
        return program
    shared, labels = program.get("accept", {}), {label for label, *_ in track.get("choices", program["choices"])}
    return {**program, **track, "accept": {**{k: v for k, v in shared.items() if k in labels}, **track.get("accept", {})}}


def structured_prereqs():
    expr = dict(RULES["prerequisites"])
    expr["EEC 173A"] = expr["ECS 152A"]
    expr["EEC 140AV"] = expr["EEC 140A"]
    return expr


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


def _version(ids, options, known):
    """The way through a "choose one series" group that the student is furthest along: `ids` when it's a tie.

    A way that would need a class with no credit left, like STA 032 after STA 100, comes after the others.
    """
    def progress(option):
        have = sum(c in known for c in option)
        return have == len(option), not any(c not in known and choices.worthless(c, known) for c in option), have
    return max([ids, *options], key=progress)


def _spread(courses, p, picks, known):
    """Set how many classes each core group needs, when two of the groups need two and the student chooses which.

    The groups with the most classes so far take the extra one. A three-unit class there leaves the
    major short of its upper-division units, so the electives list asks for one more.
    """
    spec, rows = p["spread"], {label: pick for (label, *_), pick in zip(p["choices"], picks)}
    filled = {}
    for label in spec["labels"]:
        row = {**rows[label], "target": 2}
        filled[label] = choices.assign(courses, [row], known, ())[0]
    extra = sorted(spec["labels"], key=lambda label: -len(filled[label]))[:spec["extra"]]
    counted = [c for label in spec["labels"] for c in filled[label][:2 if label in extra else 1]]
    for label in spec["labels"]:
        rows[label]["target"] = 2 if label in extra else 1
        rows[label]["more"] = (rows[label]["more"] + " " + spec["note"]).strip()
    if any(courses[c]["units"] < 4 for c in counted):
        rows[spec["short"]]["target"] += 1


def _mine(ids, same, known):
    """Each required class, or the version of it the student has: ENG 017V in place of ENG 017, BIS 002A in place of BIO 002."""
    return [next((d for d in (c, *same.get(c, ()), *prereqs.REPLACES.get(c, ())) if d in known), c) for c in ids]


def _areas(courses, p, picks, known):
    """Set how many classes each area needs, when the student chooses which areas to go deep in.

    The areas with the most classes so far take the biggest sizes. An area left at zero needs none.
    """
    rows = {label: pick for (label, *_), pick in zip(p["choices"], picks)}
    for spec in p["fields"]:
        most = max(spec["sizes"])
        have = {label: len(choices.assign(courses, [{**rows[label], "target": most}], known, ())[0]) for label in spec["labels"]}
        order = sorted(spec["labels"], key=lambda label: -have[label])
        for label, size in zip_longest(order, spec["sizes"], fillvalue=0):
            rows[label]["target"] = size
            rows[label]["more"] = f"{spec['note']} {rows[label]['more']}".strip()


def _by_units(courses, p, groups, picks, known):
    """Set how many classes a list needs when the catalog counts units: the student's own first, then the suggested ones."""
    specs = [p.get("accept", {}).get(label, {}) for label, *_ in p["choices"]]
    if not any("total" in spec or "reach" in spec for spec in specs):
        return
    known = [c for c in known if c in courses]
    required = [c for group in groups for c in group[1:]]
    counted = ["total" in spec or "reach" in spec for spec in specs]
    held = choices.assign(courses, [{**pick, "target": len(known) if units else pick["target"]} for pick, units in zip(picks, counted)],
                          known, required)
    taken = {*known, *required}
    fill = [[*mine, *(c for c in pick["suggested"] if c not in taken)] for mine, pick in zip(held, picks)]
    upper = sum(courses[c]["units"] for c in [*required, *(c for ids, pick, units in zip(fill, picks, counted) if not units
                                                           for c in ids[:pick["target"]])] if c in courses and choices.upper(c))
    for spec, pick, ids, units in zip(specs, picks, fill, counted):
        if not units:
            continue
        amount = spec.get("total") or max(0, spec["reach"] - upper)
        size = count = 0
        for c in ids:
            if size >= amount:
                break
            size, count = size + courses[c]["units"], count + 1
        pick.update(amount=amount, target=count + ceil(max(0, amount - size) / 4))
        if amount:
            pick["more"] = f"At least {amount:g} units. {pick['more']}".strip()


def _rules(catalog, major, series, known=(), plan=None, everything=False):
    """The degree's rules. A "choose" row lists the classes in `known` that fill it, then what the app suggests.

    everything: list every class the catalog allows instead, whatever the student has.
    """
    plan = plan or {}
    p = _program(major, plan)
    raw = catalog.get("majors", {}).get(major, {})
    source = p["source"] if p else raw.get("source", SOURCES["catalog"])
    rows = []
    if p:
        groups = p["groups"] + ([["Programming sequence", *series]] if p.get("series") else [])
        if major in (CE, EE):
            if plan.get("pathway") == "transfer" or plan.get("currentMajor", major) != major:
                groups = groups + [["Upper-division substitution for EEC 001 · 2 units minimum",
                                    "EEC 116"]]
            else:
                groups = groups + [["First-year introduction", "EEC 001"]]
        same, confirm = p.get("same", {}), p.get("confirm", {})
        asked = {label: {*ids, *(c for way in p.get("instead", {}).get(label, ()) for c in way)} for label, *ids in groups}
        groups = [[label, *_version(_mine(ids, same, known), [_mine(way, same, known) for way in p.get("instead", {}).get(label, ())],
                                    set(known))] for label, *ids in groups]
        picks = []
        for label, target, *ids in p["choices"]:
            if major == EE and label == "Design laboratory electives" and (
                    plan.get("pathway") == "transfer" or plan.get("currentMajor", major) != major):
                ids = [c for c in ids if c != "EEC 116"]
            spec = p.get("accept", {}).get(label, {})
            pool = choices.full(catalog["courses"], p, label, ids)
            picks.append(dict(target=target, suggested=ids, pool=pool, needs=spec.get("needs", {}), one=spec.get("one", ()),
                              more=spec.get("more", "")))
        needed = {c for group in groups for c in group[1:]}
        if p.get("spread"):
            _spread(catalog["courses"], p, picks, [c for c in known if c not in needed])
        if p.get("fields"):
            _areas(catalog["courses"], p, picks, [c for c in known if c not in needed])
        _by_units(catalog["courses"], p, groups, picks, known)
        lists = ([r["pool"] for r in picks] if everything else
                 choices.narrow(catalog["courses"], picks, list(known), needed))
        for i, (label, *ids) in enumerate(groups):
            rows.append(_rule(f"required-{i}", label, source, "required", ids))
            rows[-1]["confirm"] = confirm.get(label)
            rows[-1]["ended"] = {c: prereqs.REPLACED[c] for c in ids if c in prereqs.REPLACED and prereqs.REPLACED[c] in asked[label]}
        for i, ((label, *_), pick, ids) in enumerate(zip(p["choices"], picks, lists)):
            target = pick["target"]
            if not target and not everything:
                continue
            elective_source = {"Quantitative economics domain": "domainApplied" if major == STA_BS else "domainAb",
                               "Statistics domain electives": "domainDs", "Related elective": "domainGeneral"}.get(label)
            rows.append(_rule(f"choice-{i}", label, SOURCES.get(elective_source, source), "any" if target == 1 else "pick",
                              ids, target=target, note=f"Choose {target} from " + ", ".join(pick["suggested"]) + "."
                              + (" " + pick["more"] if pick["more"] else "")))
            rows[-1].update(suggested=pick["suggested"], pool=pick["pool"], one=pick["one"], lab=pick["needs"], confirm=confirm.get(label),
                            amount=pick.get("amount"))
        if major in STATS:
            intro = ["STA 032", "STA 100", "STA 013", "STA 013V", "STA 013Y"]
            pair = ["STA 035A", "STA 035B"]
            choose_pair = set(known).intersection(pair) and not set(known).intersection(intro)
            rows.append(_rule("intro", "Introductory statistics", source,
                              "required" if choose_pair else "any", pair if choose_pair else intro,
                              note="Use STA 032, 100, 013 or both 035A and 035B. Check online variants with advising."))
        rows.append(_rule("other", "Other major requirements", source, note=p["review"]))
        if major in LETTERS:
            language = " Verify three quarters of a foreign language or equivalent." if raw.get("degree") == "A.B." else ""
            rows.append(_rule("college", "Letters & Science requirements", SOURCES["letters"], area="college",
                              note="Confirm 64 upper-division units, composition, area requirements, residence and the 225-unit limit." + language))
        elif major not in ENGINEERS:
            name = majors.NAMES[COLLEGE[major]]
            rows.append(_rule("college", f"{name} requirements", breadth.COLLEGES.get(name, source), area="college",
                              note="Confirm upper-division units, composition, residence, GPA and limits on P/NP and special study credit."))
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
                      note="Net credit after recorded repeats, equivalencies and modeled credit limits."))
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
            row["prereq"] = prereqs.latest(c) or {"review": "Check the catalog prerequisite. " + row["prerequisiteText"]}
        row["offered"] = [t for t in catalog["terms"] if c in catalog.get("available", {}).get(t, ())]
        courses[c] = row
        stack.extend(prereqs.refs(row.get("prereq")))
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
        other = next((k for group in OVERLAPS if c in group for k in sorted((group & seen) - {c})), None)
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


def _recorded(plan):
    """Every class that gives credit: finished first, then taking now, then planned."""
    done = [h["course"] for h in plan["history"] if h["status"] == "completed" and h.get("grade") not in NO_CREDIT]
    now = [h["course"] for h in plan["history"] if h["status"] == "in_progress"]
    ahead = [c for t in sorted(plan["quarters"], key=term_rank) for c in plan["quarters"][t]]
    return list(dict.fromkeys(done + now + ahead))


def _evaluation(catalog, plan, major, series):
    recorded = _recorded(plan)
    rules = _rules(catalog, major, series, recorded, plan)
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
                                             message="Confirm the overlapping course credit with advising.",
                                             **eligibility.metadata(c, catalog["courses"].get(c, {}), term)))
    history = {h["course"]: h for h in distinct["history"] if h["status"] == "completed"}
    for row, rule in zip(result["requirements"], rules):
        row.update(source=rule["source"], effective=RULES["year"], ruleVersion=RULES["version"])
        stuck = _no_credit(rule, recorded) if row["status"] == "remaining" and row["area"] == "major" and major in PROGRAMS else {}
        if stuck:
            result["coverage"]["major"]["remaining"] -= 1
            result["coverage"]["major"]["review"] += 1
            row["status"] = "review"
            row["detail"] += " " + " ".join(f"{_covers(c, other)}." for c, other in stuck.items()) + (
                " Ask the department what counts here instead.")
        if major not in PROGRAMS and row["area"] == "major":
            row["counted"] = [c for c in rule["courses"] if c in history and history[c].get("grade") not in NO_CREDIT]
        if rule.get("ended"):
            if row["status"] in ("completed", "planned"):
                counts = result["coverage"][row["area"]]
                counts[row["status"]] -= 1
                counts["review"] += 1
                row["status"] = "review"
            row["detail"] += " " + " ".join(f"You have {old}. The major now asks for {new}." for old, new in rule["ended"].items()) + (
                " Ask the department to confirm it counts.")
        if rule.get("confirm"):
            # The department decides this one. A placement can stand in for a class, and an advisor approves a list.
            was, row["detail"] = row["status"], f"{row['detail']} {rule['confirm']}"
            if was == "remaining" if rule["kind"] == "required" else was in ("completed", "planned"):
                counts = result["coverage"][row["area"]]
                counts[was] -= 1
                counts["review"] += 1
                row["status"] = "review"
        if major in ENGINEERS and row["area"] == "major":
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
    normalized, ledger = _normalized(catalog, plan, major_id)
    series = _series(normalized, normalized.get("currentMajor") or major_id)
    return _audit(catalog, normalized, ledger, major_id, series, plan)


def open_spots(catalog, plan, major):
    """The classes breadth.suggestions would add to this plan for its open GE and writing rules."""
    plan, _ = _normalized(catalog, plan, major)
    return breadth.suggestions(catalog, plan, major)


def _uses(catalog, major, series, plan, rows):
    """The major's rows, each with what it counts and what could take its place, for the minor's sharing rule."""
    pools = {r["id"]: r["courses"] for r in _rules(catalog, major, series, plan=plan, everything=True) if r["kind"] in ("any", "pick")}
    return [dict(counted=r["counted"], pool=pools.get(r["id"], ())) for r in rows if r["area"] == "major" and r["id"] != "major-units"]


def closeness(catalog, plan, major):
    """[(minor, facts, rows)] for every minor this major can add, with one check of the plan behind them all."""
    plan = {**plan, "minor": None}
    rows = evaluate_selected(catalog, plan, major)["requirements"]
    plan, ledger = _normalized(catalog, plan, major)
    uses = _uses(catalog, major, _series(plan, plan.get("currentMajor") or major), plan, rows)
    return [(m, *minors.evaluate(catalog, plan, ledger, m, major, uses, major in PROGRAMS)[::-1])
            for m in minors.ids() if not minors.blocked(catalog, m, major)]


def major_rules(catalog, plan, major):
    """The major's own requirement rules, each with every class that can count for it."""
    normalized, _ = _normalized(catalog, plan, major)
    series = _series(normalized, normalized.get("currentMajor") or major)
    return [r for r in _rules(catalog, major, series, plan=normalized, everything=True)
            if r["area"] == "major" and r.get("courses")]


def _normalized(catalog, plan, major):
    normalized, ledger = credits.normalize(catalog, plan, major)
    normalized.update(_earnedUnits=ledger["earned"], _progressUnits=ledger["inProgress"],
                      _plannedUnits=ledger["planned"], _ucGPA=ledger.get("gpa"),
                      _gpaAttempts=ledger["gpaAttempts"], _examUnits=ledger["exam"])
    return normalized, ledger


def _audit(catalog, plan, ledger, major, series, raw):
    result = _evaluation(catalog, plan, major, series)
    registration = result["units"]["by_term"]
    checks = {r["course"]: r for r in result["checks"]}
    blocked = {}
    entries = ledger["entries"]
    # Re-evaluate after removing a failed prerequisite so its dependents
    # cannot manufacture projected credit. Each pass removes at least one
    # placed course. Keep the original registrations visible for correction.
    while True:
        missing = {r["course"]: r for r in result["checks"] if r["status"] == "missing"}
        if not missing:
            break
        blocked.update(missing)
        filtered = {t: [c for c in q if c not in blocked] for t, q in plan["quarters"].items()}
        plan, ledger = _normalized(catalog, {**raw, "quarters": filtered}, major)
        result = _evaluation(catalog, plan, major, series)
        for check in result["checks"]:
            c, t = check["course"], check["term"]
            # A generic legacy/consent branch does not repair a removed
            # dependency. Preserve genuine alternatives and recorded waivers.
            if check["status"] == "review":
                course = catalog["courses"][c]
                if c in RULES["prerequisites"]:
                    course = {**course, "prereq": RULES["prerequisites"][c]}
                expr = eligibility.expression(c, course, t)
                lost = set(prereqs.refs(expr)).intersection(blocked)
                if lost:
                    grades = {h["course"]: h.get("grade") for h in plan["history"]
                              if h["status"] == "completed" and h.get("grade") not in NO_CREDIT
                              and term_rank(h.get("gradePostedTerm") or h.get("term")) < term_rank(t)}
                    for code, h in plan.get("prerequisiteOnly", {}).items():
                        if term_rank(h.get("gradePostedTerm") or h.get("term")) < term_rank(t):
                            grades.setdefault(code, h.get("grade"))
                    prior = {x: u for u, q in filtered.items() if term_rank(u) < term_rank(t) for x in q}
                    prior.update({h["course"]: "in progress" for h in plan["history"] if h["status"] == "in_progress"})
                    if not _ready(eligibility._exam(expr, plan.get("examPrereqs", {}).get(c, ())),
                                  grades, prior, filtered[t]):
                        check.update(status="missing", message="Resolve blocked " + ", ".join(sorted(lost))
                                     + " or provide evidence of a qualifying alternative. " + check["message"])
            checks[c] = check
    if blocked:
        result["units"]["by_term"] = registration
        result["checks"] = list(checks.values())
        for c, r in blocked.items():
            result["issues"].append(dict(term=r["term"], course=c, status="missing", message=r["message"]))
        for entry in entries:
            if entry["category"] == "planned" and entry["course"] in blocked:
                r = blocked[entry["course"]]
                ledger["entries"].append({**entry, "status": "excluded", "units": 0,
                                          "source": r["source"], "effective": r["effective"],
                                          "detail": "Excluded from projected credit. " + r["message"]})
                ledger["plannedByTerm"].setdefault(r["term"], 0)
        ledger["messages"].append("Blocked courses excluded from projected credit: " + ", ".join(sorted(blocked)) + ".")
    for check in result["checks"]:
        problem = offerings.problem(catalog["courses"], check["course"], check["term"]) if check["course"] in catalog["courses"] else None
        if problem:
            check.update(message=f"{check['message']} {problem}".strip(),
                         status="review" if check["status"] in ("met", "conditional") else check["status"])
    result["excludedCourses"] = sorted(blocked)
    result["ledger"] = ledger
    result["units"].update(completed=ledger["earned"], in_progress=ledger["inProgress"], planned=ledger["planned"])
    for row in result["requirements"]:
        if row["id"] == "units":
            done, projected = ledger["earned"], ledger["inProgress"] + ledger["planned"]
            status = "completed" if done >= 180 else "planned" if done + projected >= 180 else "remaining"
            if status == "planned" and any(r["status"] == "missing" for r in result["checks"]):
                status = "review"
            row.update(completed=done, planned=projected, status=status,
                       detail=f"{done:g} earned + {projected:g} projected. Net credit toward 180 units. "
                              "All separate course and residence requirements still apply.")
    major_codes = {c for r in result["requirements"] if r["area"] == "major" for c in r["counted"]}
    extras = breadth.evaluate(catalog, {**plan, "_majors": sorted(major_codes),
                                        "_majorProgramSupported": major in PROGRAMS}, major)
    result["breadth"] = extras
    program = _program(major, plan)
    if program:
        # Writing is included in the Engineering catalog program tables.
        writing = {"writing-upper"} if major == CS else {"writing-lower", "writing-upper"}
        if major in ENGINEERS:
            major_codes.update(c for r in extras["rows"] if r["id"] in writing for c in r["counted"])
        completed = sum(h.get("earnedUnits", 0) for h in plan["history"] if h["course"] in major_codes)
        progress = sum(h.get("inProgressUnits", 0) for h in plan["history"] if h["course"] in major_codes)
        future = sum(e["units"] for e in ledger["entries"] if e["category"] == "planned" and e["course"] in major_codes)
        minimum = program["minimum"]
        status = "completed" if completed >= minimum else "planned" if completed + progress + future >= minimum else "remaining"
        detail = (f"{completed:g} earned + {progress + future:g} projected toward {minimum} program units. "
                  "This estimate uses distinct course credit. Verify exam substitutions and unit discrepancies.")
        if status == "remaining" and not any(r["area"] == "major" and r["status"] == "remaining"
                                              for r in result["requirements"]):
            status = "review"
            detail += " Confirm additional major credit or an approved substitution before relying on graduation."
        result["requirements"].append(dict(id="major-units", label="Major unit minimum", area="major",
            kind="units", status=status, target=minimum, completed=completed, planned=progress + future,
            counted=sorted(major_codes), remaining=[], detail=detail, source=program["source"], effective=RULES["year"]))
    result["requirements"].extend(extras["rows"])
    if plan.get("minor") in minors.MINORS:
        uses = _uses(catalog, major, series, plan, result["requirements"])
        rows, result["minor"] = minors.evaluate(catalog, plan, ledger, plan["minor"], major, uses, bool(program))
        result["requirements"].extend(rows)
    for message in ledger.get("messages", []):
        if message not in (i["message"] for i in result["issues"]):
            result["issues"].append(dict(term="History", course="", status="review", message=message))
    for area in {r["area"] for r in result["requirements"]}:
        counts = Counter(r["status"] for r in result["requirements"] if r["area"] == area)
        result["coverage"][area] = {s: counts[s] for s in ("completed", "planned", "remaining", "review")}
    return result


def _row(key, label, detail, source="department", status="review", **values):
    row = dict(id=key, label=label, area="petition", detail=detail, source=SOURCES[source], status=status,
               counted=[], remaining=[], target=0, completed=0, planned=0, effective=RULES["year"])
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
    return _row(label, label, text, source, status, minimum=threshold,
                value=round(total / units, 3) if units else None, gradeFloor=bool(minimum), low=low)


def _targets(catalog, plan, major, codes):
    """The preparation classes for changing into a major, in the version the student has or plans."""
    if major not in CHANGE:
        return _letters_targets(major, codes)
    if "prep" in CHANGE[major]:
        return [next((c for c in codes if c in pool), pool[0]) for pool in CHANGE[major]["prep"]]
    # No list from the department yet: the lower-division classes everyone in the major takes. Languages depend on placement.
    return [c for r in _rules(catalog, major, SERIES_36, codes, plan) if r["kind"] == "required" and r["area"] == "major" and not r.get("confirm")
            for c in r["courses"] if not choices.upper(c)]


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


def _uc_attempts(plan, records):
    pending = [h for h in records if h.get("origin", "ucd") == "ucd" and h.get("grade") in (None, "P", "I")]
    return list(plan.get("_gpaAttempts", ())) + pending


def _preparation(target, records, future, start, floor=1.7):
    existing = {h["course"]: h for h in records}
    done, projected, unknown, left = [], [], [], []
    for c in target:
        row = existing.get(c, {})
        grade = row.get("grade")
        if c in future or term_rank(row.get("gradePostedTerm")) >= term_rank(start):
            projected.append(c)
        elif grade in POINTS and POINTS[grade] >= floor:
            done.append(c)
        elif row and grade not in POINTS and grade not in NO_CREDIT:
            unknown.append(c)
        else:
            left.append(c)
    status = "remaining" if left else "review" if unknown else "planned" if projected else "completed"
    caveat = " Confirm qualifying letter grades or equivalents for " + ", ".join(unknown) + "." if unknown else ""
    return done, projected, left + unknown, status, caveat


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
                     if term_rank(h.get("gradePostedTerm") or h.get("term")) < last and
                     ((h["status"] == "completed" and h.get("grade") in POINTS and h["course"] in earned)
                      or (h["status"] == "in_progress" and h.get("term")))}
            ready.update(c for t, q in plan["quarters"].items() if term_rank(t) < last for c in q)
            if term_rank(start) <= last and set(candidate) <= ready:
                target = candidate
            elif "STA 035A" not in future:
                legacy_review = alternate != "STA 013" or term_rank(start) <= last
    done, planned, left, status, caveat = _preparation(target, records, future, start)
    detail = "Modeled preparation uses " + ", ".join(target) + "." + caveat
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
    units = plan["_earnedUnits"] - plan["_examUnits"]
    if major == DS:
        rows.append(_row("lottery", "Capped lottery · admission not guaranteed",
                         f"{units:g} recorded units. Stay below 135 excluding AP, IB and A-Level work. All prerequisites must be graded before entering. Apply on instructional days 10–20 of a non-summer quarter. Keep a backup major.", source))
        rows.append(_row("advisor", "After lottery selection",
                         "Meet a Statistics staff advisor by the given deadline to build a plan. The advisor files the petition. Verify college rules. No double major with CS, CSE or Statistics.", source))
    else:
        major_courses = {c for r in degree if r["area"] == "major" for c in r["counted"]}
        applied = [h for h in _uc_attempts(plan, records) if h["course"] in major_courses]
        upper = [h for h in applied if h["course"].split()[-1].startswith("1")]
        rows.append(_gpa("Overall UC GPA", _uc_attempts(plan, records), 2, catalog, source))
        rows.append(_gpa("Recorded major GPA", applied, 2, catalog, source))
        if upper:
            rows.append(_gpa("Upper-division major GPA", upper, 2, catalog, source))
        rows.append(_row("limit", "Good standing and unit limits",
                         f"{units:g} recorded units. Confirm good standing and completion within the 225-unit college limit.", source))
        rows.append(_row("advisor", "Advising and OASIS",
                         "Meet a Statistics peer advisor. Save track and change worksheets, submit a plan to Statistics and file a Change of Program petition. At 90 units or less a three-quarter plan is sufficient. B.S. students select one track.", source))
    return rows


def _change_petition(catalog, plan, major, degree, start):
    """The steps for a major whose change-of-major rules are data: what its page says, or what still needs review."""
    spec, source = CHANGE[major], CHANGE[major]["source"]
    ask = spec.get("ask", source)
    records = [h for h in plan["history"] if h["status"] == "completed"]
    earned = [h["course"] for h in records if h.get("grade") not in NO_CREDIT]
    future = [h["course"] for h in plan["history"] if h["status"] == "in_progress"]
    future += [c for q in plan["quarters"].values() for c in q]
    engineer, college = major in ENGINEERS, majors.NAMES[COLLEGE[major]]
    home = "letters" if major in LETTERS else "engineering" if engineer else "catalog"
    target = _targets(catalog, plan, major, earned + future)
    done, planned, left, status, caveat = _preparation(target, records, future, start, 1.7 if engineer else POINTS["D-"])
    review = spec["status"] != "verified"
    if review and status in ("completed", "planned"):
        status = "review"
    label = "Needs review. " if review else ""
    uses = f"Modeled preparation uses {', '.join(target)}." if target else "The catalog has no lower-division class that everyone in this major takes."
    rows = [_row("prep", "Preparatory coursework", f"{label}{uses}{caveat} {spec['note']}",
                 status=status, counted=done + planned, remaining=left, target=len(target), completed=len(done),
                 planned=len(planned))]
    if spec["gpa"]:
        gpa = _gpa("Preparation GPA", [h for h in records if h["course"] in target], spec["gpa"], catalog, "letters")
        if gpa["status"] == "completed" and status != "completed":
            gpa["status"] = "review"
        rows.append(gpa)
    else:
        rows.append(_row("gpa-review", "GPA to change majors", "Needs review. We couldn't check this department's minimum GPA. "
                         "Ask its advisors before you apply."))
    major_courses = {c for r in degree if r["area"] == "major" for c in r["counted"]}
    if engineer:
        rows += _engineering_checks(catalog, plan, records, major_courses | set(target), "engineering")
    else:
        applied = [h for h in _uc_attempts(plan, records) if h["course"] in major_courses]
        rows.append(_gpa("Recorded major GPA", applied, 2, catalog, home))
        rows.append(_row("limit", "Good standing and unit limits",
                         f"{plan['_earnedUnits'] - plan['_examUnits']:g} recorded units. Confirm good standing and "
                         + ("completion within the 225-unit college limit." if major in LETTERS else f"any unit limit with the {college}."), home))
    rows.append(_row("advisor", "Advising and OASIS", spec.get("steps", "Meet the department's advisors, then submit a change of major "
                     "in OASIS. Confirm the steps with them.")))
    for row in rows:
        if row["id"] in ("prep", "gpa-review", "advisor", "Preparation GPA"):
            row["source"] = ask
    return rows


def _engineering_checks(catalog, plan, records, required, source, cs=False, prep=()):
    """The College of Engineering's own rules for changing majors, the same for each of its majors."""
    science = [h for h in records if h["course"] in required and h["course"].split()[0] in {"MAT", "PHY", "CHE", "BIS"}
               and h["course"] not in prep]
    eng = [h for h in _uc_attempts(plan, records) if h["course"].split()[0] in ENGINEERING]
    problems = [h["course"] for h in records if h["course"] in required
                and (h.get("grade") not in POINTS or h["course"].split()[0] in ENGINEERING and POINTS[h["grade"]] < 1.7)]
    amount = plan["_earnedUnits"] - plan["_examUnits"]
    return [_gpa("Other required sciences and math" if cs else "Required sciences and math", science, 2, catalog, source, True),
            _gpa("All engineering coursework", eng, 2, catalog, source),
            _row("grades", "Letter grades and credit", "Engineering degree credit requires letter grades. Required UC Davis engineering courses need C- or better."
                 + (" Verify " + ", ".join(problems) + "." if problems else " Check exclusions, cross-listings and mandatory pass-only courses."), source),
            _row("limits", "Quarter and unit limits",
                 f"{amount:g} recorded units. Complete one UC Davis quarter with at least 12 units. "
                 "Above 135 cumulative units requires individual review. Exclude AP, IB and A-Level credit. "
                 "Confirm registration, good standing and minimum progress.", source)]


def _petition(catalog, plan, major, current, degree, series, start):
    if current == major:
        return [_row("stay", "Current major", "No change-of-major petition is needed to stay.", "registrar", "completed")]
    rows = []
    if major in CHANGE:
        rows.extend(_change_petition(catalog, plan, major, degree, start))
    elif major in LETTERS:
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
        done, future, left, status, caveat = _preparation(target, records, progress, start)
        detail = ("Transfer pathway. Confirm admission-year requirements in addition to " if plan.get("pathway") == "transfer"
                  else "First-year admission pathway. Complete ") + ", ".join(target) + "." + caveat
        if cs:
            detail += " Use one full ECS sequence, 032A/B/C plus 034 or 036A/B/C. The 036 sequence is restricted. Confirm substitutions."
        rows.append(_row("prep", "Preparatory coursework", detail, source, status,
                         counted=done + future, remaining=left, target=len(target), completed=len(done), planned=len(future)))
        if cs:
            prep = _gpa("Preparation GPA", [h for h in records if h["course"] in target], 3, catalog, source, True)
            if prep["status"] == "completed" and status != "completed":
                prep.update(status="review", detail=prep["detail"] + " Recalculate after the full sequence.")
            rows += [prep, _gpa("Overall UC GPA", _uc_attempts(plan, records), 3, catalog, source)]
        required = {c for r in degree if r["area"] == "major" for c in r["counted"]} | set(target)
        rows += _engineering_checks(catalog, plan, records, required, source, cs, target if cs else ())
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


def _repeats(code, known):
    """The class in `known` that leaves this one with no credit, or that overlaps it. None when there isn't one."""
    return credits.covers(code, known)


def _covers(code, other):
    """Why a class isn't worth taking after another one, in words."""
    return f"{code} gives no credit after {other}" if credits.no_credit(code, {other}) else f"{code} covers what {other} does"


def _no_credit(rule, known):
    """{class: the one before it} when every open class in this rule would earn nothing after `known`."""
    left = [c for c in rule["courses"] if c not in known]
    found = {c: _repeats(c, known) for c in left}
    return found if left and all(found.values()) else {}


def _goals(catalog, rules, known, overlap, strategy, major, skipped=(), follow=True, grades=None):
    """Choose one representative combination: finished classes, then the next one in a series, then new ones.

    A skipped class comes last, so it's only chosen when the rule can't be met without it.
    follow: continue a series the student started, when its next class needs nothing the plan doesn't have.
    """
    courses, needs = catalog["courses"], structured_prereqs()
    reasons = {}
    required = {c for r in rules if r["kind"] == "required" for c in r["courses"]}
    started = set(known)  # Finished classes, and each class picked because it came next.

    def usable(c):
        have = known | reasons.keys()
        return not (any(c in group and (group - {c}) & have for group in OVERLAPS) or
                    c in reasons or c not in known and choices.worthless(c, have))

    def unreachable(c):
        """True when every way to this class needs one that would earn no credit now."""
        return minors._Needs(courses, needs, grades or {}, known, finished=known).before(prereqs.latest(c) or needs.get(c) or courses[c].get("prereq")) is None

    def reachable(c):
        """False when a list has one class the student can go straight to and this one needs something else first."""
        have = known | reasons.keys() | required
        def ready(d):
            return d in known or (minors._Needs(courses, needs, grades or {}, have)
                                  .before(needs.get(d) or courses[d].get("prereq")) or (1,))[0] == ()
        return ready(c) or not started - known  # Only matters once the student is in another series.

    def upcoming(rule):
        """Classes that come right after one the student started, in the catalog's order."""
        return others(rule, [c for c in rule.get("pool", ()) if choices.follows(c, started)])

    def others(rule, pool=None):
        """The catalog's other classes for a rule, when everything they need first is already in the plan."""
        have = known | reasons.keys() | required
        for c in rule.get("pool", ()) if pool is None else pool:
            if (c in have or c in skipped or offerings.unlisted(courses, c) or not usable(c) or c in rule["lab"]
                    or any(c in g and have & set(g) for g in rule["one"])):
                continue
            before = minors._Needs(courses, needs, {}, have).before(needs.get(c) or courses[c].get("prereq"))
            if before == ((), False):
                yield c

    for rule in rules:
        if rule["kind"] in {"units", "review"}:
            continue
        pool = rule["courses"]
        amount = rule.get("amount")  # Units, for a list the catalog counts that way. Classes, for the others.
        needed = amount or (1 if rule["kind"] == "any" else rule.get("target", len(pool)))

        def size(c):
            return courses[c]["units"] if amount and c in courses else 1
        if follow and "pool" in rule:
            for c in pool:  # Finished, in progress or kept: these fill the rule first.
                if c in known and needed > 0 and usable(c):
                    reasons[c] = rule["label"]
                    needed -= size(c)
            while needed > 0:
                c = next(upcoming(rule), None)
                if not c:
                    break
                reasons[c] = rule["label"]
                started.add(c)
                needed -= size(c)
        candidates = sorted(pool, key=lambda c: (
            c not in known, c in skipped, rule["kind"] == "any" and not reachable(c), -overlap[c] if strategy == "shared" and major not in LETTERS else 0,
            c not in catalog["courses"], pool.index(c)))
        for c in candidates:
            if needed <= 0:
                break
            if rule["kind"] != "required" and (not usable(c) or c not in known and unreachable(c)):
                continue
            if rule["kind"] == "required" and c not in known and _repeats(c, known):
                reasons[c] = rule["label"]
                needed -= size(c)
                continue
            if any(c in group and (group - {c}) & (known | reasons.keys()) for group in OVERLAPS):
                continue
            if c not in known and (c == "CHE 002A" and {"CHE 004A", "CHE 004B"} & known):
                continue
            reasons[c] = rule["label"]
            needed -= size(c)
        while needed > 0 and (c := next(others(rule), None)):  # The suggested classes ran out.
            reasons[c] = rule["label"]
            needed -= size(c)
        if needed > 0 and not _no_credit(rule, known):
            return {}, "Confirm credit exclusions or an alternative for " + rule["label"] + "."
    adds = major in CHANGE and "accept" in PROGRAMS[major] and "confirm" in PROGRAMS[major]  # The step after this one adds what's missing.
    # A required class that would earn nothing now is left out, unless a class in the plan can't be reached without it.
    for c in [c for r in rules if r["kind"] == "required" for c in r["courses"] if c in reasons and c not in known]:
        if _repeats(c, known):
            finder = minors._Needs(courses, needs, grades or {}, (known | reasons.keys()) - {c}, finished=known)
            later = [d for d in reasons if d not in known and c in prereqs.refs(needs.get(d) or courses[d].get("prereq"))]
            ways = [finder.before(needs.get(d) or courses[d].get("prereq")) for d in later]
            if all(way is not None and (adds or not way[0]) for way in ways):
                del reasons[c]
            elif any(c in group and known & (group - {c}) for group in OVERLAPS):
                return {}, f"Confirm credit exclusions or an alternative for {reasons[c]}."
    if adds:
        # Classes a pick needs first that the major doesn't ask for by name.
        for c in [c for c in reasons if c not in known]:
            first = minors._Needs(courses, needs, grades or {}, known | reasons.keys() | {PLACED}, {"CHE 004A"}, known).before(
                prereqs.latest(c) or needs.get(c) or courses[c].get("prereq"))
            for d in (first or ((),))[0]:
                if d not in known and usable(d):
                    reasons[d] = f"Preparation for {c}"
    if "PHY 009C" in reasons and "MAT 021D" not in reasons:
        reasons["MAT 021D"] = "Preparation for PHY 009C"
    if "EEC 100" in reasons and "EEC 100" not in known:
        reasons["EEC 010"] = "Standard preparation for EEC 100. Check consent or a substitution."
    if major in STATS and ("ECN 116" in reasons or "ECN 132" in reasons or "ECN 140" in reasons):
        for c in ("ECN 001A", "ECN 001B", "ECN 100A", "ECN 100B"):
            reasons.setdefault(c, "Preparation for economics domain electives")
    if major == DS:
        if "MAT 168" in reasons and "MAT 168" not in known and not ({"MAT 067", "MAT 108V"} & (known | reasons.keys())):
            reasons["MAT 108"] = "Preparation for MAT 168"
        if "STA 035A" not in known and {"STA 032", "STA 100"} & known:
            return {}, "STA 035A has a credit exclusion with STA 032 or STA 100. Confirm the approved substitution with Statistics."
        if "ECS 036B" in known and "ECS 036C" in reasons and "ECS 036C" not in known:
            reasons.pop("ECS 017", None)
            reasons["ECS 020"] = "Discrete mathematics and preparation for ECS 036C"
    return reasons, None


def _ready(expr, grades, earlier, current, beside=()):
    """Do not use a review-only OR branch to evade a known course dependency."""
    if not expr or "review" in expr:
        return True
    if "course" in expr:
        state, _ = _check(expr, grades, earlier, current, set(), beside)
        return state != "missing"
    if "all" in expr:
        return all(_ready(child, grades, earlier, current, beside) for child in expr["all"])
    # An exam-waived branch is None: it counts as already satisfied.
    options = [child for child in expr["any"] if child is None or "review" not in child]
    return not options or any(_ready(child, grades, earlier, current, options) for child in options)


def _by_consent(expr, gone):
    """The review branch ("or consent of instructor") when it's the only one left, else the expression.

    gone(course): True when the class would earn no credit now, like STA 013 after STA 035A.
    """
    def closed(e):
        if e is None or "review" in e:
            return False
        if "course" in e:
            return gone(e["course"])
        if "all" in e:
            return any(closed(child) for child in e["all"])
        return all(closed(child) for child in e["any"] if child is None or "review" not in child)

    if expr and "all" in expr:
        return {**expr, "all": [_by_consent(e, gone) for e in expr["all"]]}
    consent = [e for e in (expr or {}).get("any", ()) if e and "review" in e]
    return consent[0] if consent and len(consent) < len(expr["any"]) and closed(expr) else expr


def _registration(catalog, rows):
    return {t: sum(catalog["courses"][c]["units"] for c in q) for t, q in rows.items()}


def _tally(ledger):
    result = {key: ledger[key] for key in ("earned", "ucd", "transfer", "exam", "inProgress", "planned")}
    result["remaining"] = max(0, 180 - result["earned"] - result["inProgress"] - result["planned"])
    return result


def _complete_goals(catalog, plan, raw, major, reasons, fixed, repeat, first, locked, swaps, minimum, slots, minor=(),
                    cuts=None):
    """Reserve all chosen major and minor courses before assigning scarce GE slots.

    Returns {class: degree units} for the classes that earn less than the catalog lists,
    like ECS 036A after ECS 032A (2 of 4 units). The credit ledger decides, so the
    electives fill the real gap to 180 units. `cuts` holds classes an earlier schedule of
    the same plan showed to earn even less.
    """
    records = {h["course"]: h for h in plan["history"]}
    base = plan["_earnedUnits"] + plan["_progressUnits"]
    prior = set(records) - set(repeat)
    core = [c for c in reasons if c not in minor]
    needs, cuts = structured_prereqs(), cuts or {}

    def in_order(ids):
        """Each class after the planned classes it needs. Credit depends on order: a locked
        ECS 036A earns full credit before ECS 032B, but none after it."""
        when = {c: t for t, q in locked.items() for c in q}
        rows = {t: list(q) for t, q in locked.items()}

        def place(c, trail=()):
            if c not in when and c not in trail:
                refs = prereqs.refs(needs.get(c) or catalog["courses"][c].get("prereq"))
                after = [place(d, (*trail, c)) for d in refs if d in when or d in ids]
                when[c] = max([first, *after], key=term_rank)
                rows.setdefault(when[c], []).append(c)
            return when.get(c, first)

        for c in ids:
            place(c)
        return rows

    def preview():
        q = {t: list(ids) for t, ids in locked.items()}
        fresh = [c for c in reasons if c not in prior and c not in fixed]
        q.setdefault(first, []).extend(fresh)
        _, ledger = _normalized(catalog, {**raw, "quarters": in_order(fresh)}, major)
        credit = {e["course"]: min(e["units"], cuts.get(e["course"], e["units"]))
                  for e in ledger["entries"] if e["category"] == "planned"}
        upper = sum(units for c, units in credit.items() if c.split()[-1].startswith("1"))
        for h in plan["history"]:
            if h["course"].split()[-1].startswith("1") and h.get("origin") not in {"exam", "ib"}:
                upper += h.get("earnedUnits", 0) + h.get("inProgressUnits", 0)
        return {**plan, "quarters": q, "_majors": core, "projectedCredit": credit,
                "_plannedUnits": sum(credit.values())}, upper, credit

    def include(rows):
        for item in rows:
            c = item["course"]
            if c in reasons or c in prior or c not in catalog["courses"]:
                continue
            reasons[c] = item["reason"]
            swaps[c] = list(item.get("swaps", []))
            if item.get("ge"):
                slots[c] = list(item["ge"])
            minimum[c] = item.get("minUnitsBefore", 0)
            if item.get("requiresElwr"):
                minimum["elwr:" + c] = 1

    view, _, _ = preview()
    include(breadth.suggestions(catalog, view, major))
    view, upper, credit = preview()
    # Letters & Science and Biological Sciences require at least 64 upper division units, Agriculture 54. The free
    # elective pool consists of upper division classes and can fill both gaps.
    extra = max(0, 180 - base - view["_plannedUnits"], {"letters": 64, "biology": 64, "agriculture": 54}.get(COLLEGE[major], 0) - upper)
    if extra:
        include(breadth.electives(catalog, view, major, extra))
    return {c: units for c, units in credit.items() if units < catalog["courses"][c]["units"]}


def _kinds(rows):
    """{class: "major", "minor" or "ge"}: what each class counts for, the way the plan labels it."""
    found = {}
    for name in ("ge", "minor", "major"):  # The last one wins: a shared class is a major class.
        for row in rows:
            if row["id"].startswith("ge-") if name == "ge" else row["area"] == name:
                found.update(dict.fromkeys(row["counted"], name))
    return found


def _open(check):
    return sum(r["status"] == "remaining" for r in check["requirements"])


def _suggest(catalog, plan, raw, settings, major, series, strategy, overlap, cache, cuts=None, follow=True, by_quarter=False):
    """One plan for a strategy: (route, None), or (None, why not).

    by_quarter: keep each class in a quarter its department lists. Without it, only the lists of a few classes count.
    """
    terms = catalog["terms"]
    start = terms.index(settings["start"])
    active = terms[start:]
    goal = terms.index(settings["graduation"])
    cap, caps = settings["load"], settings.get("caps") or {}  # caps: single quarters with a higher limit.
    limit = settings.get("searchLimit", 2000)
    frozen = set(settings.get("lockedTerms", ()))
    locks = set(settings.get("lockedCourses", ()))
    breaks = set(settings.get("breaks", ()))
    if not settings.get("summers"):
        breaks.update(t for t in terms if t.startswith("Summer") and t not in frozen)
    locked = {t: [c for c in plan["quarters"].get(t, ()) if t in frozen or c in locks] for t in terms}
    fixed = {c for q in locked.values() for c in q}

    def fail(message, status="insufficient_information", search_info=None):
        return None, search_info or dict(status=status, detail=message, visited=0, limit=limit)

    if locks - fixed:
        return fail("Replace or release a locked course that is no longer in the plan.", "infeasible")
    if any(locked[t] for t in terms[:start]):
        return fail("A locked course precedes your start. Move the start earlier or release that lock.", "infeasible")
    history = {h["course"]: h for h in plan["history"]}
    grades = {c: h.get("grade") for c, h in history.items()
              if h["status"] == "completed" and h.get("grade") not in NO_CREDIT}
    progress = {c: "in progress" for c, h in history.items() if h["status"] == "in_progress"}
    # Classes the student wants to keep, in any quarter, and classes they skipped.
    wanted = {c for c in settings.get("keepCourses", ()) if c in catalog["courses"]} - set(grades) - set(progress) - fixed
    skipped = set(raw.get("skipped", ())) - wanted - fixed
    known = set(grades) | set(progress) | fixed | wanted
    rules = _rules(catalog, major, series, [*grades, *progress, *sorted(fixed | wanted)], plan)
    reasons, error = _goals(catalog, rules, known, overlap, strategy, major, skipped, follow, grades)
    following = follow and list(reasons) != list(_goals(catalog, rules, known, overlap, strategy, major, skipped, False, grades)[0])
    if error:
        return fail(error)
    program = _program(major, plan)
    prep = set(program["petition"] + (series if program.get("series") else []))
    if major in LETTERS or major in CHANGE:
        prep = set(_targets(catalog, plan, major, list(reasons)))
        if major == DS and "STA 013" in grades and "STA 035A" not in grades:
            # An expired lottery exception never replaces the degree course.
            candidate = (prep - {"STA 035A"}) | {"STA 013"}
            if (candidate <= grades.keys() and term_rank(settings["start"]) <= term_rank("Spring 2027")
                    and all(grades[c] in POINTS and term_rank(history[c].get("gradePostedTerm") or
                            history[c].get("term")) < term_rank("Spring 2027") for c in candidate)):
                prep = candidate
    dropped = {c: _repeats(c, known) for r in rules if r["kind"] == "required" and r["area"] == "major"
               for c in r["courses"] if c not in reasons and c not in known}
    prep -= dropped.keys()
    core = set(reasons)
    extra, minor_swaps, unfilled = {}, {}, []
    if plan.get("minor") in minors.MINORS:
        listed = {c for r in rules if r["area"] == "major" for c in r["courses"]}
        key = ("minor", *sorted(reasons))
        if key not in cache:
            again = {c for c in minors.too_low(catalog, plan["minor"], grades) if eligibility.retake_allowed(grades[c])} - fixed - progress.keys()
            cache[key] = minors.goals(catalog, plan["minor"], major, [c for c in reasons if c in listed], (known - again) | core,
                                      {c: g for c, g in grades.items() if c not in again}, history, structured_prereqs(), skipped)
        extra, minor_swaps, unfilled = cache[key]
        reasons.update(extra)
    repeats = {c for c in (core | extra.keys() | fixed | wanted) & history.keys()
               if eligibility.retake_allowed(history[c].get("grade")) and history[c].get("origin", "ucd") == "ucd"}
    for c in repeats:
        reasons[c] = f"Retake after {history[c]['grade']}. Earn C- or better. Credit counts once."
    for c in fixed:
        reasons.setdefault(c, "Kept by your lock")
    for c in sorted(wanted):
        reasons.setdefault(c, "Elective you chose to keep")
    blocked_repeat = {c for c in (core | extra.keys()) & history.keys() if c not in known and c not in repeats}
    if blocked_repeat:
        return fail("Confirm missing grades or repeat eligibility for " + ", ".join(sorted(blocked_repeat)) + ".")
    if any(c not in catalog["courses"] for c in reasons):
        return fail("Missing catalog data for a required course. Confirm a substitution with advising.")
    minimum = {**eligibility.STANDING_MINIMUM, "EEC 175A": 90}
    swaps = dict(minor_swaps)
    for rule in rules:
        if rule["kind"] in ("pick", "any"):
            for c in set(rule["pool"] if "pool" in rule else rule["courses"]) & reasons.keys():
                if reasons[c] == rule["label"]:
                    swaps[c] = [d for d in rule.get("suggested", rule["courses"]) if d not in reasons and d not in known]
    cache_key = (tuple(sorted((cuts or {}).items())), *sorted(reasons))
    slots = {}
    if cache_key not in cache:
        credit = _complete_goals(catalog, plan, raw, major, reasons, fixed, repeats,
                                 settings["start"], locked, swaps, minimum, slots, extra, cuts)
        cache[cache_key] = dict(reasons), dict(swaps), dict(minimum), dict(slots), credit
    else:
        base_reasons, swaps, minimum, slots, credit = cache[cache_key]
        reasons = dict(base_reasons)
    for c in reasons:
        if c not in minimum or c in extra:
            minimum[c] = max(minimum.get(c, 0), prereqs.standing(c, settings["graduation"]))
        if c.startswith(("UWP 101", "UWP 102", "UWP 104")):
            minimum[c] = max(minimum.get(c, 0), 90)
    pending = (set(reasons) - set(grades) - set(progress)) | fixed | repeats
    if not pending:
        return fail("The modeled coursework is already recorded. Confirm graduation eligibility with advising.")
    if len(pending) > 160 or len(terms) > 32:
        return fail("The requested number of courses or quarters exceeds the planning horizon.")
    scope = _scope(catalog, {**plan, "quarters": {"goals": list(reasons)}}, rules)
    courses = scope["courses"]
    loads = {c: catalog["courses"][c]["units"] for c in pending}
    deps = {c: set(prereqs.refs(eligibility.expression(c, courses[c], settings["start"]))) & pending for c in pending}
    for _ in range(len(deps)):
        expanded = {c: d.union(*(deps[x] for x in d)) for c, d in deps.items()}
        if expanded == deps:
            break
        deps = expanded
    unlocks = Counter(x for d in deps.values() for x in d)
    urgent = set().union(*(deps[c] for c in fixed))
    opening = plan["_earnedUnits"] + plan["_progressUnits"]
    grade_terms = {c: term_rank(h.get("gradePostedTerm") or h.get("term")) for c, h in history.items()}
    expressions = {}
    prereq_approvals = {(a["course"], a.get("term")) for a in plan.get("approvals", []) if a["kind"] == "equivalency"}
    allowed = {}
    for t in active:
        now = term_rank(t)
        graded = {c: g for c, g in grades.items() if grade_terms[c] < now and c not in repeats}
        for c, h in plan.get("prerequisiteOnly", {}).items():
            if term_rank(h.get("gradePostedTerm") or h.get("term")) < now:
                graded.setdefault(c, h.get("grade"))
        in_progress = {c: v for c, v in progress.items() if grade_terms[c] < now}
        allowed[t] = (graded, in_progress)

    held = fixed - set(settings.get("movable", ()))  # The student put these in their quarters, so they stay.
    whole = {c for c in pending if offerings.whole(catalog["courses"], c)}
    # Classes taught in some quarters only, and the ones they wait on: a missed quarter costs a year.
    seasonal = {c for c in whole if offerings.quarters(catalog["courses"], c)} if by_quarter else set()
    seasonal = seasonal.union(*(deps[c] for c in seasonal))

    def ready(c, term, earlier, present):
        if c not in held and (by_quarter or c not in whole) and not offerings.fits(catalog["courses"], c, term):
            return False
        cutoff = courses[c].get("unavailableFrom")
        if cutoff and term_rank(term) >= term_rank(cutoff):
            return False
        if c in repeats and grade_terms[c] >= term_rank(term):
            return False
        if minimum.get(c, 0):
            prior_units = opening + sum(credit.get(d, courses[d]["units"]) for d in earlier)
            if prior_units < minimum[c]:
                return False
        if any((c, t) in prereq_approvals for t in (term, None, "")):
            return True
        if c == "CHE 002A" and PLACED not in known:
            return True
        if (c in breadth.LOWER or minimum.get("elwr:" + c)) and "UWP 007" in pending and "UWP 007" not in earlier:
            return False
        if c.startswith("UWP 1") and (breadth.LOWER & pending) and not breadth.LOWER.intersection(earlier):
            return False
        if (c, term) not in expressions:
            expressions[c, term] = _by_consent(eligibility.expression(c, courses[c], term),
                                               lambda d: d not in known and d not in pending and (d == PLACED or bool(_repeats(d, known))))
        expr = expressions[c, term]
        if not expr or "review" in expr:
            return True
        graded, ongoing = allowed[term]
        previous = dict.fromkeys(earlier, "prior quarter")
        previous.update(ongoing)
        waived = plan.get("examPrereqs", {}).get(c, ())
        if waived:
            expr = eligibility._exam(expr, waived)
        return _ready(expr, graded, previous, present)

    def rank(c, t):
        shared = -overlap[c] if strategy == "shared" else 0
        priority = c in prep or c in repeats or c == "UWP 007"
        if strategy == "balanced" and c not in urgent:
            # Interleave writing and breadth with the principal chains.
            priority = c in repeats or c in ("UWP 007", "UWP 001", "UWP 101") or (c not in core and c.startswith(("HIS ", "SPA ")))
        offered = c in catalog.get("available", {}).get(t, ())
        upper = c.split()[-1].startswith("1")
        # A published section is a tie-breaker, never a reason to fill a
        # first-year quarter with unrelated upper-division electives.
        return (c not in urgent, not priority, c not in seasonal, upper, c not in core and c != "UWP 001",
                shared, c != "UWP 001", -unlocks[c], not offered, -loads[c], c)

    crowd = program.get("perQuarter")

    def room(c, chosen):
        """Whether this quarter can take one more class from a subject the department limits."""
        return (not crowd or c.split()[0] != crowd["subject"]
                or sum(d.split()[0] == crowd["subject"] for d in chosen if d != c) < crowd["max"])

    # Grades post after a quarter ends, so the earliest application is the
    # first regular (non-summer, non-break) quarter after the last prep course.
    regular = [k for k, t in enumerate(active) if not t.startswith("Summer") and t not in breaks]

    def apply_after(last):
        return next((k for k in regular if k > last), len(active))

    rows, info = search.schedule(active, loads, cap, ready, fixed=locked, frozen=frozen, breaks=breaks,
                                 priority=prep, rank=rank, limit=limit, apply_after=apply_after, room_for=room,
                                 balance_until=goal-start if strategy == "balanced" else None, caps=caps)
    over = settings.get("over", 0)  # The most units a quarter can go to when the plan would end after the goal.
    last = max((i for i, t in enumerate(active) if (rows or {}).get(t)), default=len(active))
    if over and last > goal - start >= 0:
        # The units the student picked are what they'd like. Find a plan that ends in time, then take back every extra unit it can.
        wants, posted = {t: max(cap, caps.get(t, 0)) for t in active}, catalog.get("available", {})
        late = active[goal - start + 1:]

        def in_time(most):
            found, _ = search.schedule(active, loads, cap, ready, fixed=locked, frozen=frozen, breaks=breaks, priority=prep, rank=rank,
                                       limit=limit, apply_after=apply_after, room_for=room,
                                       balance_until=goal-start if strategy == "balanced" else None,
                                       caps={t: max(most if t not in late else 0, wants[t]) for t in active})
            return found if found and not any(found[t] for t in late) else None

        fast = in_time(over)
        if not fast:
            return fail(f"Even {over} units a quarter doesn't end this plan by {settings['graduation']}.", "infeasible")
        fast = next(filter(None, map(in_time, range(cap + 1, over))), fast)
        rows = search.ease(active, fast, loads, wants, ready, last=goal - start, fixed=locked, closed=frozen | breaks, priority=prep,
                           first_by=max((i for i, t in enumerate(active) if prep.intersection((rows or {}).get(t, ()))), default=None),
                           room_for=room, allowed=lambda c, t: not posted.get(t) or c in posted[t] or c in fast[t])
        caps = {t: sum(loads[c] for c in rows[t]) for t in active if sum(loads[c] for c in rows[t]) > cap}
        info = dict(info, status="best_found", detail="Best route found. It goes over your units in as few places as we could find.")
    if rows is None:
        limited = [c for c in sorted(pending) if c in info["detail"] and offerings.quarters(catalog["courses"], c)]
        if limited:
            info = {**info, "detail": f"{info['detail']} {offerings.said(catalog['courses'], *limited)}"}
        return fail(info["detail"], search_info=info)

    def audited(rows):
        # Normalize the changed schedule as a fresh input to the same credit and
        # prerequisite engines used for manual edits and weekly section checks.
        quarters = {t: rows.get(t, []) for t in terms}
        scheduled, ledger = _normalized(catalog, {**raw, "quarters": quarters}, major)
        scheduled["_majorCodes"] = core
        scheduled["_plannedByTerm"] = ledger["plannedByTerm"]
        scheduled["_gpaAttempts"] = ledger["gpaAttempts"]
        check = _audit(catalog, scheduled, ledger, major, series, {**raw, "quarters": quarters})
        errors = [i for i in check["checks"] if i["status"] == "missing"]
        return quarters, scheduled, ledger, check, errors, _tally(ledger)["remaining"]

    quarters, scheduled, ledger, check, errors, short = audited(rows)
    if extra and not errors:
        # With a minor: put its classes next to major classes and GEs, without finishing any later.
        # Classes in `movable` only held their quarter so the search would change as little as it can.
        posted, movable = catalog.get("available", {}), set(settings.get("movable", ()))
        still = {t: [c for c in q if t in frozen or c not in movable] for t, q in locked.items()}
        mixed = audited(search.mix(active, rows, loads, cap, ready, _kinds(check["requirements"]), fixed=still,
                                   closed=frozen | breaks, priority=prep, room_for=room, caps=caps,
                                   allowed=lambda c, t: not posted.get(t) or c in posted[t]))
        if not mixed[4] and mixed[5] <= short and _open(mixed[3]) <= _open(check):
            quarters, scheduled, ledger, check, errors, short = mixed
    if (errors or short) and not cuts:
        # The quarters the search chose can put a class after related work and cut its
        # credit. Only now is that order known, so try once more with the real credit.
        cuts = {c: units for c, units in scheduled["projectedCredit"].items()
                if units < credit.get(c, catalog["courses"][c]["units"])}
        if cuts:
            route, _ = _suggest(catalog, plan, raw, settings, major, series, strategy, overlap, cache, cuts, follow, by_quarter)
            if route and (errors or route["tally"]["remaining"] < short):
                return route, None
    if errors:
        error = errors[0]
        return fail(f"{error['course']} in {error['term']} needs attention. {error['message']}")
    placed = {c: t for t, q in quarters.items() for c in q}
    if placed.keys() != pending or len(check["checks"]) != len(pending):
        return fail("Confirm repeat, duplicate-credit and equivalency decisions before using this path.")
    messages = [f"We couldn't pick a class for your minor's rule: {label}. Ask the department." for label in unfilled]
    messages += [f"{_covers(c, other)}, so we left it out. Ask the department what counts instead."
                 for c, other in dropped.items()]
    unresolved = [i["course"] for i in check["checks"] if i["status"] == "review"]
    if unresolved:
        messages.append("Check prerequisite, placement or permission evidence for " + ", ".join(unresolved) + ".")
    unknown = [t for t, q in quarters.items() if any(c not in catalog.get("available", {}).get(t, ()) for c in q)]
    if unknown:
        messages.append("Some offerings are unverified. Confirm projected quarters in Schedule Builder, including any summer classes.")
    messages += filter(None, [offerings.note(catalog["courses"], placed)])
    if repeats:
        messages.append("Conditional on a successful repeat with C- or higher in " + ", ".join(sorted(repeats)) + ".")
    if "STA 013" in grades and {"STA 035A", "STA 032"} & pending:
        messages.append("After STA 013, only two additional degree units count for STA 035A or STA 032.")
    messages.extend(check["breadth"]["messages"])
    messages.extend(m for m in ledger["messages"] if m not in messages)
    tally = _tally(ledger)
    outstanding = [r["label"] for r in check["requirements"] if r["status"] == "remaining" and r["id"] not in {"units", "scholarship"}
                   and not r["id"].startswith("gpa-")]
    if outstanding:
        messages.append("Still open in the degree audit: " + ", ".join(outstanding) + ".")
    if tally["remaining"]:
        messages.append(f'{tally["remaining"]:g} additional units are still needed for 180.')
    dates = milestones.estimate(catalog, scheduled, settings, major, prep, quarters, tally, SOURCES,
                                not outstanding, info["status"] != "optimal")
    taken = set(grades) | set(progress)
    for c in placed:
        detail = [reasons[c]]
        came = choices.follows(c, taken)
        if came:
            detail.append(f"Next after {came}")
        if c in prep and major != settings["current"]:
            detail.append("petition preparation")
        taught = offerings.quarters(catalog["courses"], c)
        if taught:
            detail.append(f"listed in {' and '.join(taught)} only")
        if overlap[c] > 1:
            detail.append(f"shared by {overlap[c]} selected majors")
        if c in fixed and not reasons[c].startswith("Kept"):
            detail.append("locked")
        reasons[c] = " · ".join(detail)
    core_term = max((placed[c] for c in core if c in placed), key=term_rank, default=None)
    finish = dates["degree"]["term"]
    if finish and terms.index(finish) > goal:
        messages.append("The projected degree extends past your target. Verify summer sections, adjust your load or release a lock.")
    if not finish:
        info = {**info, "status": "insufficient_information", "detail": dates["degree"]["detail"]}
    # A replacement must fit, be available to the student's earlier record
    # and leave each later dependent with a qualifying prerequisite branch.
    alternatives = {}
    before, prior = {}, set()
    dependents = {}
    for t, q in quarters.items():
        before[t] = set(prior)
        prior.update(q)
        for c in q:
            for prereq in prereqs.refs(eligibility.expression(c, courses[c], t)):
                dependents.setdefault(prereq, set()).add(c)
    used = known | pending
    hours = _registration(catalog, quarters)
    for c, others in swaps.items():
        if c not in placed or c in fixed or c in repeats:
            continue
        t = placed[c]
        valid = []
        for alt in others:
            if alt in used or alt in history or alt in skipped or alt not in catalog["courses"]:
                continue
            other = used - {c}
            if any(alt in group and group.intersection(other) for group in OVERLAPS):
                continue
            candidate = catalog["courses"][alt]
            if (candidate.get("aliases") and other.intersection(candidate["aliases"])) or (
                    hours[t] - loads[c] + candidate["units"] > max(cap, caps.get(t, 0))):
                continue
            courses.setdefault(alt, candidate)
            same = (set(quarters[t]) - {c}) | {alt}
            if not ready(alt, t, before[t], same) or not offerings.fits(catalog["courses"], alt, t) or not room(alt, same):
                continue
            disrupted = False
            for child in dependents.get(c, ()):
                later = placed[child]
                earlier = before[later]
                if c in earlier:
                    earlier = (earlier - {c}) | {alt}
                if not ready(child, later, earlier, same if t == later else quarters[later]):
                    disrupted = True
                    break
            if not disrupted:
                valid.append(alt)
        if valid:
            alternatives[c] = valid
    label, summary = STRATEGIES[strategy]
    first = [c for t in terms for c in quarters[t] if c in prep]
    return dict(id=major+"-"+strategy, major=major, following=following, label=label, summary=summary, quarters=quarters,
                prep=first, plannedUnits=sum(hours.values()),
                kept=sorted(c for c in fixed if c not in core and c not in prep),
                units=hours, over={t: n for t, n in hours.items() if over and n > max(cap, (settings.get("caps") or {}).get(t, 0))},
                reasons={c: reasons[c] for c in sorted(pending)}, swaps=alternatives,
                slots={c: slots[c] for c in sorted(slots) if c in placed and c not in fixed},
                milestones=dates, search=info, tally=tally, coreTerm=core_term, checks=check["checks"],
                petitionTerm="Already in major" if major == settings["current"] else dates["prep"]["term"],
                finishTerm=finish, meetsTarget=None if not finish else terms.index(finish) <= goal,
                messages=list(dict.fromkeys(messages)), shared=sum(overlap[c] > 1 for c in pending)), None


def plan_dates(catalog, plan, major, settings):
    """When the classes planned right now let the student apply to `major` and graduate.

    Returns {dates, needed, chain}: the milestones, the prep classes that aren't done or planned,
    and the prep classes that hold the date back, first to last.
    """
    current = settings["current"]
    raw = {**plan, "currentMajor": current, "tracks": settings.get("tracks", {})}
    normalized, ledger = _normalized(catalog, raw, major)
    series = _series(normalized, current)
    evaluation = _audit(catalog, normalized, ledger, major, series, raw)
    ledger, blocked = evaluation["ledger"], set(evaluation["excludedCourses"])
    plan, _ = _distinct(normalized, catalog["terms"], catalog["courses"])
    plan["quarters"] = {t: [c for c in q if c not in blocked] for t, q in plan["quarters"].items()}
    petition = _petition(catalog, plan, major, current, evaluation["requirements"], series, settings["start"])
    prep = next((r for r in petition if r["id"] == "prep"), None)
    if prep is None:
        return dict(dates=milestones.unknown(SOURCES["registrar"], "", major == current), needed=[], chain=[])
    codes = {c for r in evaluation["requirements"] if r["area"] == "major" for c in r["counted"]}
    plan.update(_majorCodes=codes, _plannedByTerm=ledger["plannedByTerm"], _gpaAttempts=ledger["gpaAttempts"])
    ready = not any(r["status"] == "remaining" and r["id"] not in {"units", "scholarship"}
                    and not r["id"].startswith("gpa-") for r in evaluation["requirements"])
    dates = milestones.estimate(catalog, plan, settings, major, set(prep["counted"] + prep["remaining"]),
                                plan["quarters"], _tally(ledger), SOURCES, ready)
    return dict(dates=dates, needed=prep["remaining"], chain=held_by(catalog, prep["counted"], plan["quarters"]))


def held_by(catalog, prep, quarters):
    """The prep classes that decide when a student can apply: the last one, and the ones it waits on.

    [{course, term, only}], first to last. only: the one season this app plans the class in, or None.
    """
    when = {c: t for t, q in quarters.items() for c in q if c in prep}
    if not when:
        return []
    needs = structured_prereqs()

    def refs(c):
        return list(prereqs.refs(needs.get(c) or catalog["courses"][c].get("prereq")))

    last = max(when.values(), key=term_rank)
    # Among the classes in the last quarter, one with a season or a class before it says the most.
    code = max((c for c in when if when[c] == last),
               key=lambda c: (bool(offerings.only(catalog["courses"], c)), any(d in when for d in refs(c)), c))
    chain = []
    while code:
        chain.append(dict(course=code, term=when[code], only=offerings.only(catalog["courses"], code)))
        before = [d for d in refs(code) if d in when and term_rank(when[d]) < term_rank(when[code])]
        code = max(before, key=lambda c: (term_rank(when[c]), c), default=None)
    return chain[::-1]


LATER = 10 ** 6  # "not known": sorts last and, unlike infinity, survives JSON


def _date(milestone):
    """Sort value for a milestone: done first, unknown last."""
    if not milestone or milestone["status"] == "completed":
        return -1 if milestone else LATER
    return term_rank(milestone["term"]) if milestone["term"] else LATER


def speed(route):
    """Fastest first: apply soonest, then graduate soonest, then fewest units, then fewest wasted courses."""
    dates = route["milestones"]
    return _date(dates["apply"]), _date(dates["degree"]), route["plannedUnits"], len(route["kept"])


def _delay(catalog, settings, finish):
    """Quarters past (+) or before (-) the graduation goal, skipping summers unless they're planned."""
    if not finish:
        return None
    counted = [t for t in catalog["terms"] if settings.get("summers") or not t.startswith("Summer")
               or t == finish]
    goal = settings["graduation"]
    if goal not in counted or finish not in counted:
        return None
    return counted.index(finish) - counted.index(goal)


def _fastest(catalog, settings, comparison, route, taken, ge_codes, matches, prep_left):
    """The answer to "how fast can I switch?" in one plain paragraph, plus what carries over."""
    dates = comparison["milestones"]
    finish = (dates.get("degree") or {}).get("term")
    delay = _delay(catalog, settings, finish)
    apply = dates.get("apply") or {}
    needed = list(dict.fromkeys(prep_left + (route["prep"] if route else [])))
    if comparison["current"]:
        parts = ["You're already in this major."]
    elif apply.get("term"):
        parts = [f"Earliest you can apply: {apply['term']}."]
    else:
        parts = ["Earliest you can apply: not known yet. Ask an advisor."]
    if not comparison["current"]:
        parts.append("Courses needed first: " + ", ".join(needed) + "." if needed
                     else "Prep courses: all done.")
    if finish:
        sign = "+" if delay is None or delay >= 0 else "\u2212"
        amount = abs(delay or 0)
        parts.append(f"Graduation: {finish} ({sign}{amount} quarter{'' if amount == 1 else 's'}).")
    else:
        parts.append("Graduation: not projected yet.")
    counts = [c for c in taken if c in matches]
    wont = [dict(course=c, ge=c in ge_codes) for c in taken if c not in matches]
    return dict(text=" ".join(parts), apply=apply.get("term"), applyStatus=apply.get("status"),
                needed=needed, finish=finish, delay=delay, goal=settings["graduation"],
                counts=counts, wont=wont, route=route["id"] if route else None,
                plannedUnits=route["plannedUnits"] if route else None,
                proven=bool(route) and route["search"]["status"] == "optimal",
                limited=bool(route) and "limit" in route["search"].get("detail", "").lower())


def generate(catalog, plan, settings):
    """Compare the applied plan against every requested major without mutating it."""
    result = {"comparisons": [], "routes": [], "messages": []}
    if settings["year"] != RULES["year"]:
        result["messages"].append("This year has no verified route rules. Choose " + RULES["year"] + ".")
        return result
    current = settings["current"]
    raw = {**plan, "currentMajor": current, "tracks": settings.get("tracks", plan.get("tracks", {}))}
    majors = list(dict.fromkeys([current, *settings["targets"]]))
    kept = {t: [c for c in q if t in settings.get("lockedTerms", ()) or c in settings.get("lockedCourses", ())]
            for t, q in plan["quarters"].items()}
    # The student put these in their quarters, so they stay.
    held = {c for q in kept.values() for c in q} - set(settings.get("movable", ()))
    dated = [h["course"] for h in raw["history"] if term_rank(h.get("term")) >= term_rank(settings["start"])]
    overlap = Counter()
    records = {}
    for major in majors:
        normalized, ledger = _normalized(catalog, raw, major)
        series = SERIES_36 if settings.get("ask36") else _series({**normalized, "quarters": kept}, current)
        records[major] = (normalized, ledger, series)
        if major in PROGRAMS:
            rules = _rules(catalog, major, series, plan=normalized)
            overlap.update({c for rule in rules if rule["area"] == "major" for c in rule["courses"]})
    for major in majors:
        if settings.get("only") and major not in settings["only"]:
            continue
        normalized, ledger, series = records[major]
        distinct, conflicts = _distinct(normalized, catalog["terms"], catalog["courses"])
        _, fixed_conflicts = _distinct({**normalized, "quarters": kept}, catalog["terms"], catalog["courses"])
        _, raw_conflicts = _distinct({**raw, "quarters": kept}, catalog["terms"], catalog["courses"])
        fixed_conflicts = fixed_conflicts or raw_conflicts
        supported = major in PROGRAMS
        entry = catalog.get("majors", {}).get(major, {})
        program = _program(major, normalized)
        label = program["label"] if supported else (entry.get("title", major) + " " + entry.get("degree", "")).strip()
        applied_series = _series(normalized, current)
        evaluation = _audit(catalog, normalized, ledger, major, applied_series, raw)
        ledger = evaluation["ledger"]
        blocked = set(evaluation["excludedCourses"])
        if blocked:
            distinct["quarters"] = {t: [c for c in q if c not in blocked] for t, q in distinct["quarters"].items()}
        degree = evaluation["requirements"]
        petition = _petition(catalog, distinct, major, current, degree, applied_series, settings["start"])
        matches = {c for row in degree if row["area"] == "major" for c in row["counted"]}
        carry = [h["course"] for h in distinct["history"] if h["course"] in matches
                 and h["status"] == "completed" and h.get("grade") not in NO_CREDIT]
        messages = list(conflicts)
        if entry.get("admissionNote"):
            messages.append(entry["admissionNote"])
        messages.extend(i["message"] for i in evaluation["issues"] if i["term"] == "History" and i["message"] not in messages)
        supported_source = program["source"] if supported else entry.get("source", SOURCES["catalog"])
        comparison = dict(id=major, label=label, current=major == current, supported=supported, degree=degree,
                          petition=petition, carry=carry, messages=messages, tally=_tally(ledger))
        result["comparisons"].append(comparison)
        errors, cache, local = [], {}, []

        def failure(reason, status="insufficient_information"):
            errors.append(dict(detail=reason, status=status, visited=0, limit=settings.get("searchLimit", 2000)))

        if not supported:
            failure("Catalog matches need advisor review. No verified automatic path is available for this major.")
        elif dated:
            failure("Choose a start after your dated coursework or correct the recorded terms for " + ", ".join(dated) + ".")
        elif fixed_conflicts:
            failure("Resolve overlapping credit in your history or unlock conflicting courses before regenerating routes.")
        else:
            def attempt(strategy, goals, by_quarter):
                tries = catalog, normalized, raw, goals, major, series, strategy, overlap, cache, None
                route, error = _suggest(*tries, True, by_quarter)
                if error or route["following"]:
                    # Going on with a series never makes the switch or graduation later.
                    other, _ = _suggest(*tries, False, by_quarter)
                    if other and (not route or speed(other)[:2] < speed(route)[:2]):
                        route, error = other, None
                return route, error

            def every(goals):
                """[a plan for each style], without repeats, and why the others didn't work."""
                seen, made, wrong = set(), [], []
                for strategy in STRATEGIES:
                    if strategy == "shared" and not any(n > 1 for n in overlap.values()):
                        continue
                    route, error = attempt(strategy, goals, False)
                    # A plan that fits the departments' quarters anyway stays as it is. Otherwise it's made again around them.
                    if route and any(not offerings.fits(catalog["courses"], c, t) and c not in held
                                     for t, q in route["quarters"].items() for c in q):
                        route, error = attempt(strategy, goals, True)
                    if error:
                        wrong.append(error)
                        continue
                    key = tuple(tuple(sorted(ids)) for ids in route["quarters"].values())
                    if key not in seen:
                        made.append(route)
                        seen.add(key)
                return made, wrong

            local, errors = every(settings)
            if settings.get("upTo") and not any(r["meetsTarget"] for r in local):
                # The units a quarter are what the student would like. When no plan is on time that way, a quarter can take more.
                more = [r for r in every(dict(settings, over=settings["upTo"]))[0] if r["meetsTarget"]]
                local = more or local
        taken = list(dict.fromkeys(h["course"] for h in distinct["history"] if h["status"] == "in_progress"
                                   or h["status"] == "completed" and h.get("grade") not in NO_CREDIT))
        ge_codes = {c for row in degree if row["area"] == "ge" for c in row["counted"]}
        prep_row = petition[0] if petition and petition[0]["id"] == "prep" else None
        in_progress = {h["course"] for h in distinct["history"] if h["status"] == "in_progress"}
        prep_left = [c for c in (prep_row or {}).get("counted", []) if c in in_progress]
        if local:
            # Fastest first. Python's sort is stable, so ties keep the strategy order.
            local.sort(key=speed)
            best = local[0]
            best["fastest"] = True
            comparison.update(milestones=best["milestones"], search=best["search"], recommended=best["id"])
            comparison["fastest"] = _fastest(catalog, settings, comparison, best, taken, ge_codes, matches, prep_left)
            comparison["speed"] = speed(best)
            result["routes"].extend(local)
        else:
            details = list(dict.fromkeys(e["detail"] for e in errors))
            messages.extend(details)
            result["messages"].append(label + " · " + " ".join(details))
            comparison["search"] = next((e for e in errors if e["status"] == "insufficient_information"), errors[0])
            dates = milestones.unknown(supported_source, details[0], major == current)
            # A full degree may not fit any placement even when petition
            # preparation is already complete and the student can file.
            if supported and major != current and petition[0]["status"] == "completed":
                distinct.update(_majorCodes=matches, _plannedByTerm=ledger["plannedByTerm"])
                existing = milestones.estimate(catalog, distinct, settings, major, set(petition[0]["counted"]),
                                               distinct["quarters"], _tally(ledger), SOURCES, False)
                for key in ("prep", "apply", "decision"):
                    dates[key] = existing[key]
            comparison["milestones"] = dates
            comparison["fastest"] = _fastest(catalog, settings, comparison, None, taken, ge_codes, matches,
                                             (prep_row or {}).get("remaining", []))
    # The current major stays first. Compared majors go fastest first; majors
    # without a modeled route go last.
    head, rest = result["comparisons"][:1], result["comparisons"][1:]
    rest.sort(key=lambda c: c.get("speed") or (LATER,) * 4)
    result["comparisons"] = head + rest
    return result
