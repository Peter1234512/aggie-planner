"""Plan B for registration: other sections to try if the one you picked is full.

`backups` lists other sections of the same class that fit around the rest of
the schedule you picked and your busy times. The same lecture with another
discussion or lab comes first (the smallest change), then the same professor,
then the earliest start. If none fits on its own, `reshuffle` finds the best
schedule without your section and says which other classes would change.

Stand-in classes and moving a class to another quarter need the degree checks,
so planner_app/planb.py does those with the planner's own evaluation.

Section times and CRNs come from the posted schedules in data/sections.v2.json
(or times the student typed in). Seats aren't in the data, so the app can't
say which sections are open: that's checked in Schedule Builder.

`offered` is careful about what "not posted" means. The data holds a few
department pages, not the whole campus. A department counts as posted for a
quarter only when the app has at least FULL of its classes then (a full
schedule, like Math's); one or two classes usually come from a special-topics
page. A class missing from a posted department probably isn't offered that
quarter; for any other department the app doesn't know. This rule is the
app's own choice.
"""
from .sections import ARRANGED
from .solver import MAX_RESULTS, Slot, overlaps, solve

LIMIT = 3
FULL = 5


def offered(available, code, term):
    """"posted", "missing" (its department's schedule is posted without it) or "unknown"."""
    posted = available.get(term) or []
    if code in posted:
        return "posted"
    if code in ARRANGED.get(term, ()):  # Offered, but you ask the department for the CRN.
        return "unknown"
    subject = code.split()[0]
    return "missing" if sum(c.split()[0] == subject for c in posted) >= FULL else "unknown"


def _timed(meeting):
    return bool(meeting.get("days")) and meeting.get("start") is not None and meeting.get("end") is not None


def _usable(bundle):
    meetings = bundle.get("meetings") or []
    return bundle.get("status") != "incomplete" and bool(meetings) and all(_timed(m) for m in meetings)


def _slots(bundle):
    return [Slot(day, m["start"], m["end"]) for m in bundle.get("meetings", []) if _timed(m) for day in m["days"]]


def _shape(meeting):
    return (meeting.get("kind", ""), tuple(meeting.get("days", [])), meeting.get("start"), meeting.get("end"))


def _lectures(bundle):
    return sorted(_shape(m) for m in bundle.get("meetings", []) if "lec" in m.get("kind", "").lower())


def describe(bundle, current=None):
    """One section and how it differs from the one in your schedule."""
    mine = {_shape(m) for m in (current or {}).get("meetings", [])}
    lectures = _lectures(bundle)
    return dict(id=bundle.get("id", ""), crn=bundle.get("crn", ""), instructor=bundle.get("instructor") or "TBA",
                meetings=bundle.get("meetings", []),
                changed=[m for m in bundle.get("meetings", []) if _shape(m) not in mine],
                same_lecture=bool(current and lectures and lectures == _lectures(current)),
                same_professor=bool(current and bundle.get("instructor") not in (None, "TBA")
                                    and bundle.get("instructor") == current.get("instructor")),
                first=min((m["start"] for m in bundle.get("meetings", []) if _timed(m)), default=0))


def backups(course, chosen, bundles, blocked=(), limit=LIMIT):
    """(best few, how many fit, how many other sections there are) for `course`.

    chosen: the bundles of the schedule you picked (each with "course" and "id").
    bundles: every section of `course` this quarter. blocked: busy times.
    """
    current = next((b for b in chosen if b["course"] == course), None)
    taken = [s for b in chosen if b["course"] != course for s in _slots(b)]
    taken += [Slot(day, item["start"], item["end"]) for item in blocked for day in item["days"]]
    others = [b for b in bundles if not current or b.get("id") != current.get("id")]
    fits = []
    for bundle in others:
        if not _usable(bundle):
            continue
        slots = _slots(bundle)
        if any(overlaps(a, b) for i, a in enumerate(slots) for b in slots[:i]):
            continue
        if any(overlaps(a, b) for a in slots for b in taken):
            continue
        fits.append(describe(bundle, current))
    fits.sort(key=lambda f: (not f["same_lecture"], not f["same_professor"], f["first"], f["id"]))
    return fits[:limit], len(fits), len(others)


def reshuffle(course, chosen, sections, blocked=(), preferences=None, pins=None):
    """The best schedule without your section of `course`, or None.

    sections: {course: [bundles]} for every timed class in the schedule. Returns
    [(course, old section id, new section dict)] for each class that changes.
    """
    current = next((b for b in chosen if b["course"] == course), None)
    courses = [b["course"] for b in chosen]
    if not current or not courses:
        return None
    without = {c: [b for b in sections.get(c, []) if c != course or b.get("id") != current.get("id")]
               for c in courses}
    keep = {c: name for c, name in (pins or {}).items() if c in courses and c != course}
    try:
        result = solve(courses, without, list(blocked), preferences or {}, limit=MAX_RESULTS, instructors=keep)
    except ValueError:
        return None
    if not result["schedules"]:
        return None
    old = {b["course"]: b for b in chosen}

    def changes(schedule):
        return [(b["course"], old[b["course"]]["id"], describe(b, old[b["course"]]))
                for b in schedule["bundles"] if b["id"] != old[b["course"]]["id"]]

    # The fewest classes changing sections wins; the solver's order (what you like best) breaks ties.
    return min((changes(s) for s in result["schedules"]), key=len)
