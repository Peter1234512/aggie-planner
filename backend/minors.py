"""Minors: which classes count, which ones the major already uses, and what to add.

Four minors, from their UC Davis General Catalog pages (data/minors.v1.json): Computer
Science, Economics, Mathematics and Statistics. Each rule there keeps its source and
says whether it was checked. A rule this app couldn't check is still used for planning,
because it's the stricter choice, and is shown as "needs review" with a link.

A minor is a list of slots, each filled by one class from a pool. A class fills one
slot. Only so many classes (one) may count for the major and the minor, so classes the
major doesn't use fill slots first. A class the major counts can still be free when the
plan has a spare from the same major list to take its place.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import json
import re

from .credits import no_credit
from .degree import GRADES, NO_CREDIT, term_rank

DATA = json.loads((Path(__file__).resolve().parents[1] / "data/minors.v1.json").read_text(encoding="utf-8"))
MINORS = DATA["minors"]
POINTS = dict(zip(GRADES, [0, .7, 1, 1.3, 1.7, 2, 2.3, 2.7, 3, 3.3, 3.7, 4, 4]))
REVIEW = "needs review"


def ids():
    return sorted(MINORS, key=name)


def name(minor):
    return MINORS[minor]["label"] + " minor"


def _department(url):
    """The catalog's department part of a program link: .../statistics/data-science-bs/ -> statistics."""
    found = re.search(r"/departments-programs-degrees/([^/]+)/", url or "")
    return found and found[1]


def blocked(catalog, minor, major):
    """Why this major can't have this minor (text, source, status), or None."""
    if _department((catalog["majors"].get(major) or {}).get("source")) != _department(MINORS[minor]["source"]):
        return None
    return _rule(catalog, minor, major, "department")


def _rule(catalog, minor, major, key):
    """A rule about minors: the minor's own when it has one, else the shared one with the college's page as its link."""
    rule = {**DATA[key], **MINORS[minor].get(key, {})}
    college = (catalog["majors"].get(major) or {}).get("college")
    rule["source"] = rule.get("source") or DATA["colleges"].get(college) or MINORS[minor]["source"]
    return rule


def share_rule(catalog, minor, major):
    """How many classes may count for both the major and the minor, with the source."""
    return _rule(catalog, minor, major, "share")


# ---- Pools

def _in_range(code, text):
    """"ECS 100-188" covers ECS 122A and ECS 188."""
    subject, numbers = text.split()
    if not code.startswith(subject + " "):
        return False
    low, high = map(int, numbers.split("-"))
    return low <= int(code.split()[1][:3]) <= high


def _listed(code, spec):
    return bool(spec) and code not in spec.get("except", ()) and (
        code in spec.get("classes", ()) or any(_in_range(code, text) for text in spec.get("range", ())))


def _pool(courses, spec):
    found = [c for text in spec.get("range", ()) for c in courses if c.startswith(text.split()[0]) and _in_range(c, text)]
    found += [c for c in spec.get("classes", ()) if c in courses]
    return [c for c in dict.fromkeys(found) if c not in spec.get("except", ())]


_POOLS = {}  # minor -> (the catalog's courses, every way), so the catalog is read once.


def _slots(catalog, minor):
    """Every way to complete the minor: lists of (requirement number, pool). Only a series adds ways."""
    courses = catalog["courses"]
    if _POOLS.get(minor, (None,))[0] is not courses:
        ways = [[]]
        for index, slot in enumerate(MINORS[minor]["slots"]):
            if "series" in slot:
                ways = [way + [(index, (c,)) for c in series] for way in ways for series in slot["series"]]
            else:
                pool = tuple(_pool(courses, slot))
                ways = [way + [(index, pool)] * slot["count"] for way in ways]
        _POOLS[minor] = courses, ways
    return _POOLS[minor][1]


@lru_cache(maxsize=None)
def _plain(code):
    """The class itself for an online or hybrid version: MAT 108V -> MAT 108."""
    return re.sub(r"(?<=\d|[A-Z])[VY]$", "", code)


