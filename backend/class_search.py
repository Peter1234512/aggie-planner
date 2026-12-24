"""Read UC Davis Class Search results that a person copied or saved. Nothing here contacts the site.

The Registrar's Class Search is public but turns programs away. A student can still
search there, select the whole page, copy it and paste it into Weekly schedule
(`read_copy`). scripts/import_class_search.py reads saved pages with the same rules.

The list shows a CRN, days, times, course, section and teacher. It leaves out the room
and which meeting is the lecture. The type comes from the weekly hours in the General
Catalog (data/activities.v1.json.gz) and stays "Class" when those don't settle it.
"""
from __future__ import annotations

import gzip
import itertools
import json
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "activities.v1.json.gz"
LONGEST = 8 * 60  # Minutes in one meeting. Anything longer means the time was misread.
CLOCK = r"\d{1,2}:\d\d\s*-\s*\d{1,2}:\d\d\s*[AP]M,\s*[MTWRFSU]+"
ROW = re.compile(rf"(?<!\d)(\d{{5}}|@)\s+(TBA|{CLOCK})\s+([A-Z]{{3}} \d{{3}}[A-Z]{{0,2}})\s+(\S+)\s+(-?\d+/-?\d+)\s+"
                 r"(.{0,300}?)\s+(?:V|\d+(?:\.\d+)?(?:\s*-\s*\d+(?:\.\d+)?)?)\s+view\b", re.S)
QUARTERS = r"(?:Fall|Winter|Spring|Summer)"
# Chrome copies the quarter you picked. A browser that copies the whole menu says nothing about which one.
PICKED = re.compile(rf"Term:\s*(Fall|Winter|Spring|Summer) Quarter (\d{{4}})(?!\s*{QUARTERS})")


def times(value):
    """'11:00 - 12:20 PM, TR' as (days, start, end). The page prints AM or PM once, after the end time."""
    if value.upper() == "TBA":
        return [], None, None
    match = re.fullmatch(r"(\d{1,2}):(\d\d)\s*-\s*(\d{1,2}):(\d\d)\s*([AP]M),\s*([MTWRFSU]+)", value)
    if not match:
        raise ValueError(f"Unrecognized meeting time {value!r}")
    h1, m1, h2, m2, half, letters = match.groups()
    if not all(1 <= int(h) <= 12 for h in (h1, h2)) or not all(int(m) < 60 for m in (m1, m2)):
        raise ValueError(f"Invalid clock time {value!r}")
    noon = 720 if half == "PM" else 0
    start, end = (int(h) % 12 * 60 + int(m) + noon for h, m in ((h1, m1), (h2, m2)))
    if start > end:  # 11:00 - 12:20 PM starts in the morning.
        start -= 720
    if not 0 <= start < end or end - start > LONGEST:
        raise ValueError(f"Ambiguous time {value!r}")
    if set(letters) & set("SU"):
        return [], None, None  # The planner's week has no Saturday or Sunday to put it on.
    return sorted({"MTWRF".index(d) for d in letters}), start, end


def teacher(value):
    """'Farris, A' as 'A. Farris', the way the page's initial reads in the app."""
    if value.lower() in {"", "the staff", "staff", "tba"}:
        return "TBA"
    last, _, first = value.partition(", ")
    if not first:
        return value
    return f"{first}. {last}" if len(first) == 1 else f"{first} {last}"


# ---- Lecture, discussion or lab, from the catalog's weekly hours
@lru_cache(maxsize=1)
def activities():
    """{'STA 013': [('Lecture', 3.0), ('Discussion', 1.0)]} for every undergraduate class whose hours are fixed."""
    with gzip.open(DATA, "rt", encoding="utf-8") as source:
        return {code: [(kind, hours) for kind, hours in rows] for code, rows in json.load(source)["courses"].items()}


def _fits(meeting, hours):
    """Fifty minutes counts as one class hour, so 80 minutes twice a week is a 3-hour lecture."""
    weekly = len(meeting["days"]) * (meeting["end"] - meeting["start"]) / 50
    return abs(weekly - hours) <= max(0.35, 0.15 * hours)


