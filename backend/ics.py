"""Calendar files (.ics) for one quarter's classes, for Google, Apple or Outlook calendars.

Each class meeting becomes one weekly event. It starts on the first day of instruction
(or the first matching weekday after it), repeats through the last day of instruction,
and skips campus holidays. Quarter dates come from data/calendar.v1.json, read from the
registrar's master calendar and labeled "needs review" there. Times are Pacific time.
Standard library only; the file follows RFC 5545.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path

from .sections import NO_ROOM

_DATA = json.loads((Path(__file__).resolve().parent.parent / "data" / "calendar.v1.json").read_text(encoding="utf-8"))
SOURCE = _DATA["source"]
STATUS = _DATA["status"]
TZID = _DATA["timezone"]
WEEKDAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]  # Meeting days count from 0 = Monday.

_VTIMEZONE = """BEGIN:VTIMEZONE
TZID:America/Los_Angeles
BEGIN:DAYLIGHT
TZOFFSETFROM:-0800
TZOFFSETTO:-0700
TZNAME:PDT
DTSTART:19700308T020000
RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU
END:DAYLIGHT
BEGIN:STANDARD
TZOFFSETFROM:-0700
TZOFFSETTO:-0800
TZNAME:PST
DTSTART:19701101T020000
RRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU
END:STANDARD
END:VTIMEZONE""".splitlines()


def dates(term):
    """First and last day of instruction and the holidays, or None when we don't have them."""
    entry = _DATA["terms"].get(term)
    if not entry:
        return None
    return {"begins": dt.date.fromisoformat(entry["instruction_begins"]),
            "ends": dt.date.fromisoformat(entry["instruction_ends"]),
            "holidays": [(dt.date.fromisoformat(h["date"]), h["name"]) for h in entry["holidays"]],
            "source": SOURCE, "status": STATUS}


def terms():
    return list(_DATA["terms"])


def file_name(term, option=None):
    slug = re.sub(r"[^a-z0-9]+", "-", term.lower()).strip("-")
    return f"uc-davis-classes-{slug}" + (f"-option-{option}" if option else "") + ".ics"


def _pacific_offset(day):
    """Hours from UTC in Davis on a date: daylight time from the second Sunday of March
    to the first Sunday of November (US rules since 2007)."""
    march = dt.date(day.year, 3, 8)
    november = dt.date(day.year, 11, 1)
    start = march + dt.timedelta(days=(6 - march.weekday()) % 7)
    end = november + dt.timedelta(days=(6 - november.weekday()) % 7)
    return -7 if start <= day < end else -8


def _until(last_day):
    """The end of the last day of instruction, in UTC, as RFC 5545 wants with a TZID start."""
    local_end = dt.datetime.combine(last_day, dt.time(23, 59, 59))
    return (local_end - dt.timedelta(hours=_pacific_offset(last_day))).strftime("%Y%m%dT%H%M%SZ")


def _local(day, minutes):
    return f"{day:%Y%m%d}T{minutes // 60:02d}{minutes % 60:02d}00"


