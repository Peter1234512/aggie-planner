"""Minors: which classes count, which ones the major already uses, and what to add.

Each minor comes from its UC Davis General Catalog page (data/minors.v1.json). Each rule
there keeps its source and says whether it was checked. A rule this app couldn't check is still used for planning,
because it's the stricter choice, and is shown as "needs review" with a link.

A minor is a list of slots, each filled by one class from a pool. A class fills one
slot. Only so many classes (one) may count for the major and the minor, so classes the
major doesn't use fill slots first. A class the major counts can still be free when the
plan has a spare from the same major list to take its place.

A slot has a `label`, its pool (`classes`, number `range`s, `except`) and one of:
  count    this many classes. `each` is the units each should have, so the total works out.
  units    classes that add up to this many units.
  rest     classes until the whole minor reaches its units.
  series   one of these sets of classes, all of it.
`most` in a slot or a minor caps how many classes from a list can count, like one of MGT 140
and 114. A minor can also have `manual` parts only a person can check, so it never shows as
complete, `areas` a slot can point to when the student sticks to some of them, `letter` when
P/NP grades don't count, `pass` for how many can, and `floor` for a lowest grade. A track of a minor is its own entry, with `minor` naming the whole.

Classes whose units change (internships, group study) never fill a slot: the student has to ask.
A slot whose classes have all ended can't be planned, so it says to ask too.
"""
from __future__ import annotations

from functools import lru_cache
from itertools import combinations
from math import ceil
from pathlib import Path
import json
import re

from . import offerings, prereqs
from .credits import SPOILED, less_credit, no_credit, stands_in
from .degree import GRADES, NO_CREDIT, term_rank

DATA = json.loads((Path(__file__).resolve().parents[1] / "data/minors.v1.json").read_text(encoding="utf-8"))
MINORS = DATA["minors"]
POINTS = dict(zip(GRADES, [0, .7, 1, 1.3, 1.7, 2, 2.3, 2.7, 3, 3.3, 3.7, 4, 4]))
REVIEW = "needs review"
ASK = "Its units change, so ask the department how many count."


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
    record, limit = catalog["majors"].get(major) or {}, MINORS[minor].get("only")
    if limit and (major in limit.get("not", ()) or record.get("college") in limit.get("notColleges", ())
                  or "colleges" in limit and record.get("college") not in limit["colleges"]):
        return dict(text=limit["text"], source=MINORS[minor]["source"], status="verified")
    if _department(record.get("source")) != _department(MINORS[minor]["source"]):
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
    """"ECS 100-188" covers ECS 122A and ECS 188. "* 001-099" covers every lower-division class."""
    subject, numbers = text.split()
    if subject != "*" and not code.startswith(subject + " "):
        return False
    low, high = map(int, numbers.split("-"))
    return low <= int(code.split()[1][:3]) <= high


def _listed(code, spec):
    return bool(spec) and code not in spec.get("except", ()) and (
        code in spec.get("classes", ()) or any(_in_range(code, text) for text in spec.get("range", ())))


def _pool(courses, spec):
    found = [c for text in spec.get("range", ()) for c in courses if c.startswith(text.split()[0]) and _in_range(c, text)]
    found += [c for c in spec.get("classes", ()) if c in courses]
    return [c for c in dict.fromkeys(found) if c not in spec.get("except", ()) and not courses[c].get("variableUnits")]


def _offered(courses, code):
    """False for a class the catalog says it's ending, so nothing new is planned around it."""
    return not courses[code].get("unavailableFrom")


_POOLS = {}  # minor -> (the catalog's courses, every way), so the catalog is read once.


