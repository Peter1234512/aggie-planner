"""Ways to finish by the graduation goal: move the classes planned after it into earlier quarters.

`moves` looks for the fewest extra units. A class goes into an earlier quarter where it's taught, where the student
has what it needs first, and where the quarter stays within MOST units. A class it waits on can move up too. Classes only
ever move earlier, so nothing else in the plan starts later. Each answer has passed the same check as the "Not on time"
message (backend/fouryear.py), so using one really ends the plan on time.

How many units a quarter can hold comes from the General Catalog's Registration Pass Times page, read December 24, 2026:
17 units in Pass One, 19 in Pass Two and 28.5 in Schedule Adjustment. MOST is this app's own, lower choice.
"""
from __future__ import annotations

import heapq
from itertools import count

from . import eligibility, fouryear, offerings, prereqs, routes
from .degree import term_rank
from .watch import HOURS_SOURCE as SOURCE

PASS_ONE, PASS_TWO = 17, 19  # The most units a student can sign up for in each pass.
MOST = 21  # No quarter goes over this. It's one more 4- or 5-unit class than most quarters have.
HEAVY = 20  # The most a whole new plan can put in one quarter, when nothing smaller works.
SUMMER = 8  # The most units a class moved to summer can fill it to.
LATE = 8  # With more classes than this after the goal, a new plan is a better answer than moving each one.
WIDTH = 6  # Plans kept at each step.
TRIES = 90  # Prerequisite checks before it stops looking, so the page stays quick.


def after_goal(plan, goal):
    """[(quarter, class)] planned after the goal, first to last."""
    late = sorted((t for t, q in plan["quarters"].items() if q and term_rank(t) > term_rank(goal)), key=term_rank)
    return [(t, c) for t in late for c in plan["quarters"][t]]


def _units(courses, codes):
    return sum(courses[c]["units"] for c in codes if c in courses)


def _worse(before, after):
    """True when a class that was fine now needs a fix or a check."""
    bad = {(c["course"], c["status"]) for c in before}
    return any(c["status"] in ("missing", "review") and (c["course"], c["status"]) not in bad for c in after)


