"""How hard a student found the classes they finished, from 1 (very easy) to 5 (very hard).

These are the student's own ratings. They're saved only in their own plan, with the date, and nobody else
sees them. (backend/ratings.py is something else: links to professors on RateMyProfessors.)
"""
from __future__ import annotations

import datetime as dt

from .degree import term_rank

SCALE = {1: "Very easy", 2: "Easy", 3: "Medium", 4: "Hard", 5: "Very hard"}
MOST = 400  # classes a saved plan can hold a rating for
UNFINISHED = ("W", "I")  # withdrew, incomplete


def label(score):
    """4 -> "4 Hard"."""
    return f"{score} {SCALE[score]}"


def classes(history):
    """Each class once, newest first: dict(course, term, grade, state). state is done, now or unfinished.

    A class taken twice counts as finished once any try is over. The newest try gives the quarter and grade.
    """
    found = {}
    for row in sorted(history, key=lambda h: -term_rank(h.get("term"))):
        state = ("now" if row.get("status") == "in_progress" else "unfinished" if row.get("grade") in UNFINISHED else "done")
        item = found.setdefault(row["course"], dict(course=row["course"], term=row.get("term"), grade=row.get("grade"), state=state))
        if state == "done":
            item["state"] = "done"
    return list(found.values())


def summary(rows, ratings):
    """dict(rated, total, easiest, hardest) for finished classes. The lists are empty when all ratings are the same."""
    done = [r["course"] for r in rows if r["state"] == "done"]
    scores = {c: ratings[c]["score"] for c in done if c in ratings}
    low, high = (min(scores.values()), max(scores.values())) if scores else (0, 0)
    pick = lambda n: [c for c, s in scores.items() if s == n] if low != high else []  # noqa: E731
    return dict(rated=len(scores), total=len(done), easiest=pick(low), hardest=pick(high), low=low, high=high)


def note(score, today=None):
    """A saved rating with the day it was made."""
    return dict(score=int(score), on=(today or dt.date.today()).isoformat())


def keep(ratings, history):
    """The ratings of classes the student still lists. A class taken off My grades takes its rating with it."""
    there = {h["course"] for h in history}
    return {c: r for c, r in ratings.items() if c in there}


def check(ratings):
    """None when saved ratings are valid, else a plain sentence."""
    bad = "That saved plan has course ratings this app can't read."
    if not isinstance(ratings, dict) or len(ratings) > MOST:
        return bad
    for code, item in ratings.items():
        if not code.strip() or len(code) > 16 or not isinstance(item, dict) or set(item) != {"score", "on"}:
            return bad
        if type(item["score"]) is not int or item["score"] not in SCALE:
            return "Course ratings go from 1 (very easy) to 5 (very hard)."
        try:
            dt.date.fromisoformat(item["on"])
        except (TypeError, ValueError):
            return bad
    return None
