"""A whole academic year of weekly schedules, built from the quarter plan.

Each quarter is solved on its own with the existing bundle solver. Courses
without known meeting times are listed instead of blocking the quarter.
Students can type in section times from Schedule Builder or paste them from
Class Search; those replace the bundled sections for that course and quarter.
"""
from __future__ import annotations

from .sections import CLASS_SEARCH, NO_ROOM, PROFESSORS
from .solver import MAX_COURSES, solve

SEASONS = ("Fall", "Winter", "Spring", "Summer")


def academic_year(fall_term, summer=False):
    """Fall 2026 -> Fall 2026, Winter 2027, Spring 2027 (and Summer 2027)."""
    season, year = fall_term.split()
    if season != "Fall":
        raise ValueError("Start an academic year with a Fall quarter.")
    start = int(year)
    terms = [f"Fall {start}", f"Winter {start + 1}", f"Spring {start + 1}"]
    if summer:
        terms.append(f"Summer {start + 1}")
    return terms


def year_of(term):
    """The Fall term that starts the academic year containing `term`."""
    season, year = term.split()
    return f"Fall {int(year) - (season != 'Fall')}"


def custom_bundles(sections):
    """Student-entered sections in the solver's bundle format."""
    bundles = []
    for index, section in enumerate(sections):
        key = section.get("id") or f"Custom {index + 1}"
        copied = section.get("copied")  # The day it was pasted from Class Search.
        meetings = [dict(kind=m.get("kind") or "Lecture", section=key, days=list(m["days"]),
                         start=m["start"], end=m["end"], location=m.get("location") or (NO_ROOM if copied else "TBA"))
                    for m in section.get("meetings", [])]
        bundle = dict(id=key, meetings=meetings, status="custom", source=CLASS_SEARCH if copied else "You entered this")
        if copied:
            bundle.update(crn=section["crn"], copied=copied, gap=bool(section.get("gap")))
        if section.get("instructor"):
            bundle["instructor"] = section["instructor"]
        bundles.append(bundle)
    return bundles


def _complete(bundles):
    return any(b.get("status") != "incomplete" and all(
        m.get("days") and m.get("start") is not None and m.get("end") is not None
        for m in b.get("meetings", [])) for b in bundles)


def merged(term, offerings, custom):
    """A quarter's sections by course. Times the student typed in replace the posted ones."""
    found = dict(offerings.get(term, {}))
    for code, sections in (custom.get(term) or {}).items():
        if sections:
            found[code] = custom_bundles(sections)
    return found


def quarter(term, courses, offerings, custom, blocked, preferences, pins):
    """Solve one quarter. Untimed courses are reported, not dropped."""
    merged_now = merged(term, offerings, custom)
    timed = [c for c in courses if _complete(merged_now.get(c, []))]
    untimed = [c for c in courses if c not in timed]
    entered = sorted(c for c in timed if (custom.get(term) or {}).get(c))
    row = dict(term=term, courses=list(courses), timed=timed, untimed=untimed, custom=entered,
               status="empty" if not courses else "no_times", messages=[], options=[])
    if len(timed) > MAX_COURSES:
        row["messages"].append(f"Only the first {MAX_COURSES} classes with times were scheduled.")
        timed = timed[:MAX_COURSES]
    if not timed:
        return row
    choice = {c: name for c, name in (pins or {}).items() if c in timed}
    try:
        result = solve(timed, {c: merged_now[c] for c in timed}, blocked, preferences, limit=3,
                       instructors=choice)
    except ValueError as error:
        row.update(status="error", messages=[str(error)])
        return row
    row.update(status=result["status"], messages=row["messages"] + result["messages"],
               options=result["schedules"], found=result["found"])
    return row


def build(quarters, offerings, custom, blocked, preferences, pins, fall_term, summer=False):
    """Every quarter in one academic year plus the instructors involved."""
    terms = academic_year(fall_term, summer)
    rows = [quarter(t, quarters.get(t, []), offerings, custom, blocked, preferences,
                    (pins or {}).get(t)) for t in terms]
    names = {b.get("instructor") for row in rows for option in row["options"]
             for b in option["bundles"] if b.get("instructor") and b.get("instructor") != "TBA"}
    names.update(s.get("instructor") for sections in (offerings_for(offerings, rows)) for s in sections
                 if s.get("instructor") and s.get("instructor") != "TBA")
    professors = {n: PROFESSORS.get(n) or dict(name=n, department="", match="unverified", rmp=None,
                                               evidence=[]) for n in sorted(names)}
    return dict(year=fall_term, terms=rows, professors=professors)


def offerings_for(offerings, rows):
    """All bundles for the scheduled courses, so every instructor can be shown."""
    for row in rows:
        for code in row["timed"]:
            yield offerings.get(row["term"], {}).get(code, [])
