"""The four-year view of a plan, and a plain answer to "will I finish on time?".

Both apps draw the same grid from `view()`: one row per school year, Fall,
Winter and Spring across (Summer only when the student takes summer classes),
from the first fall on record through the graduation goal, at least four
years. Each quarter carries its registration units and a running degree-unit
total toward 180. Credit with no quarter (AP, IB, transfer, older classes)
counts before the first quarter.

Offerings: the data only knows posted sections. A quarter with no posted
sections is "not posted yet"; a class missing from a quarter that has posted
sections is marked, because it may not run then. The plan never assumes an
offering pattern no one states: `backend/offerings.py` holds the quarters a
department lists its classes in.

GE slots: a generated plan holds a place for each GE area with a real class
(so units and areas add up), and the apps show it as "pick a GE" until the
student chooses. See backend/breadth.py `suggestions` and routes `slots`.
"""
from __future__ import annotations

from . import eligibility, offerings
from .degree import term_rank

DEGREE_UNITS = 180
FULL_TIME = 12
LOADS = range(12, 18)
SEASONS = ("Fall", "Winter", "Spring", "Summer")
ADVISOR = "This is a projection from the 2026–27 catalog. Confirm your plan with an advisor."


def _school_year(term):
    season, year = term.split()
    return int(year) - (season != "Fall")


def _term(season, school_year):
    return f"{season} {school_year + (season != 'Fall')}"


def _plural(n, word):
    return f"{n:g} {word}{'' if n == 1 else 's'}"


def regular_terms(settings, first, last):
    """Quarters a plan may use from `first` through `last`: no summers unless
    the student allows them, and no planned breaks."""
    breaks = set(settings.get("breaks") or ())
    out = []
    for year in range(_school_year(first), _school_year(last) + 1):
        for season in SEASONS:
            term = _term(season, year)
            if not term_rank(first) <= term_rank(term) <= term_rank(last) or term in breaks:
                continue
            if season == "Summer" and not settings.get("summers"):
                continue
            out.append(term)
    return out


def planned_terms(plan, start):
    return sorted((t for t, q in plan.get("quarters", {}).items() if q and term_rank(t) >= term_rank(start)),
                  key=term_rank)


def grid(plan, settings, years=4):
    """The school years and seasons to draw. Past quarters come from history."""
    start, goal = settings["start"], settings["graduation"]
    taken = [h["term"] for h in plan.get("history", []) if h.get("term")]
    planned = planned_terms(plan, start)
    first = min([start, *taken, *planned], key=term_rank)
    last = max([goal, start, *planned], key=term_rank)
    begin = _school_year(first)
    end = max(_school_year(last), begin + years - 1)
    used = set(taken) | set(planned)
    summers = bool(settings.get("summers")) or any(t.startswith("Summer") for t in used)
    seasons = [s for s in SEASONS if s != "Summer" or summers]
    rows = []
    for year in range(begin, end + 1):
        rows.append(dict(label=f"{year}–{str(year + 1)[-2:]}", number=year - begin + 1,
                         terms=[_term(s, year) for s in seasons]))
    return rows, seasons


def running(evaluation, terms):
    """Units each quarter adds toward 180, and the total so far.

    Returns (before, rows). `before` is credit with no quarter in the grid:
    AP and other exams, transfer work and undated classes.
    """
    ledger = evaluation["ledger"]
    dated = {}
    for entry in ledger["entries"]:
        if (entry.get("category") in ("ucd", "inProgress") and entry.get("status") in ("earned", "in_progress")
                and entry.get("term") in terms):
            dated[entry["term"]] = dated.get(entry["term"], 0) + entry.get("units", 0)
    before = ledger["earned"] + ledger["inProgress"] - sum(dated.values())
    total, rows = before, {}
    for term in terms:
        units = dated.get(term, 0) + ledger["plannedByTerm"].get(term, 0)
        total += units
        rows[term] = dict(units=units, total=total)
    return before, rows


def offering(catalog, code, term):
    """posted: a section is posted. missing: sections are posted for that
    quarter, but not this class. unposted: nothing is posted yet."""
    posted = catalog.get("available", {}).get(term)
    if not posted:
        return "unposted"
    return "posted" if code in posted else "missing"