def _slots(catalog, minor):
    """Every way to complete the minor: lists of (requirement number, pool). Only a series adds ways."""
    courses = catalog["courses"]
    if _POOLS.get(minor, (None,))[0] is not courses:
        entry, every = MINORS[minor], []
        areas = [_pool(courses, area) for area in entry.get("areas", ())]
        for picked in combinations(areas, 2) if areas else [()]:
            ways = [[]]
            for index, slot in enumerate(entry["slots"]):
                if "series" in slot:
                    ways = [way + [(index, (c,)) for c in series] for way in ways for series in slot["series"]]
                    continue
                if slot.get("area") == "both":
                    pool = tuple(c for area in picked for c in area)
                else:
                    pool = tuple(picked[slot["area"]] if "area" in slot else _pool(courses, slot))
                # A slot measured in units gets more places than it needs. They stop counting once it's full.
                places = slot["count"] if "count" in slot else ceil((slot.get("units") or entry["units"]) / 2)
                ways = [way + [(index, pool)] * places for way in ways]
            every += ways
        _POOLS[minor] = courses, every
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

    def __init__(self, courses, slots, entry, units=None):
        self.courses, self.slots, self.entry = courses, slots, entry
        self.units = units or {}  # Units earned or planned, when they aren't the catalog's.
        self.held = {}  # slot number -> class

    def copy(self):
        other = _Match(self.courses, self.slots, self.entry, self.units)
        other.held = dict(self.held)
        return other

    def add(self, code):
        if not _fits(self.slots, code) or _same(self.courses, code) in {_same(self.courses, c) for c in self.held.values()}:
            return False
        before = dict(self.held)
        if self._place(code, set()) and self._allowed():
            return True
        self.held = before
        return False

    def _allowed(self):
        """False when a cap is broken, like two classes from a list where only one counts."""
        groups = [(self.entry, list(self.held.values()))] if self.entry.get("most") else []
        groups += [(slot, [c for n, c in self.held.items() if self.slots[n][0] == index])
                   for index, slot in enumerate(self.entry["slots"]) if slot.get("most")]
        return all(sum(_listed(c, cap) for c in held) <= cap["max"] for spec, held in groups for cap in spec["most"])

    def size(self, code):
        return self.units.get(code) or self.courses[code]["units"]

    def total(self, index=None):
        """Units held, in one slot or in all."""
        return sum(self.size(c) for n, c in self.held.items() if index is None or self.slots[n][0] == index)

    def short(self, index):
        """Units a slot measured in units still needs. None for one that counts classes."""
        slot = self.entry["slots"][index]
        if slot.get("rest"):
            return max(0, self.entry["units"] - self.total())
        return max(0, slot["units"] - self.total(index)) if "units" in slot else None

    def _place(self, code, seen):
        for number, (_, pool) in enumerate(self.slots):
            if number in seen or code not in pool:
                continue
            seen.add(number)
            if number not in self.held and self.short(self.slots[number][0]) == 0:
                continue
            if number not in self.held or self._place(self.held[number], seen):
                self.held[number] = code
                return True
        return False

    def open(self):
        """Places still to fill. A slot measured in units shows one at a time."""
        found, seen = [], set()
        for n, (index, _) in enumerate(self.slots):
            if n in self.held or index in seen or _ended(self.courses, self.slots[n][1]):
                continue
            short = self.short(index)
            if short is not None:
                seen.add(index)
            if short != 0:
                found.append(n)
        return found


def _ended(courses, pool):
    """True when no class in the pool will be offered again."""
    return not any(_offered(courses, c) for c in pool)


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


def _assign(courses, slots, have, uses, limit, entry, units=None):
    """(match, shared, over): slots filled, classes shared with the major, and classes the limit keeps out."""
    uses = [dict(counted=set(u["counted"]), pool=list(u["pool"])) for u in uses]
    match, shared, over = _Match(courses, slots, entry, units), [], []

    def major():
        return set().union(*(u["counted"] for u in uses))

    for code in have:
        if code not in major():
            match.add(code)
    for code in have:
        if code not in major() or not _fits(slots, code):
            continue
        trial = match.copy()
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
        elif h["status"] == "in_progress" and (h.get("inProgressUnits") or h.get("earnedUnits")):
            now.append(code)
            units[code] = h.get("inProgressUnits") or h["earnedUnits"]  # A D gave the units already.
    future = [e["course"] for e in ledger["entries"] if e["category"] == "planned" and e["units"] > 0]
    units.update({e["course"]: e["units"] for e in ledger["entries"]
                  if e["category"] == "planned" and e["units"] > 0 and e["course"] not in units})
    order = {c: term_rank(t) for t, codes in plan["quarters"].items() for c in codes}
    planned = sorted((c for c in dict.fromkeys(future) if c not in finished and c not in now and c in order), key=order.get)
    return units, finished, now, planned