def _escape(text):
    return (str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def _fold(line):
    """Lines longer than 75 bytes continue on the next line after a space (RFC 5545 3.1)."""
    out, current = [], b""
    for char in line:
        piece = char.encode("utf-8")
        if len(current) + len(piece) > (75 if not out else 74):
            out.append(current.decode("utf-8"))
            current = b""
        current += piece
    out.append(current.decode("utf-8"))
    return "\r\n ".join(out)


def events(term, bundles):
    """The weekly events for a quarter: one per timed meeting of each chosen section."""
    quarter = dates(term)
    if not quarter:
        raise ValueError(f"We don't have the dates for {term} yet.")
    found = []
    for bundle in bundles:
        for meeting in bundle.get("meetings", []):
            days = sorted({int(d) for d in meeting.get("days", []) if 0 <= int(d) <= 6})
            start, end = int(meeting.get("start", 0)), int(meeting.get("end", 0))
            if not days or not 0 <= start < end <= 24 * 60:
                continue
            first = quarter["begins"]
            while first.weekday() not in days:
                first += dt.timedelta(days=1)
            if first > quarter["ends"]:
                continue
            skipped = [(day, name) for day, name in quarter["holidays"]
                       if day.weekday() in days and first <= day <= quarter["ends"]]
            found.append({"course": bundle.get("course", ""), "section": bundle.get("id", ""),
                          "about": bundle.get("about", ""),
                          "crn": bundle.get("crn") or "", "instructor": bundle.get("instructor") or "",
                          "kind": meeting.get("kind", ""), "location": "" if meeting.get("location") == NO_ROOM else meeting.get("location", ""),
                          "days": days, "start": start, "end": end, "first": first,
                          "last": quarter["ends"], "skipped": skipped})
    return found


def build(term, bundles, *, title=None, stamp=None):
    """The text of an .ics file. `title(code)` gives a course's name for the description."""
    found = events(term, bundles)
    if not found:
        raise ValueError(f"None of your {term} classes have meeting times.")
    stamp = (stamp or dt.datetime.now(dt.timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Aggie Course Planner//Class schedule//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{_escape('UC Davis classes · ' + term)}",
             f"X-WR-TIMEZONE:{TZID}", *_VTIMEZONE]
    for e in found:
        name = (title(e["course"]) if title else "") or ""
        key = "|".join([term, e["course"], e["section"], e["kind"], ",".join(map(str, e["days"])), str(e["start"])])
        about = [e["about"]] if e["about"] else [  # A review block says what to do; a class says what it is.
            name, " · ".join(x for x in [f"Section {e['section']}" if e["section"] else "",
                                         f"CRN {e['crn']}" if e["crn"] else ""] if x),
            f"Instructor: {e['instructor']}" if e["instructor"] and e["instructor"] != "TBA" else ""]
        skips = ", ".join(f"{n} ({d:%b} {d.day})" for d, n in e["skipped"])
        about += [f"Every week until the last day of instruction, {e['last']:%a %b} {e['last'].day}."
                  + (f" {'Skips' if e['about'] else 'No class on'} {skips}." if skips else ""),
                  "Made with Aggie Course Planner. " + ("" if e["about"] else "Check times in Schedule Builder. ")
                  + f"Quarter dates are from the registrar's calendar ({SOURCE}) and need review."]
        lines += ["BEGIN:VEVENT",
                  f"UID:{hashlib.sha1(key.encode()).hexdigest()[:20]}@aggie-course-planner",
                  f"DTSTAMP:{stamp}",
                  f"DTSTART;TZID={TZID}:{_local(e['first'], e['start'])}",
                  f"DTEND;TZID={TZID}:{_local(e['first'], e['end'])}",
                  f"RRULE:FREQ=WEEKLY;BYDAY={','.join(WEEKDAYS[d] for d in e['days'])};UNTIL={_until(e['last'])}"]
        if e["skipped"]:
            lines.append(f"EXDATE;TZID={TZID}:" + ",".join(_local(d, e["start"]) for d, _ in e["skipped"]))
        lines += [f"SUMMARY:{_escape(' '.join(x for x in [e['course'], e['kind']] if x))}",
                  *([f"LOCATION:{_escape(e['location'])}"] if e["location"] else []),
                  f"DESCRIPTION:{_escape(chr(10).join(x for x in about if x))}",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


def build_days(entries, *, name="Due dates", stamp=None):
    """An .ics file of all-day entries: {date, summary, key, description}."""
    if not entries:
        raise ValueError("Nothing is coming up, so there's nothing to add.")
    stamp = (stamp or dt.datetime.now(dt.timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Aggie Course Planner//Due dates//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{_escape(name)}"]
    for e in entries:
        lines += ["BEGIN:VEVENT",
                  f"UID:{hashlib.sha1(e['key'].encode()).hexdigest()[:20]}@aggie-course-planner",
                  f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{e['date']:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{e['date'] + dt.timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{_escape(e['summary'])}",
                  f"DESCRIPTION:{_escape(e.get('description', ''))}",
                  "TRANSP:TRANSPARENT",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


def build_reminders(entries, *, name, stamp=None):
    """An .ics file of short repeating events that ring when they start:
    {key, summary, description, minutes, length, first, last, weekdays}. `first` must be a day it repeats on."""
    if not entries:
        raise ValueError("There are no days left for those reminders.")
    stamp = (stamp or dt.datetime.now(dt.timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Aggie Course Planner//Reminders//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{_escape(name)}",
             f"X-WR-TIMEZONE:{TZID}", *_VTIMEZONE]
    for e in entries:
        repeat = "FREQ=WEEKLY;BYDAY=" + ",".join(WEEKDAYS[:5]) if e["weekdays"] else "FREQ=DAILY"
        lines += ["BEGIN:VEVENT",
                  f"UID:{hashlib.sha1(e['key'].encode()).hexdigest()[:20]}@aggie-course-planner",
                  f"DTSTAMP:{stamp}",
                  f"DTSTART;TZID={TZID}:{_local(e['first'], e['minutes'])}",
                  f"DTEND;TZID={TZID}:{_local(e['first'], e['minutes'] + e['length'])}",
                  f"RRULE:{repeat};UNTIL={_until(e['last'])}",
                  f"SUMMARY:{_escape(e['summary'])}",
                  f"DESCRIPTION:{_escape(e['description'])}",
                  "TRANSP:TRANSPARENT",
                  "BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:PT0S", f"DESCRIPTION:{_escape(e['summary'])}", "END:VALARM",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