def _same(courses, code):
    """One name for every version and cross-listing of a class, so it can't count twice."""
    names = {code, *(courses.get(code) or {}).get("aliases", ())}
    return min(_plain(c) for c in names)


# ---- Matching classes to slots

class _Match:
    """Classes in slots, one class each. Adding a class may shuffle others but never drops one."""

    def __init__(self, courses, slots):
        self.courses, self.slots = courses, slots
        self.held = {}  # slot number -> class

    def add(self, code):
        if _same(self.courses, code) in {_same(self.courses, c) for c in self.held.values()}:
            return False
        return self._place(code, set())

    def _place(self, code, seen):
        for number, (_, pool) in enumerate(self.slots):
            if number in seen or code not in pool:
                continue
            seen.add(number)
            if number not in self.held or self._place(self.held[number], seen):
                self.held[number] = code
                return True
        return False

    def open(self):
        return [n for n in range(len(self.slots)) if n not in self.held]


def _fits(slots, code):
    return any(code in pool for _, pool in slots)


def _release(code, uses, spare):
    """Trade the major's use of `code` for spare classes from the same lists. True when every list allows it."""
    trades, taken = [], set()
    for use in uses:
        if code in use["counted"]:
            other = next((c for c in use["pool"] if c in spare and c not in taken and c != code), None)
            if other is None:
                return False
            taken.add(other)
            trades.append((use, other))
    for use, other in trades:
        use["counted"].discard(code)
        use["counted"].add(other)
    return True


def _assign(courses, slots, have, uses, limit):
    """(match, shared, over): slots filled, classes shared with the major, and classes the limit keeps out."""
    uses = [dict(counted=set(u["counted"]), pool=list(u["pool"])) for u in uses]
    match, shared, over = _Match(courses, slots), [], []

    def major():
        return set().union(*(u["counted"] for u in uses))

    for code in have:
        if code not in major():
            match.add(code)
    for code in have:
        if code not in major() or not _fits(slots, code):
            continue
        trial = _Match(courses, slots)
        trial.held = dict(match.held)
        if not trial.add(code):
            continue
        spare = [c for c in have if c not in major() and c not in match.held.values()]
        if _release(code, uses, spare):
            match = trial
        elif len(shared) < limit:
            match = trial
            shared.append(code)
        else:
            over.append(code)
    return match, shared, over


# ---- What the plan has

def _records(plan, ledger):
    """({class: units}, finished, taking now, planned), each class once, for classes that give credit."""
    units, finished, now = {}, [], []
    for h in plan["history"]:
        code = h["course"]
        if h["status"] == "completed" and h.get("grade") not in NO_CREDIT and h.get("earnedUnits"):
            finished.append(code)
            units[code] = h["earnedUnits"]
        elif h["status"] == "in_progress" and h.get("inProgressUnits"):
            now.append(code)
            units[code] = h["inProgressUnits"]
    future = [e["course"] for e in ledger["entries"] if e["category"] == "planned" and e["units"] > 0]
    units.update({e["course"]: e["units"] for e in ledger["entries"]
                  if e["category"] == "planned" and e["units"] > 0 and e["course"] not in units})
    order = {c: term_rank(t) for t, codes in plan["quarters"].items() for c in codes}
    planned = sorted((c for c in dict.fromkeys(future) if c not in finished and c not in now and c in order), key=order.get)
    return units, finished, now, planned


def _prep(option, done, ahead):
    """How far one way to cover a prep rule is: (classes missing, classes not finished, -)."""
    return sum(c not in done and c not in ahead for c in option), sum(c not in done for c in option)


def _row(minor, key, label, status, **values):
    row = dict(id=f"minor-{key}", label=f"{name(minor)}: {label}", area="minor", kind="pick", status=status, target=0,
               completed=0, planned=0, counted=[], remaining=[], detail="", source=MINORS[minor]["source"],
               effective=DATA["year"])
    row.update(values)
    return row


