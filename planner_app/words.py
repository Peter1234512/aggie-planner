"""Plain words for everything the app shows. No jargon on screen."""
from __future__ import annotations

import datetime as dt
import re

from backend.degree import term_rank
from backend.ge_picker import AREAS

from .engine import CATALOG, TERMS, tracks_for

CODE = re.compile(r"\b[A-Z]{2,4} \d{3}[A-Z]?\b")
SEASONS = ("Fall", "Winter", "Spring", "Summer")
SEASON_ICONS = {"Fall": ":material/eco:", "Winter": ":material/ac_unit:",
                "Spring": ":material/local_florist:", "Summer": ":material/sunny:"}
LETTERS = ["A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "D-", "F"]
OTHER_GRADES = {"P": "P (passed)", "NP": "NP (not passed)", "I": "I (incomplete)", "W": "W (withdrew)"}
TAKING_NOW = "Taking it now"
GRADE_OPTIONS = [*LETTERS, *OTHER_GRADES, TAKING_NOW]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
CORE = ("WE", "OL", "VL", "ACGH", "DD", "WC", "QL", "SL")
TOPICAL = ("AH", "SE", "SS")


def grade_label(grade):
    if grade is None:
        return TAKING_NOW
    return OTHER_GRADES.get(grade, grade)


def major_name(major_id):
    major = CATALOG["majors"].get(major_id) or {}
    return " ".join(filter(None, [major.get("title"), major.get("degree")])) or major_id or "No major yet"


def major_and_track(profile):
    """The plan's major with its track when there's more than one: "Economics A.B. (Policy)"."""
    name, choices = major_name(profile["major"]), tracks_for(profile["major"])
    picked = (profile.get("tracks") or {}).get(profile["major"])
    return f"{name} ({choices.get(picked) or next(iter(choices.values()))})" if len(choices) > 1 else name


def plan_major(profile):
    """The plan's major, and the one the student is still in while a switch waits for approval."""
    name = major_and_track(profile)
    return f"{name} (switching from {major_name(profile['now'])})" if profile.get("now") else name


def major_ids():
    return sorted(CATALOG["majors"], key=major_name)


def end(name):
    """A name at the end of a sentence. B.S. already brings its own period."""
    return name if name.endswith(".") else name + "."


def course_title(code):
    return (CATALOG["courses"].get(code) or {}).get("title", "")


def course_label(code):
    title = course_title(code)
    return f"{code} · {title}" if title else code


def units(code):
    return (CATALOG["courses"].get(code) or {}).get("units") or 0


def gpa_text(value):
    return "—" if value is None else f"{value:.2f}"


def area_name(code):
    return AREAS[code][0] if code in AREAS else code


def short_year(fall_term):
    """Fall 2026 -> 2026–27."""
    start = int(fall_term.split()[1])
    return f"{start}–{str(start + 1)[-2:]}"


def history_terms():
    """Past and current quarters a student may have taken classes in."""
    terms = []
    for year in range(2019, 2028):
        for season in SEASONS:
            label = f"{season} {year}"
            if term_rank(label) >= term_rank("Fall 2019") and term_rank(label) <= term_rank("Spring 2027"):
                terms.append(label)
    return sorted(terms, key=term_rank, reverse=True)


def quarter_name(term):
    """How Class Search names a quarter: "Winter Quarter 2027"."""
    season, year = term.split()
    return f"{season} Quarter {year}"


def future_terms(start, summers=True):
    """Planning quarters from `start` on, optionally without summers."""
    index = TERMS.index(start) if start in TERMS else 0
    return [t for t in TERMS[index:] if summers or not t.startswith("Summer")]


def minutes_text(value):
    hour, minute = divmod(int(value), 60)
    suffix = "am" if hour < 12 else "pm"
    hour = hour % 12 or 12
    return f"{hour}:{minute:02d}{suffix}" if minute else f"{hour}{suffix}"


def days_text(days):
    return ", ".join(DAYS[d] for d in sorted(days))


def join_and(items):
    """["a"] -> a, ["a", "b", "c"] -> a, b and c."""
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def over_note(over, load, goal):
    """Why a new plan has more units than the student would like: {quarter: units}. None when it doesn't."""
    if not over:
        return None
    most = max(over.values())
    where = join_and([f"{t} ({n:g})" for t, n in over.items()]) if len(over) < 4 else f"{len(over)} quarters, up to {most:g} in one"
    return (f"To graduate by {goal}, this plan goes over the {load} units you'd like in {where}. "
            f"Want to stay at {load}? Pick a later graduation quarter under **Change my goals**.")


def join_or(items):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" or {items[-1]}"


def unit_count(count):
    return f"{count:g} unit" + ("" if count == 1 else "s")


def plural(count, word, many=None):
    return f"{count} {word if count == 1 else (many or word + 's')}"


def codes(items):
    """Class codes in a sentence. The space inside a code never breaks across lines."""
    return ", ".join(c.replace(" ", "\u00a0") for c in items)


def an(word):
    """a or an, by the first letter."""
    return "an" if word[:1].upper() in "AEIOU" else "a"


def average_words(points):
    """3.0 -> 'a B'; 3.02 -> 'a little better than a B'; 3.9 -> 'a little better than an A-'."""
    from backend.credits import POINTS
    below = max((g for g in LETTERS if POINTS[g] <= points + 1e-9), key=lambda g: POINTS[g], default="F")
    article = "an" if below[0] in "AF" else "a"
    if abs(POINTS[below] - points) < 0.05:
        return f"{article} {below}"
    return f"a little better than {article} {below}"


def day_year(iso):
    """2026-12-24 -> Dec 24, 2026."""
    day = dt.date.fromisoformat(iso)
    return f"{day:%b} {day.day}, {day.year}"


def date_text(day, today=None):
    """today, tomorrow, or Mon Jan 18."""
    today = today or dt.date.today()
    if day == today:
        return "today"
    if day == today + dt.timedelta(days=1):
        return "tomorrow"
    return f"{day:%a %b} {day.day}"


def needs_first(row):
    """A failed prerequisite check in a few words: "Needs STA 108 first"."""
    codes = [c for c in dict.fromkeys(CODE.findall(row["message"])) if c != row["course"]]
    if not codes:
        return "Can't take it yet"
    return "Needs " + (" or " if "One option" in row["message"] else " and ").join(codes[:3]) + " first"


def plain_check(message):
    """A prerequisite message as one sentence: "Take MUS 003A in an earlier quarter, or get the instructor's consent."."""
    return message.replace("One option is needed. ", "").replace(". OR Or ", ", or ").replace(" OR ", " or ")


def first_lower(text):
    return text[:1].lower() + text[1:]


def first_upper(text):
    """today -> Today, Sat Dec 26 stays as it is (str.capitalize would lowercase the month)."""
    return text[:1].upper() + text[1:]
