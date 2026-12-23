"""The seat watch list: classes and sections a student wants a seat in, and reminders to go look.

The app has no seat data (docs/seat-alerts.md says why), so nothing here says a seat is open and
nothing sends a message. It keeps the list, checks which watched sections fit the week, and works
out when a calendar reminder is worth having:

* The last day to add a class in Schedule Builder is the 10th day of instruction (UC Davis catalog,
  Adding & Dropping Courses; Davis Division Regulation 547). The days themselves come from
  data/calendar.v1.json, which is labeled "needs review".
* On weekends, students can sign up only from 10am to 6pm (UC Davis catalog, Registration Pass
  Times), so a reminder outside those hours is for weekdays only.

A watched class is {"term", "course", "crns"}. No CRNs means any section.
"""
import datetime as dt
import re
from zoneinfo import ZoneInfo

from . import ics
from .planb import _slots
from .solver import Slot, overlaps

ADD_SOURCE = ("https://catalog.ucdavis.edu/academic-information-policies-regulations/registration-course-load/"
              "adding-dropping-courses/")
HOURS_SOURCE = ("https://catalog.ucdavis.edu/academic-information-policies-regulations/registration-course-load/"
                "registration-pass-times/")
# Both links are on the catalog's Register for Classes page.
CLASS_SEARCH = "https://registrar-apps.ucdavis.edu/courses/search/index.cfm"
SCHEDULE_BUILDER = "https://my.ucdavis.edu/schedulebuilder/"
WAITLISTS = "https://registrar.ucdavis.edu/registration/register-for-classes/wait-lists"
# Another company's seat alerts. A plain link: we send it nothing and copy nothing from it.
COURSICLE = "https://www.coursicle.com/ucdavis/"

ADD_DAYS = 10  # The last day to add is the 10th day of instruction.
WEEKEND = (10 * 60, 18 * 60)  # When students can sign up on a Saturday or Sunday.
TIMES = (8 * 60, 10 * 60, 12 * 60, 15 * 60, 17 * 60, 20 * 60, 22 * 60)
DEFAULT = dict(items=[], times=[12 * 60, 20 * 60])
MOST = 30  # watched classes
MOST_SECTIONS = 8  # for one class
MINUTES = 10  # how long a reminder lasts on the calendar
_CRN = re.compile(r"\d{5}")


def now():
    """The time in Davis, without a zone. The server may be on another clock."""
    return dt.datetime.now(ZoneInfo(ics.TZID)).replace(tzinfo=None)


def crn(text):
    """The five digits of a CRN someone typed, or None."""
    text = re.sub(r"\s+", "", str(text or ""))
    return text if _CRN.fullmatch(text) and text.isascii() else None


def check(watch, terms, courses):
    """None when a watch list is one this app can use, else a sentence."""
    bad = "That saved plan has a watch list this app doesn't understand."
    if not isinstance(watch, dict) or not isinstance(watch.get("items"), list) or not isinstance(watch.get("times"), list):
        return bad
    if len(watch["items"]) > MOST:
        return f"The watch list holds up to {MOST} classes. Stop watching one first."
    if any(isinstance(t, bool) or t not in TIMES for t in watch["times"]):
        return bad
    seen = set()
    for item in watch["items"]:
        if not isinstance(item, dict) or not isinstance(item.get("term"), str) or not isinstance(item.get("course"), str):
            return bad
        numbers = item.get("crns")
        if (item["term"] not in terms or item["course"] not in courses or not isinstance(numbers, list)
                or len(numbers) > MOST_SECTIONS or any(not isinstance(n, str) or crn(n) != n for n in numbers)):
            return bad
        if (item["term"], item["course"]) in seen:
            return bad
        seen.add((item["term"], item["course"]))
    return None


def put(items, term, course, crns=()):
    """The list with `course` watched in `term`. Watching it again changes its sections."""
    new = dict(term=term, course=course, crns=list(dict.fromkeys(crns)))
    if any((i["term"], i["course"]) == (term, course) for i in items):
        return [new if (i["term"], i["course"]) == (term, course) else i for i in items]
    return [*items, new]


def drop(items, term, course):
    return [i for i in items if (i["term"], i["course"]) != (term, course)]


def clashes(course, bundle, chosen, blocked=()):
    """What a section of `course` overlaps in the week you picked: class codes, then busy times by name."""
    slots = _slots(bundle)
    found = [b["course"] for b in chosen if b["course"] != course and any(overlaps(a, s) for a in slots for s in _slots(b))]
    found += [item["label"] for item in blocked
              if any(overlaps(a, Slot(day, item["start"], item["end"])) for a in slots for day in item["days"])]
    return list(dict.fromkeys(found))


def last_add_day(term):
    """The 10th day of instruction, or None when we don't have the quarter's dates."""
    quarter = ics.dates(term)
    if not quarter:
        return None
    holidays = {day for day, _ in quarter["holidays"]}
    day, left = quarter["begins"], ADD_DAYS
    while True:
        if day.weekday() < 5 and day not in holidays:
            left -= 1
            if not left:
                return day
        day += dt.timedelta(days=1)


def every_day(minutes):
    """Can a student sign up at this time on a weekend too?"""
    return WEEKEND[0] <= minutes < WEEKEND[1]


def reminders(first, last, times, *, at=None):
    """One repeating reminder for each time: {minutes, first, last, weekdays, count}.

    It starts on the first day it can still ring and leaves out times with no day left.
    """
    at = at or now()
    found = []
    for minutes in sorted(set(times)):
        daily = every_day(minutes)
        days = [first + dt.timedelta(days=n) for n in range((last - first).days + 1)]
        days = [d for d in days if (daily or d.weekday() < 5)
                and dt.datetime.combine(d, dt.time(minutes // 60, minutes % 60)) > at]
        if days:
            found.append(dict(minutes=minutes, first=days[0], last=days[-1], weekdays=not daily, count=len(days)))
    return found


def calendar(term, items, rows, *, about=None, stamp=None):
    """The .ics text: one repeating event for each of `rows` (from `reminders`).

    about(item) gives one line on a watched class. The events don't mark the student as busy.
    """
    names = [i["course"] for i in items]
    shown = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
    lines = [about(i) if about else i["course"] for i in items]
    text = "\n".join([*lines, "", f"See open seats: {CLASS_SEARCH}", f"Sign up: {SCHEDULE_BUILDER}", "",
                      "Got your seat? Delete this repeating event.",
                      "Made with Aggie Course Planner, which can't see open seats itself."])
    return ics.build_reminders([dict(key=f"watch|{term}|{row['minutes']}", summary=f"Check for open seats: {shown}",
                                     description=text, minutes=row["minutes"], length=MINUTES, first=row["first"],
                                     last=row["last"], weekdays=row["weekdays"]) for row in rows],
                               name=f"Seat checks · {term}", stamp=stamp)
