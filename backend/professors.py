"""The professors of the classes you're signing up for, and the difficulty you noted for them.

Names, sections and times come from the posted schedules, and class-page notes from
data/professors.v2.json. RateMyProfessors' terms forbid copying ratings, so the app has none:
a student can type in the difficulty number they saw there. It's saved only in their own plan,
with the date.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter

from .degree import term_rank
from .planb import backups
from .ratings import NOBODY

LOW, HIGH = 1.0, 5.0  # RateMyProfessors' difficulty scale: 1 is easiest, 5 is hardest.
MOST = 200  # professors a saved plan can hold a number for
NAME_CHARS = 80


def named(bundle):
    """The section's professor, or None when nobody is listed yet."""
    name = (bundle.get("instructor") or "").strip()
    return None if name.lower() in NOBODY else name


def roster(bundles):
    """(your professors in schedule order, each with their sections of your classes; sections with nobody listed)."""
    found, unlisted = {}, []
    for bundle in bundles:
        name = named(bundle)
        if name:
            found.setdefault(name, []).append(bundle)
        else:
            unlisted.append(bundle)
    return [dict(name=name, sections=rows) for name, rows in found.items()], unlisted


def others(course, chosen, bundles, blocked=()):
    """Everyone else teaching `course` this quarter: how many sections, and how many fit around your other classes."""
    mine = {named(b) for b in chosen if b["course"] == course}
    fits, _, _ = backups(course, chosen, bundles, blocked, limit=len(bundles))
    fitting = Counter(f["instructor"] for f in fits)
    total = Counter(named(b) for b in bundles)
    rows = [dict(name=n, sections=k, fit=fitting[n]) for n, k in total.items() if n and n not in mine]
    return sorted(rows, key=lambda r: (not r["fit"], r["name"].split()[-1], r["name"]))


def notes(record, courses, term):
    """Class-page notes, your classes first and newest first. `older` marks a page from before this quarter."""
    items = [dict(i, older=term_rank(i["term"]) < term_rank(term)) for i in (record or {}).get("evidence", [])]
    return sorted(items, key=lambda i: (i["course"] not in courses, -term_rank(i["term"])))


def easiest(names, difficulty):
    """(name, number) for the lowest difficulty noted, once at least two of `names` have one."""
    noted = [(difficulty[n]["score"], n) for n in names if n in difficulty]
    return min(noted)[::-1] if len(noted) > 1 else None


def note(score, today=None):
    """A saved difficulty number with the day it was typed in."""
    return dict(score=round(float(score), 1), on=(today or dt.date.today()).isoformat())


def check(difficulty):
    """None when saved difficulty numbers are valid, else a plain sentence."""
    bad = "That saved plan has professor difficulty numbers this app can't read."
    if not isinstance(difficulty, dict) or len(difficulty) > MOST:
        return bad
    for name, item in difficulty.items():
        if not name.strip() or len(name) > NAME_CHARS or not isinstance(item, dict) or set(item) != {"score", "on"}:
            return bad
        score = item["score"]
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not LOW <= score <= HIGH:
            return f"Difficulty goes from {LOW:g} (easy) to {HIGH:g} (hard)."
        try:
            dt.date.fromisoformat(item["on"])
        except (TypeError, ValueError):
            return bad
    return None