def evaluate(catalog, plan, ledger, minor, major, uses, known):
    """(requirement rows, facts) for the minor under this major.

    uses:  the major's rows, each {counted, pool}, so shared classes can be told apart.
    known: True when the app has every rule for the major. Without them it can't say
           which classes the major uses, so the sharing row needs review.
    """
    info = dict(id=minor, name=name(minor), source=MINORS[minor]["source"], blocked=blocked(catalog, minor, major))
    if info["blocked"]:
        return [], info
    entry, courses = MINORS[minor], catalog["courses"]
    rule = share_rule(catalog, minor, major)
    units, finished, now, planned = _records(plan, ledger)
    have = finished + now + planned
    ways = []
    for slots in _slots(catalog, minor):
        match, shared, over = _assign(courses, slots, have, uses if known else [], rule["max"])
        done = sum(c in finished for c in match.held.values())
        ways.append((-len(match.held), -done, len(ways), slots, match, shared, over))
    _, _, _, slots, match, shared, over = min(ways, key=lambda w: w[:3])
    owned = {_same(courses, c) for c in have}
    rows, counted = [], sorted(match.held.values(), key=have.index)
    for index, slot in enumerate(entry["slots"]):
        mine = [n for n, (i, _) in enumerate(slots) if i == index]
        held = [match.held[n] for n in mine if n in match.held]
        done = [c for c in held if c in finished]
        status = "completed" if len(done) == len(mine) else "planned" if len(held) == len(mine) else "remaining"
        left = {_same(courses, c): c for n in mine if n not in match.held for c in reversed(slots[n][1])}
        rows.append(_row(minor, index, slot["label"], status, target=len(mine), completed=len(done),
                         planned=len(held) - len(done), counted=sorted(held, key=have.index),
                         remaining=[c for k, c in reversed(left.items()) if k not in owned],
                         detail=f"{len(done)} completed + {len(held) - len(done)} projected toward {len(mine)}."))
    ahead = now + planned
    for index, prep in enumerate(entry["prep"]):
        best = min(prep["any"], key=lambda option: _prep(option, finished, ahead))
        missing, unfinished = _prep(best, finished, ahead)
        stand_in = [c for c in prep.get("ask", ()) if c in have] if missing else []
        status = "review" if stand_in else "remaining" if missing else "planned" if unfinished else "completed"
        detail = "Prep class. It doesn't count toward the minor's units."
        if stand_in:
            detail = (f"{' and '.join(stand_in)} {'isn' if len(stand_in) == 1 else 'aren'}'t on the catalog's list for this "
                      "prep rule. Ask the department if it counts.")
        rows.append(_row(minor, f"prep-{index}", f"{prep['label']} prep", status, target=len(best), kind="prep",
                         completed=len(best) - unfinished, planned=unfinished - missing,
                         counted=stand_in or [c for c in best if c in have],
                         remaining=[] if stand_in else [c for c in best if c not in have], detail=detail))
    done_units = sum(units[c] for c in counted if c in finished)
    more_units = sum(units[c] for c in counted if c not in finished)
    total = done_units + more_units
    status = ("completed" if done_units >= entry["units"] else "planned" if total >= entry["units"] else
              "remaining" if match.open() else "review")
    detail = f"{done_units:g} earned + {more_units:g} projected toward {entry['units']} units in the minor."
    if status == "review":
        detail += " Every class is there, but the units fall short of the catalog's total. Ask the department."
    rows.append(_row(minor, "units", "units", status, kind="units", target=entry["units"], completed=done_units,
                     planned=more_units, counted=counted, detail=detail))
    grades = [a for a in plan.get("_gpaAttempts", ()) if a["course"] in counted and a.get("grade") in POINTS and a.get("units")]
    gpa_rule = _rule(catalog, minor, major, "gpa")
    gpa = sum(POINTS[a["grade"]] * a["units"] for a in grades) / sum(a["units"] for a in grades) if grades else None
    rows.append(dict(_row(minor, "gpa", "GPA", "review" if gpa is None else "completed" if gpa >= gpa_rule["minimum"] else "remaining",
                          kind="gpa", target=gpa_rule["minimum"], completed=round(gpa or 0, 3), source=gpa_rule["source"],
                          counted=[a["course"] for a in grades],
                          detail=gpa_rule["text"] + (f" Yours is {gpa:.2f}." if gpa is not None else "")), id="gpa-minor"))
    if not known or rule["status"] == REVIEW:
        detail = rule["text"]
        if not known:
            detail += " We don't have every rule for your major, so we can't tell which classes it already uses."
        elif shared:
            detail += f" Your plan shares {' and '.join(shared)}."
        rows.append(_row(minor, "share", "sharing classes with your major", "review", kind="review", counted=shared,
                         source=rule["source"], detail=detail))
    rows.append(_row(minor, "declare", "adding it to your record", "review", kind="review", source=DATA["declare"]["source"],
                     detail=DATA["declare"]["text"]))
    ask = [c for c in have if _listed(c, entry["ask"])]
    info.update(slots=len(slots), done=sum(c in finished for c in counted), planned=sum(c not in finished for c in counted),
                counted=counted, shared=shared, over=over, ask=ask, askText=(entry["ask"] or {}).get("text"), rule=rule,
                known=known, rules=[dict(text=r["text"], status=r["status"], source=r["source"]) for r in (rule, gpa_rule, DATA["declare"])],
                units=dict(target=entry["units"], done=done_units, planned=more_units), gpa=gpa,
                notes=entry["notes"], conflicts=[dict(why=a["why"], source=a["source"]) for a in DATA["avoid"]
                                                 if set(a["classes"]) <= set(have) and set(a["classes"]) & set(counted)])
    return rows, info