def _ahead(plan):
    """Every class being taken now or planned, retakes too."""
    return {h["course"] for h in plan["history"] if h["status"] == "in_progress"} | {c for q in plan["quarters"].values() for c in q}


def _graded(entry, plan, codes):
    """The classes whose grade counts: not under the minor's lowest grade, and not too many P's."""
    again = _ahead(plan)  # A retake can still earn a better grade.
    grades = {h["course"]: h.get("grade") for h in plan["history"] if h["status"] == "completed" and h["course"] not in again}
    floor, passes = entry.get("floor"), 0 if entry.get("letter") else entry.get("pass")
    found, used = [], 0
    for code in codes:
        grade = grades.get(code)
        if floor and grade in GRADES and GRADES.index(grade) < GRADES.index(floor["grade"]) and (
                "classes" not in floor or code in floor["classes"]):
            continue
        if passes is not None and grade in ("P", "S"):
            used += 1
            if used > passes:
                continue
        found.append(code)
    return found


def _prep(option, done, ahead):
    """How far one way to cover a prep rule is: (classes missing, classes not finished, -)."""
    done, ahead = {_plain(c) for c in done}, {_plain(c) for c in ahead}
    return (sum(_plain(c) not in done and _plain(c) not in ahead for c in option),
            sum(_plain(c) not in done for c in option))


def _row(minor, key, label, status, **values):
    row = dict(id=f"minor-{key}", label=f"{name(minor)}: {label}", area="minor", kind="pick", status=status, target=0,
               completed=0, planned=0, counted=[], remaining=[], detail="", source=MINORS[minor]["source"],
               effective=DATA["year"])
    row.update(values)
    return row