def _is_lecture(kind):
    return kind.startswith("Lecture")


def label(sections, listed):
    """Name each meeting's type when only one reading matches the catalog's hours; else leave "Class".

    Hours without a meeting, like a term paper's, may stay unused.
    """
    for section in sections:
        meetings = section["meetings"]
        if not listed or not meetings or len(meetings) > len(listed) or not all(m["days"] for m in meetings):
            continue
        readings = {tuple(k for k, _ in order) for order in itertools.permutations(listed, len(meetings))
                    if all(_fits(m, h) for m, (_, h) in zip(meetings, order, strict=True))}
        if len(readings) > 1:
            shared = _shared(section, sections)
            readings = {r for r in readings if shared in [i for i, k in enumerate(r) if _is_lecture(k)]}
        if len(readings) == 1:
            for meeting, name in zip(meetings, readings.pop(), strict=True):
                meeting["kind"] = name
            meetings.sort(key=lambda m: not _is_lecture(m["kind"]))  # The page lists them in either order.


def _when(meeting):
    return tuple(meeting["days"]), meeting["start"], meeting["end"]


def _shared(section, sections):
    """Which meeting all of A01, A02, A03… have in common, when exactly one is: that's their lecture."""
    group = [s for s in sections if s["id"][0].isalpha() and s["id"][0] == section["id"][0] and all(m["days"] for m in s["meetings"])]
    if len(group) < 2:
        return None
    every = [{_when(m) for m in s["meetings"]} for s in group]
    common = [i for i, m in enumerate(section["meetings"]) if all(_when(m) in when for when in every)]
    return common[0] if len(common) == 1 else None


# ---- A page someone copied
def read_copy(text):
    """The sections in a copied results page.

    courses: {course: [section]} in the shape Weekly schedule saves, with only the meetings that have a time.
    term: the quarter that was searched, when the copy says. listed and rows: how many rows the page
    said it had, and how many were read. untimed: courses with a section that has no weekday time.
    unread: courses with a section left out because its time made no sense. arranged: courses listed
    without a CRN. A section with a timed meeting and one without a weekday time is kept, with gap=True.
    """
    picked, count = PICKED.search(text), re.search(r"Search Results:\s*(\d+)", text)
    found, arranged, untimed, unread, rows = {}, set(), set(), set(), 0
    for crn, when, course, section, _, middle in (m.groups() for m in ROW.finditer(text)):
        rows += 1
        if crn == "@":  # You ask the department for the CRN.
            arranged.add(course)
            continue
        entry = found.setdefault(course, {}).setdefault(crn, dict(id=section if section != "-" else f"CRN {crn}", crn=crn, meetings=[]))
        cells = [c.strip() for c in re.split(r"[\t\n\r]+", middle) if c.strip()]
        name = teacher(cells[-1]) if len(cells) > 1 and ("," in cells[-1] or cells[-1].lower() == "the staff") else "TBA"
        if name != "TBA":
            entry["instructor"] = name
        try:
            days, start, end = times(" ".join(when.split()))
        except ValueError:
            entry["unread"] = True
            continue
        meeting = dict(kind="Class", days=days, start=start, end=end)
        if not days:
            entry["gap"] = True
        elif meeting not in entry["meetings"]:
            entry["meetings"].append(meeting)
    courses = {}
    for course, entries in found.items():
        seen = set()
        for entry in entries.values():
            if entry.pop("unread", False):
                unread.add(course)
                continue
            if not entry["meetings"]:
                untimed.add(course)
                continue
            if entry["id"] in seen:
                entry["id"] = f"{entry['id']} ({entry['crn']})"
            seen.add(entry["id"])
            courses.setdefault(course, []).append(entry)
    for course, sections in courses.items():
        label(sections, activities().get(course))
    return dict(courses=courses, term=f"{picked[1]} {picked[2]}" if picked else None, rows=rows, arranged=sorted(arranged),
                listed=int(count[1]) if count else None, untimed=sorted(untimed), unread=sorted(unread))