def moves(catalog, plan, major, settings, stay=(), summers=False):
    """[{quarters, moved: [(class, from, to)], units: {quarter: (before, after)}}], fewest extra units first.

    settings: route settings (engine.settings), with "caps" for quarters the student already allowed more units in.
    stay: classes that don't move. summers: use only summer quarters, to keep every other quarter as it is.
    """
    courses, goal, load = catalog["courses"], settings["graduation"], settings["load"]
    caps, posted = settings.get("caps") or {}, catalog.get("available", {})
    late, stay = after_goal(plan, goal), set(stay)
    if not late or len(late) > LATE or stay & {c for _, c in late} or any(c not in courses for _, c in late):
        return []
    terms = fouryear.regular_terms({**settings, "summers": True}, settings["start"], goal)
    terms = [t for t in terms if t.startswith("Summer") == summers]
    crowd = (routes.PROGRAMS.get(major) or {}).get("perQuarter")
    known = routes._normalized(catalog, plan, major)[0]
    series = routes._series(known, known.get("currentMajor") or major)
    grades = {**{c: h.get("grade") for c, h in known.get("prerequisiteOnly", {}).items()},
              **{h["course"]: h.get("grade") for h in known["history"] if h["status"] == "completed" and h.get("grade") not in routes.NO_CREDIT}}
    ongoing = {h["course"]: "in progress" for h in known["history"] if h["status"] == "in_progress"}
    needs = routes.structured_prereqs()
    start = {t: list(q) for t, q in plan["quarters"].items()}
    had = {t: _units(courses, q) for t, q in start.items()}
    left, order = [TRIES], count()

    def most(term):
        return SUMMER if summers else max(MOST, caps.get(term, 0))

    def takes(quarters, code, term):
        """False when the quarter is full, or the class or its department rules it out."""
        chosen = quarters.get(term, [])
        return (_units(courses, chosen) + courses[code]["units"] <= most(term) and offerings.fits(courses, code, term)
                and (not crowd or code.split()[0] != crowd["subject"]
                     or sum(c.split()[0] == crowd["subject"] for c in chosen) < crowd["max"]))

    def cost(quarters):
        """Fewest units over the limit, spread out. Then the quarters that are easiest to change."""
        over = moved = unlisted = soon = 0
        for t, q in quarters.items():
            new = [c for c in q if c not in start.get(t, ())]
            if new:
                over += max(0, _units(courses, q) - max(load, caps.get(t, 0), had.get(t, 0) if summers else 0)) ** 2
                moved += len(new)
                unlisted += sum(bool(posted.get(t)) and c not in posted[t] for c in new)
                soon += t == settings["start"]  # Sign-up for the very next quarter may be over.
        return over, moved, unlisted + soon, -sum(term_rank(t) for t, q in quarters.items() for c in q if c not in start.get(t, ()))

    def put(quarters, code, term):
        new = {t: [c for c in q if c != code] for t, q in quarters.items()}
        new[term] = [*new.get(term, []), code]
        return new

    def rule(code, term):
        """What this class needs first."""
        course = {**courses[code], "prereq": needs[code]} if code in needs else courses[code]
        expr, waived = eligibility.expression(code, course, term), known.get("examPrereqs", {}).get(code, ())
        return eligibility._exam(expr, waived) if waived else expr

    def waits_on(quarters, code, term):
        """Planned classes it may need first that aren't before this quarter."""
        refs = set(prereqs.refs(rule(code, term)))
        return [(t, c) for t, q in quarters.items() if term_rank(t) >= term_rank(term) for c in q
                if c in refs and c != code and c not in stay]

    def ready(quarters, code, term):
        """A quick look at what it needs first, before the slower check."""
        earlier = {c: "earlier" for t, q in quarters.items() if term_rank(t) < term_rank(term) for c in q}
        return routes._ready(rule(code, term), grades, {**earlier, **ongoing}, quarters[term])

    def checks(quarters):
        """Whether each class can be taken where it is."""
        return routes._evaluation(catalog, routes._normalized(catalog, {**plan, "quarters": quarters}, major)[0], major, series)["checks"]

    first = checks(start)

    def fits(quarters, target):
        if not all(ready(quarters, c, t) for c, t in target) or left[0] <= 0:
            return False
        left[0] -= 1
        return not _worse(first, checks(quarters))

    def places(quarters, code):
        """Plans with this class in an earlier quarter, best first. A class it needs first moves up when it has to."""
        queue = []

        def add(new, target, depth):
            heapq.heappush(queue, (cost(new), next(order), new, target, depth))

        for t in terms:
            if takes(quarters, code, t):
                add(put(quarters, code, t), [(code, t)], 0)
        while queue:
            _, _, new, target, depth = heapq.heappop(queue)
            if fits(new, target):
                yield new
            elif depth < 2:
                for at, need in waits_on(new, *target[-1]):
                    for t in terms:
                        if term_rank(t) < term_rank(target[-1][1]) and term_rank(t) < term_rank(at) and takes(new, need, t):
                            add(put(new, need, t), [*target, (need, t)], depth + 1)

    beam = [start]
    for _, code in late:
        found = {}
        for quarters in beam:
            for n, new in enumerate(places(quarters, code)):
                found.setdefault(str(sorted((t, sorted(q)) for t, q in new.items() if q)), new)
                if n + 1 >= WIDTH:
                    break
        beam = sorted(found.values(), key=cost)[:WIDTH * 2]
    out = []
    for quarters in beam:
        now = {**settings, "caps": {**caps, **{t: _units(courses, q) for t, q in quarters.items() if _units(courses, q) > had.get(t, 0)}}}
        trial = {**plan, "quarters": quarters}
        if not fouryear.outlook(catalog, trial, now, routes.evaluate_selected(catalog, trial, major))["onTime"]:
            continue
        was = {c: t for t, q in start.items() for c in q}
        moved = [(c, was[c], t) for t in sorted(quarters, key=term_rank) for c in quarters[t] if was[c] != t]
        grew = {t: (had.get(t, 0), _units(courses, quarters[t])) for _, _, t in moved}
        out.append(dict(quarters=quarters, moved=moved, units=grew, cost=cost(quarters)))
    return out


def varied(options, load, most=3):
    """A few different answers. The best one first, then others that make a different school year heavier."""
    def heavy(option):
        return {t for t, (_, after) in option["units"].items() if after > load} or set(option["units"])

    def years(option):
        return {fouryear._school_year(t) for t in heavy(option)}

    picked = []
    for differs in (years, heavy):
        for option in options:
            if len(picked) < most and all(differs(option) - differs(p) or option is p for p in picked) and option not in picked:
                picked.append(option)
    return picked