def _open_units(courses, match, slots, number):
    """About how many units this open slot will bring, so "the rest" doesn't count them too."""
    index, pool = slots[number][:2]
    if match.short(index) is not None:
        return match.short(index) if "units" in match.entry["slots"][index] else 0
    return min((courses[c]["units"] for c in pool if c in courses), default=0)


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
    # A D gives units, but a retake for this minor's lowest grade isn't done until it's over.
    low = too_low(catalog, minor, {h["course"]: h.get("grade") for h in plan["history"] if h["status"] == "completed"}) & _ahead(plan)
    planned += [c for c in finished if c in low and c not in now]
    finished = [c for c in finished if c not in low]
    counts = _graded(entry, plan, finished + now + planned)
    have = finished + now + planned
    ways = []
    for slots in _slots(catalog, minor):
        match, shared, over = _assign(courses, slots, counts, uses if known else [], rule["max"], entry, units)
        done = sum(c in finished for c in match.held.values())
        ways.append((len(match.open()), -len(match.held), -done, len(ways), slots, match, shared, over))
    slots, match, shared, over = min(ways, key=lambda w: w[:4])[4:]
    owned = {_same(courses, c) for c in have}
    stuck = bool(entry.get("manual"))
    rows, counted = [], sorted(match.held.values(), key=have.index)
    for index, slot in enumerate(entry["slots"]):
        mine = [n for n, (i, _) in enumerate(slots) if i == index]
        held = [match.held[n] for n in mine if n in match.held]
        done = [c for c in held if c in finished]
        short = match.short(index)
        if short is None:
            need, got, more, unit = len(mine), len(done), len(held) - len(done), ""
        else:
            got = sum(units[c] for c in done)
            more, unit = match.total(index) - got, " units"
            need = slot.get("units") or got + more + max(1, short - sum(_open_units(courses, match, slots, n) for n in match.open()
                                                                          if n not in mine))
        open_ = [n for n in match.open() if n in mine]
        ended = any(n not in match.held and _ended(courses, slots[n][1]) for n in mine) and not open_ and got + more < need
        status = "completed" if got >= need else "review" if ended else "planned" if not open_ else "remaining"
        gone = [*slot.get("gone", ()), *(c for n in mine[:1] for c in slots[n][1])] if ended else []
        left = {_same(courses, c): c for n in open_ for c in reversed(slots[n][1])}
        rows.append(_row(minor, index, slot["label"], status, target=need, completed=got, inUnits=short is not None, rest=bool(slot.get("rest")),
                         planned=more, counted=sorted(held, key=have.index),
                         remaining=[c for k, c in reversed(left.items()) if k not in owned and _offered(courses, c)],
                         detail=f"{' and '.join(gone)} {'has' if len(gone) == 1 else 'have'} ended, so the app can't plan this. "
                                "Ask the department what counts instead." if ended else
                                f"{got:g} completed + {more:g} projected toward {need:g}{unit}."))
        stuck |= ended
    for index, part in enumerate(entry.get("manual", ())):
        rows.append(_row(minor, f"manual-{index}", part["label"], "review", kind="manual",
                         detail=part["text"] + " Ask the department."))
    again = _ahead(plan)
    ahead = {*now, *planned, *again}
    grades = {h["course"]: h.get("grade") for h in plan["history"]}
    for index, prep in enumerate(entry["prep"]):
        passed = [c for c in finished if not (prep.get("floor") and grades.get(c) in GRADES
                                              and GRADES.index(grades[c]) < GRADES.index(prep["floor"]))]
        best = min(prep["any"], key=lambda option: _prep(option, passed, ahead))
        missing, unfinished = _prep(best, passed, ahead)
        stand_in = [c for c in prep.get("ask", ()) if c in have] if missing else []
        status = "review" if stand_in else "remaining" if missing else "planned" if unfinished else "completed"
        detail = "Prep class. It doesn't count toward the minor's units."
        if stand_in:
            detail = (f"{' and '.join(stand_in)} {'isn' if len(stand_in) == 1 else 'aren'}'t on the catalog's list for this "
                      f"prep rule. Ask the department if {'it counts' if len(stand_in) == 1 else 'they count'}.")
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
    if status == "review" and stuck:
        detail += " The rest comes from the part the department has to check."
    elif status == "review":
        detail += " Every class is there, but the units fall short of the catalog's total. Ask the department."
    rows.append(_row(minor, "units", "units", status, kind="units", target=entry["units"], completed=done_units,
                     planned=more_units, counted=counted, detail=detail))
    grades = [a for a in plan.get("_gpaAttempts", ()) if a["course"] in counted and a["course"] not in again
              and a.get("grade") in POINTS and a.get("units")]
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
    if stuck and not match.open():
        for row in rows:  # The app can't see every part, so it never calls this minor complete.
            if row["id"] == "minor-units" and row["status"] == "completed":
                row["status"] = "review"
    ask = [c for c in have if c not in counted and (_listed(c, entry["ask"]) or courses[c].get("variableUnits")
                                                    and any(_listed(c, slot) for slot in entry["slots"]))]
    low = [c for c in have if c not in counts and _fits(slots, c)]
    left = sum(1 if match.short(slots[n][0]) is None else ceil(match.short(slots[n][0]) / 4) for n in match.open())
    info.update(slots=len(counted) + left, manual=entry.get("manual", []), low=low, done=sum(c in finished for c in counted), planned=sum(c not in finished for c in counted),
                counted=counted, shared=shared, over=over, ask=ask, askText=(entry["ask"] or {}).get("text") or ASK, rule=rule,
                known=known, rules=[dict(text=r["text"], status=r["status"], source=r["source"]) for r in (rule, gpa_rule, DATA["declare"])],
                units=dict(target=entry["units"], done=done_units, planned=more_units), gpa=gpa,
                notes=entry["notes"], conflicts=[dict(why=a["why"], source=a["source"]) for a in DATA["avoid"]
                                                 if set(a["classes"]) <= set(have) and set(a["classes"]) & set(counted)])
    return rows, info