# ---- Choosing classes to add

class _Needs:
    """The cheapest classes still needed before a class, from the prerequisites the app has."""

    def __init__(self, courses, expressions, grades, have):
        self.courses, self.expressions, self.grades, self.have = courses, expressions, grades, have

    def _met(self, code, minimum):
        if code in self.grades:
            grade = self.grades[code]
            return not minimum or grade not in GRADES or GRADES.index(grade) >= GRADES.index(minimum)
        return code in self.have

    def expression(self, code):
        return self.expressions.get(code) or self.courses[code].get("prereq")

    def before(self, expr, path=()):
        """(classes, unsure): what to add for this rule, or None when no listed branch works."""
        if not expr:
            return (), False
        if "review" in expr:
            return (), True
        if "course" in expr:
            code = expr["course"]
            if self._met(code, expr.get("min_grade")):
                return (), False
            if code not in self.courses or code in path or no_credit(code, self.have):
                return None
            found = self.before(self.expression(code), (*path, code))
            return None if found is None else ((*found[0], code), found[1])
        if "all" in expr:
            codes, unsure = [], False
            for child in expr["all"]:
                found = self.before(child, path)
                if found is None:
                    return None
                codes += [c for c in found[0] if c not in codes]
                unsure |= found[1]
            return tuple(codes), unsure
        options = [self.before(child, path) for child in expr["any"] if "review" not in child]
        options = [o for o in options if o is not None]
        if not options:
            return ((), True) if any("review" in child for child in expr["any"]) else None
        return min(options, key=lambda o: (o[1], sum(self.courses[c]["units"] for c in o[0])))