def chain(catalog, quarters):
    """The longest run of planned classes where each needs the one before it.

    Only links the plan itself shows count: a class and a prerequisite the
    catalog names for it, planned in an earlier quarter.
    """
    placed = {c: t for t, q in quarters.items() for c in q}
    memo = {}

    def longest(code):
        if code in memo:
            return memo[code]
        memo[code] = [code]
        term = placed[code]
        course = catalog["courses"].get(code)
        best = []
        if course:
            for ref in set(_refs(eligibility.expression(code, course, term))):
                if ref in placed and term_rank(placed[ref]) < term_rank(term):
                    run = longest(ref)
                    if len(run) > len(best):
                        best = run
        memo[code] = best + [code]
        return memo[code]

    return max((longest(c) for c in sorted(placed)), key=len, default=[])


def _refs(expr):
    if isinstance(expr, dict):
        if "course" in expr:
            yield expr["course"]
        for child in expr.get("any", expr.get("all", [])):
            yield from _refs(child)


def limits(catalog, plan, settings, evaluation):
    """Why the goal can't be met, when arithmetic or prerequisites rule it out."""
    start, goal, load = settings["start"], settings["graduation"], settings["load"]
    if term_rank(goal) < term_rank(start):
        return [f"Your graduation goal, {goal}, is before your next quarter, {start}. Pick a later goal."]
    ledger = evaluation["ledger"]
    left = regular_terms(settings, start, goal)
    need = max(0, DEGREE_UNITS - ledger["earned"] - ledger["inProgress"])
    caps, courses = settings.get("caps") or {}, catalog["courses"]
    room = sum(max(load, caps.get(t, 0), sum(courses[c]["units"] for c in plan.get("quarters", {}).get(t, ()) if c in courses)) for t in left)
    out = []
    if need > room:
        out.append(f"You still need {need:g} units, but {_plural(len(left), 'quarter')} at up to {load} "
                   f"units hold only {room:g}. Take more units a quarter, add summer classes or pick a later goal.")
    quarters = {t: q for t, q in plan.get("quarters", {}).items() if q and term_rank(t) >= term_rank(start)}
    run = chain(catalog, quarters)
    if len(run) > len(left):
        out.append(f"Prerequisites put {' → '.join(run)} one after another. That takes "
                   f"{_plural(len(run), 'quarter')}, and only {len(left)} are left through {goal}.")
    return out


def seasonal_wait(catalog, plan, settings):
    """The classes whose listed quarters set when the plan ends, first to last. [] when something else does.

    It starts at the last quarter and follows each class back to the one it waits on. That chain sets the finish
    only when each class is in the first listed quarter it could be in, and the first one can't start sooner.
    """
    courses, start = catalog["courses"], settings["start"]
    terms = planned_terms(plan, start)
    if not terms:
        return []
    placed = {c: t for t in terms for c in plan["quarters"][t] if c in courses}
    settings = {**settings, "summers": settings.get("summers") or any(t.startswith("Summer") for t in terms)}

    def back(code):
        """(the chain that ends with this class, whether its quarters made it wait), or None when it could be sooner."""
        term = placed[code]
        first = [c for c in dict.fromkeys(_refs(eligibility.expression(code, courses[code], term)))
                 if c in placed and term_rank(placed[c]) < term_rank(term)]
        after = max((placed[c] for c in first), key=term_rank, default=None)
        between = [t for t in regular_terms(settings, start, term) if t != term and (not after or term_rank(t) > term_rank(after))]
        if any(offerings.fits(courses, code, t) for t in between):
            return None
        chains = [back(c) for c in first if placed[c] == after] if after else [([], False)]
        chain = max((c for c in chains if c), key=lambda c: c[1], default=None)
        return chain and ([*chain[0], code], chain[1] or bool(between))

    found = [back(c) for c in plan["quarters"][terms[-1]] if c in courses]
    chain = next((c[0] for c in found if c and c[1]), [])
    return [c for c in chain if offerings.quarters(courses, c)]