# ---- Statistics

STATS = ("STA 013", "STA 013V", "STA 013Y", "STA 032", "STA 035A", "STA 035B", "STA 100")  # First statistics classes.


def listed(minor, code):
    """True when this class is on one of the minor's lists, prep included."""
    entry = MINORS[minor]
    return any(_listed(code, slot) or any(code in s for s in slot.get("series", ())) for slot in [*entry["slots"], *entry.get("areas", ())]) \
        or any(code in option for prep in entry["prep"] for option in prep["any"])


def statistics(catalog, minor, expressions):
    """{class on the minor's lists: the first statistics classes its catalog prerequisite takes}."""
    found = {}
    for code in dict.fromkeys(c for slots in _slots(catalog, minor) for _, pool in slots for c in pool):
        named = json.dumps(expressions.get(code) or catalog["courses"][code].get("prereq") or "")
        takes = [c for c in STATS if f'"{c}"' in named]
        if takes:
            found[code] = takes
    return found


# ---- Choosing classes to add

class _Needs:
    """The cheapest classes still needed before a class, from the prerequisites the app has."""

    def __init__(self, courses, expressions, grades, have, avoid=(), finished=()):
        self.courses, self.expressions, self.grades, self.have = courses, expressions, grades, have
        self.avoid = avoid  # Classes to leave out, because they clash with others in the same answer.
        self.finished = finished  # These can stand in for a class they cover, once the department agrees.

    def _met(self, code, minimum, beside=()):
        if code in self.grades:
            grade = self.grades[code]
            return not minimum or grade not in GRADES or GRADES.index(grade) >= GRADES.index(minimum)
        return code in self.have or bool(self.finished and stands_in(code, self.finished, beside))

    def expression(self, code):
        return self.expressions.get(code) or self.courses[code].get("prereq")

    def _undoes(self, code):
        """Whether this class covers one the student already has, like MAT 017B after MAT 019B.

        The first class of a sequence gives no credit after the next one too, but that's the normal order to take them in.
        """
        return self.strict and any(c in self.have and c not in _leading(code) for c in SPOILED.get(code, ()))

    def before(self, expr, path=()):
        """(classes, unsure): what to add for this rule, or None when no listed branch works.

        A class that covers one the student has is the last resort.
        """
        self.strict = True
        found = self._before(expr, path)
        if found is None:
            self.strict = False
            found = self._before(expr, path)
        return found

    def _before(self, expr, path, beside=()):
        if not expr:
            return (), False
        if "review" in expr:
            return (), True
        if "course" in expr:
            code = expr["course"]
            if self._met(code, expr.get("min_grade"), beside):
                return (), False
            if code in path:
                return ((), False) if expr.get("concurrent") else None  # A class and its lab, taken together.
            if (code not in self.courses or code in self.avoid or code in prereqs.REPLACED or no_credit(code, self.have)
                    or _overlaps(code, self.have) or not _offered(self.courses, code) or self._undoes(code)):
                return None
            found = self._before(self.expression(code), (*path, code))
            return None if found is None else ((*found[0], code), found[1])
        if "all" in expr:
            codes, unsure, have = [], False, self.have
            for child in expr["all"]:
                self.have = {*have, *codes}  # A class one part adds can cover the next part too.
                found = self._before(child, path, beside)
                self.have = have
                if found is None:
                    return None
                codes += [c for c in found[0] if c not in codes]
                unsure |= found[1]
            return tuple(codes), unsure
        options = [self._before(child, path, expr["any"]) for child in expr["any"] if "review" not in child]
        options = [o for o in options if o is not None]
        if not options:  # A placement exam is a way in. "Or get consent" isn't one to count on.
            notes = [child["review"] for child in expr["any"] if "review" in child]
            return ((), True) if len(notes) == len(expr["any"]) or any("plac" in note for note in notes) else None
        return min(options, key=lambda o: (o[1], sum(self.courses[c]["units"] for c in o[0]), sum(map(_honors, o[0]))))


