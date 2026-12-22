"""Short review blocks for each class, spread across the week.

Each block is a short recall session: close your notes, write down what you remember from the
last class, then check it and fix what you missed. That combines the two study methods rated
high utility in a review of ten (Dunlosky et al., 2013): practice testing (recalling, then
checking) and distributed practice (spreading study over days). A synthesis of 317 spacing
experiments found the same: spaced sessions beat one long session, and the best gap grows the
longer you need to remember something (Cepeda et al., 2006). Repeating the blocks every week of
the quarter keeps old material coming back before the final.

The timing rules are this app's own choices, not research findings:
- One block the day after each lecture day (a Monday lecture gets a Tuesday block), at most 3 a
  class each week. A Friday lecture gets its block later that Friday, so weekends stay free.
- In the first free spot that day: in a gap between your classes, else right after your last
  class, else at the time the lecture usually starts, or the next free time after it.
- Never on top of a class (with 10 minutes to walk), a busy time or another review, and only
  between 8am and 9pm.
"""
from __future__ import annotations

DUNLOSKY = "https://doi.org/10.1177/1529100612453266"  # Psychol. Sci. Public Interest 14(1), 4-58
CEPEDA = "https://doi.org/10.1037/0033-2909.132.3.354"  # Psychological Bulletin 132(3), 354-380
WHAT = ("Close your notes. Write down what you remember from the last class, then check it and fix what "
        "you missed.")
LENGTHS = (15, 20, 30)
DAY_START, DAY_END = 8 * 60, 21 * 60
WALK = 10  # minutes between a class and a review
A_WEEK = 3
WEEKDAYS = range(5)


def _lectures(bundle):
    timed = [m for m in bundle.get("meetings", []) if m.get("days")]
    return [m for m in timed if "lec" in (m.get("kind") or "").lower()] or timed


def _free(start, length, taken):
    end = start + length
    return DAY_START <= start and end <= DAY_END and all(end <= a or start >= b for a, b in taken)


def _find(day, length, not_before, usual, classes, taken):
    """The first free start time on a day, in the order the rules above give."""
    today = sorted(classes[day])
    candidates = [c for (_, end), (start, _) in zip(today, today[1:])  # anywhere in a gap between classes
                  for c in range(end + WALK, start - WALK - length + 1, 5)]
    if today:
        candidates.append(max(end for _, end in today) + WALK)  # right after the last class
    candidates += list(range(usual, DAY_END, 5)) + list(range(usual - 5, DAY_START - 1, -5))
    return next((c for c in candidates if c >= not_before and _free(c, length, taken[day])), None)


def _days(by_day):
    """(review day, earliest start) for each lecture day, at most A_WEEK, spread out."""
    wanted = {}
    for day, (_, end) in sorted(by_day.items()):
        if day + 1 in WEEKDAYS:
            wanted[day + 1] = max(wanted.get(day + 1, DAY_START), DAY_START)
        else:  # Friday: later the same day.
            wanted[day] = max(wanted.get(day, DAY_START), end + WALK)
    days = sorted(wanted.items())
    if len(days) > A_WEEK:
        days = [days[round(i * (len(days) - 1) / (A_WEEK - 1))] for i in range(A_WEEK)]
    return days


def blocks(bundles, busy=(), *, minutes=20, where=None):
    """Review blocks for a week of chosen sections.

    bundles: the chosen sections, each {course, meetings: [{kind, days (0 = Monday), start, end}]}.
    busy: {days, start, end} times the student keeps free. Returns (placed, missing): placed are
    {course, slot, day, start, end, kind, location}; missing are (course, day) with no free spot.
    """
    if minutes not in LENGTHS:
        raise ValueError(f"Reviews are {', '.join(map(str, LENGTHS))} minutes.")
    where = where or {}
    classes = {d: [] for d in WEEKDAYS}
    taken = {d: [] for d in WEEKDAYS}
    for bundle in bundles:
        for m in bundle.get("meetings", []):
            for d in m.get("days", []):
                if d in WEEKDAYS:
                    classes[d].append((m["start"], m["end"]))
                    taken[d].append((m["start"] - WALK, m["end"] + WALK))
    for b in busy:
        for d in b.get("days", []):
            if d in WEEKDAYS:
                taken[d].append((b["start"], b["end"]))
    placed, missing = [], []
    for slot, bundle in enumerate(bundles):
        by_day = {}
        for m in _lectures(bundle):
            for d in m["days"]:
                if d in WEEKDAYS and (d not in by_day or m["start"] < by_day[d][0]):
                    by_day[d] = (m["start"], m["end"])
        if not by_day:
            continue
        usual = min(start for start, _ in by_day.values())
        for day, not_before in _days(by_day):
            start = _find(day, minutes, not_before, usual, classes, taken)
            if start is None:
                missing.append((bundle["course"], day))
                continue
            taken[day].append((start, start + minutes))
            placed.append({"course": bundle["course"], "slot": slot, "day": day, "start": start,
                           "end": start + minutes, "kind": "Review", "location": where.get(bundle["course"], "")})
    placed.sort(key=lambda r: (r["slot"], r["day"]))
    return placed, missing


def as_bundles(placed):
    """Review blocks shaped like sections, so the calendar file repeats them every week."""
    out = {}
    for r in placed:
        bundle = out.setdefault(r["course"], {"course": r["course"], "id": "", "about": WHAT, "meetings": []})
        bundle["meetings"].append({"kind": "Review", "days": [r["day"]], "start": r["start"], "end": r["end"],
                                   "location": r["location"]})
    return list(out.values())


def check(settings):
    """None when saved review settings are usable, else a sentence."""
    if not isinstance(settings, dict) or not isinstance(settings.get("on"), bool) \
            or settings.get("minutes") not in LENGTHS or not isinstance(settings.get("where"), dict) \
            or len(settings["where"]) > 20 or any(not isinstance(k, str) or not isinstance(v, str) or len(v) > 40
                                                  for k, v in settings["where"].items()):
        return "That saved plan has review settings this app doesn't understand."
    return None
