"""The unit counter: units done, planned and still needed for the major, GE and the whole degree.

It adds up nothing new. Each counter reads rows the plan check already made
(routes.audit): the major's catalog unit minimum, the 52 units of topical breadth and
the 180-unit ledger. Units still needed are never below zero, and a class you're taking
now counts as planned until it has a grade.

One class can count for the major and for GE, so those two can add up to more than the
total, which counts each class once.
"""
from __future__ import annotations

from .breadth import CORE, TOP


def _counter(key, name, target, done, planned, source=None):
    return dict(id=key, name=name, target=target, done=done, planned=planned,
                need=max(0, target - done - planned), source=source, notes=[])


def _open(rows):
    """Rows whose target isn't reached by finished and planned classes."""
    return [r for r in rows if r["completed"] + r["planned"] < r["target"]]


def major(evaluation):
    """The major's units, or None when the app has no unit minimum for the major."""
    rows = [r for r in evaluation["requirements"] if r["area"] == "major"]
    row = next((r for r in rows if r["id"] == "major-units"), None)
    if not row:
        return None
    out = _counter("major", "Major", row["target"], row["completed"], row["planned"], row["source"])
    missing = [r["label"] for r in rows if r is not row and r["status"] == "remaining"]
    if missing and not out["need"]:
        out["notes"].append("Enough units, but these still need classes: " + ", ".join(missing) + ".")
    if out["need"] and not missing:
        out["notes"].append("Every required class is covered, but the units fall short of the catalog's minimum. "
                            "Ask an advisor if exam credit or a substitute class counts.")
    return out


def ge(evaluation):
    """Topical breadth units, with the areas and skills (core literacies) still open."""
    rows = {r["id"]: r for r in evaluation["breadth"]["rows"]}
    posted = rows.get("ge-cert")
    if "ge-topical" not in rows:  # A posted IGETC or similar covers GE.
        out = _counter("ge", "GE", 0, 0, 0, posted and posted["source"])
        out["notes"].append(f"{posted['label'] if posted else 'Your transfer record'} covers lower-division GE. "
                            "Writing and history rules are checked separately.")
        return out
    row = rows["ge-topical"]
    out = _counter("ge", "GE", row["target"], row["completed"], row["planned"], row["source"])
    areas = [rows["ge-" + a.lower()] for a in TOP if "ge-" + a.lower() in rows]
    skills = [rows["ge-" + s.lower()] for s in CORE if "ge-" + s.lower() in rows]
    open_areas, open_skills = _open(areas), _open(skills)
    out["notes"].append(f"Big areas covered: {len(areas) - len(open_areas)} of {len(areas)}. "
                        f"Skills covered: {len(skills) - len(open_skills)} of {len(skills)}.")
    out["open"] = [r["label"] for r in open_areas + open_skills]
    if out["open"]:
        out["notes"].append("Still open: " + ", ".join(out["open"]) + ".")
    return out


def everything(evaluation, target=180):
    ledger = evaluation["ledger"]
    return _counter("all", "All together", target, ledger["earned"], ledger["inProgress"] + ledger["planned"])


def shared(evaluation):
    """Classes in both the major counter and the GE counter."""
    counted = {r["id"]: set(r["counted"]) for r in evaluation["requirements"] + evaluation["breadth"]["rows"]}
    return sorted(counted.get("major-units", set()) & counted.get("ge-topical", set()))


def counters(evaluation):
    """The counters to show, in order. The major is left out when its minimum isn't known."""
    return [c for c in (major(evaluation), ge(evaluation), everything(evaluation)) if c]