@lru_cache(maxsize=None)
def _leading(code):
    """Every class that can come before this one, however far back."""
    found, left = set(), [code]
    while left:
        new = set(prereqs.refs(prereqs.latest(left.pop()))) - found
        found |= new
        left += new
    return frozenset(found)


def _honors(code):
    """True for an honors version, like PHY 009HA or MAT 021AH."""
    return bool(re.search(r"\d(H[A-Z]?|[A-Z]H)$", code))


def first_for(catalog, expressions, codes, added):
    """The classes in `added` that `codes` need as prerequisites, directly or not."""
    after = _after(catalog["courses"], expressions, {*codes, *added})
    return [c for c in added if c not in codes and after[c] & set(codes)]


def too_low(catalog, minor, grades):
    """Classes with a grade under the lowest one this minor takes, for the class itself or as prep. They need a retake."""
    entry = MINORS[minor]
    floors = [(prep["floor"], {c for option in prep["any"] for c in option}) for prep in entry["prep"] if prep.get("floor")]
    if entry.get("floor"):
        slots = [slot for way in _slots(catalog, minor) for slot in way]
        floors.append((entry["floor"]["grade"], set(entry["floor"].get("classes") or [c for c in grades if _fits(slots, c)])))
    return {c for c, grade in grades.items() if grade in GRADES
            and any(c in codes and GRADES.index(grade) < GRADES.index(floor) for floor, codes in floors)}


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
        base = _Match(courses, slots, entry)
        for code in sorted(set(have) - set(used), key=lambda c: (c not in grades, c)):
            base.add(code)
        shareable = [c for c in used if _fits(slots, c)] if limit else []
        for share in [None, *shareable]:
            match = base.copy()
            if share and not match.add(share):
                continue
            blockers = set()
            for avoid in (set(), blockers):  # When a class it picked keeps another out, it tries once without.
                trial = match.copy()
                plan = _fill(catalog, entry["prep"], slots, trial, set(have), grades, taken, expressions, posted, pairs,
                             frozenset(avoid), blockers)
                score = (len(trial.open()) + len(plan["missing"]), plan["unsure"], max(0, entry["units"] - trial.total()),
                         sum(courses[c]["units"] for c in plan["add"]), len(plan["add"]))
                if best is None or score < best[0]:
                    best = score, slots, trial, plan
                if not blockers or not trial.open() and not plan["missing"]:
                    break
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


def _overlaps(code, have):
    from .routes import OVERLAPS
    return any(code in pair and pair & (have - {code}) for pair in OVERLAPS)


def _clash(code, have, pairs, after=()):
    """True when credit rules make this class and one in the plan a bad pair. after: classes that come later anyway."""
    others = have - {code}
    return bool(less_credit(code, others - set(after))) or _overlaps(code, have) or any(code in p and p & others for p in pairs)


def _after(courses, expressions, codes):
    """{class: the ones in `codes` that name it as a prerequisite, directly or not}."""
    named = {c: set(re.findall(r"[A-Z]{3} \d{3}[A-Z]*", json.dumps(expressions.get(c) or courses[c].get("prereq") or ""))) & codes - {c}
             for c in codes if c in courses}
    found = {c: set() for c in codes}
    for code in named:
        queue, seen = list(named[code]), set()
        while queue:
            first = queue.pop()
            if first not in seen:
                seen.add(first)
                found[first].add(code)
                queue += named.get(first, ())
    return found