def goals(catalog, minor, major, used, have, grades, history, expressions, skipped=()):
    """Classes to add for the minor: ({class: reason}, {class: other choices}, what couldn't be filled).

    used: classes the major's own rules take. have: those plus everything else already finished,
    in progress, locked or planned for the major (a prerequisite, say), which the minor is free to use.
    It tries each class the two could share, and keeps the choice that adds the fewest units.
    A class with a prerequisite the app can check beats one it can't, then one with posted sections.
    skipped: classes the student doesn't want. They only come back when the minor can't be filled without them.
    """
    if blocked(catalog, minor, major):
        return {}, {}, []
    if skipped:
        found = goals(catalog, minor, major, used, have, grades, {**dict.fromkeys(skipped), **history}, expressions)
        if not found[2]:
            return found
    courses, entry = catalog["courses"], MINORS[minor]
    limit = share_rule(catalog, minor, major)["max"]
    label = name(minor)
    taken = {c for c in history if c not in have}  # Failed or ungraded: not a fresh choice.
    posted = set().union(*catalog.get("available", {}).values()) if catalog.get("available") else set()
    pairs = [set(a["classes"]) for a in DATA["avoid"]]
    best = None
    for slots in _slots(catalog, minor):
        base = _Match(courses, slots)
        for code in sorted(set(have) - set(used), key=lambda c: (c not in grades, c)):
            base.add(code)
        shareable = [c for c in used if _fits(slots, c)] if limit else []
        for share in [None, *shareable]:
            match = _Match(courses, slots)
            match.held = dict(base.held)
            if share and not match.add(share):
                continue
            plan = _fill(catalog, entry["prep"], slots, match, set(have), grades, taken, expressions, posted, pairs)
            score = (len(match.open()), plan["unsure"], sum(courses[c]["units"] for c in plan["add"]), len(plan["add"]))
            if best is None or score < best[0]:
                best = score, slots, match, plan
    _, slots, match, plan = best
    reasons, swaps = {}, {}
    for number, code in match.held.items():
        if code in plan["add"]:
            reasons[code] = f"{label}: {entry['slots'][slots[number][0]]['label']}"
            swaps[code] = [c for c in slots[number][1] if c not in plan["add"] and c not in have and c not in taken
                           and not _clash(c, {*plan["add"], *have} - {code}, pairs)]
    for code, goal in plan["add"].items():
        reasons.setdefault(code, f"Preparation for {goal}" if goal in courses else f"{label}: {goal}")
    return reasons, swaps, [entry["slots"][slots[n][0]]["label"] for n in match.open()] + plan["missing"]


def _clash(code, have, pairs):
    """True when credit rules make this class and one in the plan a bad pair."""
    from .routes import OVERLAPS
    return no_credit(code, have - {code}) or any(code in pair and pair & (have - {code}) for pair in pairs + OVERLAPS)


def _fill(catalog, preps, slots, match, have, grades, taken, expressions, posted, pairs):
    """Fill the open slots, cheapest class first. A prerequisite added on the way can fill a slot too.

    have: the major's classes and everything finished, in progress or locked. taken: classes to leave alone.
    """
    courses = catalog["courses"]
    add, unsure, missing = {}, 0, []

    def needs():
        return _Needs(courses, expressions, grades, {*have, *add})

    def take(codes, goal):
        for code in codes:
            if code not in add and code not in have:
                add[code] = goal
                match.add(code)

    def clash(codes):
        everything = {*have, *add, *codes}
        return any(_clash(c, everything, pairs) or _same(courses, c) in {_same(courses, o) for o in everything - {c}}
                   for c in codes)

    for prep in preps:
        now = {*have, *add}
        if any(now.issuperset(option) for option in prep["any"]) or now.intersection(prep.get("ask", ())):
            continue
        options = []
        for option in prep["any"]:
            found = needs().before({"all": [{"course": c} for c in option]})
            if found and not clash(found[0]):
                options.append((found[1], sum(courses[c]["units"] for c in found[0]), len(options), found[0]))
        if options:
            take(min(options)[3], prep["label"] + " prep")
        else:
            missing.append(prep["label"] + " prep")
    while match.open():
        finder, options = needs(), []
        for number in match.open():
            for place, code in enumerate(slots[number][1]):
                if code in have or code in add or code in taken:
                    continue
                if courses[code].get("variableUnits") or courses[code].get("undergraduate") is False:
                    continue
                trial = _Match(courses, slots)
                trial.held = dict(match.held)
                if not trial.add(code):
                    continue
                found = finder.before(finder.expression(code))
                if found is None or clash((*found[0], code)):
                    continue
                cost = sum(courses[c]["units"] for c in (*found[0], code))
                options.append((found[1], cost, code not in posted, place, code, found[0]))
        if not options:
            break
        doubt, _, _, _, code, before = min(options)
        unsure += doubt
        take(before, code)
        take((code,), code)
    return dict(add=add, unsure=unsure, missing=missing)
