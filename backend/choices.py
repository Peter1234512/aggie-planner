"""The "choose" lists in a major: every class that counts, which one a class fills, and what comes next.

Each list in data/rules.v2.json starts with the classes the app suggests. `accept` adds the
other classes the catalog page allows, so a class you've finished counts even when the app
wouldn't have suggested it. A class fills one slot. It never counts for two lists.
"""
from __future__ import annotations

from functools import lru_cache
import re

from . import credits, minors

SERIES = {"ECS 034": "ECS 032C"}  # Series whose next class isn't the next letter.
LANGUAGES = ("SPA", "FRE", "GER", "ITA", "JPN", "CHN", "RUS", "ARB", "POR", "LAT", "GRK", "HEB", "PUN", "PER", "URD", "HND")
_FULL = {}


def full(courses, program, label, suggested):
    """Every class in the catalog's list: the suggested ones first."""
    spec = program.get("accept", {}).get(label) or {}
    key = program["label"], label
    if _FULL.get(key, (None,))[0] is not courses:
        from .breadth import COURSES  # Every undergraduate code, without reading the whole catalog for one plan.
        size = spec.get("units", 0)
        listed = [c for c in COURSES if minors._listed(c, dict(spec, classes=()))] + spec.get("classes", [])
        found = [c for c in listed if c in courses and not courses[c].get("variableUnits") and courses[c]["units"] >= size]
        _FULL[key] = courses, tuple(dict.fromkeys(found))
    return list(dict.fromkeys([*suggested, *_FULL[key][1]]))


def upper(code):
    """True for an upper-division class, 100 to 199."""
    return code.split()[1][0] == "1"


@lru_cache(maxsize=None)
def before(code):
    """The classes this one comes right after in its series: CHE 002C -> CHE 002B. Any version of it."""
    if code in SERIES:
        return (SERIES[code],)
    subject, number = code.split()
    if subject in LANGUAGES:
        order = ("001", "002", "003", "021", "022", "023")
        place = order.index(number[:3]) if number[:3] in order and len(number) <= 4 else 0
        last = place and order[place - 1]
    else:
        match = re.fullmatch(r"(\d{3})([B-E])[VYH]?", number)
        last = match and match[1] + chr(ord(match[2]) - 1)
    return tuple(f"{subject} {last}{kind}" for kind in ("", "V", "Y")) if last else ()


def follows(code, have):
    """The class in `have` that this one continues, or None."""
    return next((c for c in before(code) if c in have), None)


def _partners(needs):
    """A class that only counts with another one lists its lab, or any of several classes."""
    return needs if isinstance(needs, list) else [needs]


def assign(courses, rows, known, required):
    """[classes in `known` that fill each row], one row a class, filling as many slots as possible.

    rows: {pool, target, needs, one}. `known` goes finished classes first, so they win.
    """
    slots = [i for i, row in enumerate(rows) for _ in range(row["target"])]
    held, names, owned = {}, set(), set(known)
    known = [c for c in known if c not in required]
    pools = []
    for row in rows:
        extra = {c for group in row["one"] for c in [k for k in known if k in group][1:]}
        pools.append({c for c in row["pool"] if c not in extra and owned.intersection(_partners(row["needs"].get(c, c)))})

    def place(code, seen):
        for number, i in enumerate(slots):
            if number in seen or code not in pools[i]:
                continue
            seen.add(number)
            if number not in held or place(held[number], seen):
                held[number] = code
                return True
        return False

    for code in known:
        name = minors._same(courses, code)
        if name not in names and place(code, set()):
            names.add(name)
    return [[held[n] for n, i in enumerate(slots) if i == index and n in held] for index in range(len(rows))]


def narrow(courses, rows, known, required):
    """Each choice row's own classes: the ones that fill it, then what's still open to suggest."""
    filled = assign(courses, rows, known, required)
    taken = set(known) | set(required)
    out = []
    for row, mine in zip(rows, filled):
        # Another version of a class they have (PSC 150 after PSC 150V) would count for nothing.
        twins = {c for group in row["one"] if taken.intersection(group) for c in group}
        rest = [c for c in row["suggested"] if c not in taken and c not in twins]
        # Suggested classes that are known but fill nothing here only pad a short list.
        spare = [c for c in row["suggested"] if c in taken and c not in mine]
        rest += spare[:max(0, row["target"] - len(mine) - len(rest))]
        out.append([*mine, *rest])
    return out


def worthless(code, have):
    """The class already in the plan that would leave this one with no credit, or None."""
    return credits.no_credit(code, have)