def outlook(catalog, plan, settings, evaluation):
    """On track, or "Not on time" with the reasons, plus notes that don't change the date."""
    start, goal, load = settings["start"], settings["graduation"], settings["load"]
    terms = planned_terms(plan, start)
    last = terms[-1] if terms else None
    ledger = evaluation["ledger"]
    units_left = max(0, ledger.get("remaining", 0))
    total = ledger["earned"] + ledger["inProgress"] + ledger["planned"]
    missing = [r["label"] for r in evaluation["requirements"]
               if r["status"] == "remaining" and r["id"] != "units"]
    problems = [c for c in evaluation["checks"] if c["status"] == "missing"]
    reasons = []
    if last and term_rank(last) > term_rank(goal):
        summers = settings.get("summers") or any(t.startswith("Summer") for t in terms)
        late = len(regular_terms({**settings, "summers": summers, "breaks": []}, goal, last)) - 1
        reasons.append(f"Your plan ends in {last}, {_plural(late, 'quarter')} after your {goal} goal.")
    if units_left:
        reasons.append(f"You're {units_left:g} units short of 180.")
    if missing:
        shown = ", ".join(missing[:5]) + (f" and {len(missing) - 5} more" if len(missing) > 5 else "")
        reasons.append(f"Still missing: {shown}.")
    for row in problems[:3]:
        reasons.append(f"{row['course']} in {row['term']} comes before a class it needs.")
    if len(problems) > 3:
        reasons.append(f"{len(problems) - 3} more classes come before a class they need.")
    reasons += [r for r in limits(catalog, plan, settings, evaluation) if r not in reasons]
    waits = seasonal_wait(catalog, plan, settings) if last and term_rank(last) > term_rank(goal) else []
    if waits:
        reasons.append(f"{offerings.said(catalog['courses'], *waits)} In this order, the plan can't end sooner.")
    if (last and term_rank(last) > term_rank(goal) and load % 4 and
            not any(r.startswith(("You still need", "Prerequisites put")) for r in reasons)):
        units = [catalog["courses"][c]["units"] for t in terms for c in plan["quarters"][t] if c in catalog["courses"]]
        if units and sum(u == 4 for u in units) * 2 >= len(units):
            more = load // 4 * 4 + 4
            reasons.append(f"Most classes are 4 units, so a {load}-unit limit often fits only {load // 4 * 4}."
                           + (f" Try {more} units a quarter." if more in LOADS else ""))
    notes, over = [], []  # over: quarters with more units than the student would like.
    for term in terms:
        units = sum(catalog["courses"][c]["units"] for c in plan["quarters"][term] if c in catalog["courses"])
        if units > max(load, (settings.get("caps") or {}).get(term, 0)):
            over.append((term, units))
        elif units > load:
            notes.append(f"{term} has {units:g} units, more than the {load} you'd like. You picked that to graduate on time.")
        elif units < FULL_TIME and not term.startswith("Summer"):
            notes.append(f"{term} has {units:g} units. Full time is {FULL_TIME} or more. "
                         "Add a class, or check with an advisor if you plan a lighter quarter.")
    if over:
        said = [f"{t} has {n:g} units" if not i else f"{t} has {n:g}" for i, (t, n) in enumerate(over)]
        said = " and ".join(filter(None, [", ".join(said[:-1]), said[-1]]))
        notes.insert(0, f"{said}, more than the {load} you'd like. Going over can help you graduate on time.")
    unsure = sorted({c for t in terms for c in plan["quarters"][t] if offering(catalog, c, t) == "missing"})
    if unsure:
        notes.append(f"Not in the posted sections for the quarter you picked: {', '.join(unsure)}. "
                     "Check Schedule Builder.")
    notes += offerings.misplaced(catalog["courses"], plan, terms)
    assumed = offerings.note(catalog["courses"], [c for t in terms for c in plan["quarters"][t] if c in catalog["courses"]])
    if assumed:
        notes.append(assumed)
    on_time = bool(terms) and not reasons
    if not terms and not reasons:
        title, reasons = "No plan yet.", ["Make a plan to see when you finish."]
    elif on_time:
        title = f"On track: you finish in {last} with {total:g} units."
    else:
        title = "Not on time. Here's why:"
    return dict(onTime=on_time, title=title, reasons=reasons, notes=notes, finish=last, goal=goal,
                units=total, note=ADVISOR)


def view(catalog, plan, settings, evaluation):
    """Everything both apps need to draw the four-year grid and its banner."""
    rows, seasons = grid(plan, settings)
    terms = [t for row in rows for t in row["terms"]]
    before, totals = running(evaluation, terms)
    start = settings["start"]
    offerings = {t: {c: offering(catalog, c, t) for c in plan.get("quarters", {}).get(t, ())}
                 for t in terms if term_rank(t) >= term_rank(start)}
    return dict(years=rows, seasons=seasons, before=before, running=totals, offerings=offerings,
                posted=sorted(t for t, rows in catalog.get("available", {}).items() if rows),
                outlook=outlook(catalog, plan, settings, evaluation), loads=list(LOADS))