def _fill(catalog, preps, slots, match, have, grades, taken, expressions, posted, pairs, never, blockers):
    """Fill the open slots, cheapest class first. A prerequisite added on the way can fill a slot too.

    have: the major's classes and everything finished, in progress or locked. taken: classes to leave alone.
    never: classes it can't use this time. blockers: gets each class it picked that keeps another one out.
    """
    courses = catalog["courses"]
    # The app doesn't know what languages a student grew up with, so it doesn't pick these for them.
    never = {*never, *(c for c, info in courses.items() if "for Heritage Speakers" in info["title"])} - set(have)
    add, unsure, missing = {}, 0, []

    def take(codes, goal):
        for code in codes:
            if code not in add and code not in have:
                add[code] = goal
                match.add(code)

    def clash(codes):
        """The classes in `codes` that earn no credit next to the rest, or repeat one."""
        everything = {*have, *add, *codes}
        after = _after(courses, expressions, everything)
        after = {c: later - have for c, later in after.items()}  # Only a class planned here is sure to come later.
        hurt = {c for c in everything - set(codes) - grades.keys() if no_credit(c, set(codes) - after[c])}
        return {c for c in codes if _clash(c, everything, pairs, after[c]) or any(no_credit(h, {c}) for h in hurt)
                or _same(courses, c) in {_same(courses, o) for o in everything - {c}}}

    def before(expr, code=None):
        """What to add first for a class or a prep rule, with nothing in it that clashes. None when there's no way."""
        avoid = set(never)
        for _ in range(4):
            found = _Needs(courses, expressions, grades, {*have, *add}, avoid).before(expr, (code,) if code else ())
            if found is None:
                named = set(re.findall(r"[A-Z]{3} \d{3}[A-Z]*", json.dumps(expr or "")))
                blockers.update(a for a in add for c in named if a != c and no_credit(c, {a}))
                return None
            chain = (*found[0], code) if code else found[0]
            bad = clash(chain)
            if not bad:
                return found
            blockers.update(a for a in add for c in bad if a != c and (
                less_credit(c, {a}) or less_credit(a, {c}) or _overlaps(c, {a}) or _same(courses, a) == _same(courses, c)))
            if code in bad:
                return None
            avoid |= bad
        return None

    for prep in preps:
        now = {*have, *add}
        if any({_plain(c) for c in now}.issuperset(map(_plain, option)) for option in prep["any"]) or now.intersection(prep.get("ask", ())):
            continue
        options = []
        for option in prep["any"]:
            found = all(c in courses for c in option) and before({"all": [{"course": c} for c in option]})
            if found:
                options.append((found[1], sum(courses[c]["units"] for c in found[0]), len(options), found[0]))
        if options:
            take(min(options)[3], prep["label"] + " prep")
        else:
            missing.append(prep["label"] + " prep")
    while match.open():
        finder, options = _Needs(courses, expressions, grades, {*have, *add}, never), []
        for number in match.open():
            slot, short = match.entry["slots"][slots[number][0]], match.short(slots[number][0])
            if slot.get("rest"):  # A named class that can't be planned still has to be taken, so don't fill its units with others.
                short -= sum(_open_units(courses, match, slots, n) for n in match.open()
                             if not match.entry["slots"][slots[n][0]].get("rest"))
                if short <= 0:
                    continue
            for place, code in enumerate(slots[number][1]):
                if code in have or code in add or code in taken or code in never:
                    continue
                if (courses[code].get("variableUnits") or courses[code].get("undergraduate") is False
                        or not _offered(courses, code)):
                    continue
                found = finder.before(finder.expression(code))
                if found is None:
                    if len(slots[number][1]) <= 3:
                        before(finder.expression(code), code)  # Finds what keeps it out.
                    continue
                size = courses[code]["units"]
                cost = sum(courses[c]["units"] for c in found[0])
                if short is None:
                    cost += size
                else:
                    cost += 4 + max(0, size - short) - min(size, 4) / 10  # Few classes, and little past the total.
                small = short is None and size < slot.get("each", 0)  # Then the units would fall short.
                away = offerings.unlisted(courses, code)  # Its department doesn't teach it this year.
                choice = len(slots[number][1]) > 3  # Classes there's little choice about come first.
                # "The rest of the units" waits for the other slots, so it doesn't plan more than is left.
                options.append((bool(slot.get("rest")), choice, small, away, found[1], cost, _honors(code), code not in posted, place, code))
        for _, _, _, _, doubt, *_, code in sorted(options):
            if match.copy().add(code) and (found := before(finder.expression(code), code)):
                first = found[0]
                break
        else:
            break
        unsure += doubt
        take(first, code)
        take((code,), code)
    return dict(add=add, unsure=unsure, missing=missing)
