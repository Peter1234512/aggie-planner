"""Bounded weekly timetabling using whole, indivisible section bundles.

Inputs and outputs are plain data. Days are Monday=0 through Friday=4 and
times are integer minutes from local midnight. No state survives a call.
"""
from bisect import insort
from dataclasses import dataclass
from typing import NamedTuple

MAX_COURSES = 8
MAX_BLOCKS = 16
MAX_BUNDLES = 150  # A big first-year class can have dozens of labs.
MAX_MEETINGS = 8
MAX_RESULTS = 20
DEFAULT_NODES = 50_000
MAX_NODES = 250_000
WEEK = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")


class Slot(NamedTuple):
    day: int
    start: int
    end: int


def overlaps(a: Slot, b: Slot) -> bool:
    """Half-open intervals can touch at an endpoint."""
    return a.day == b.day and a.start < b.end and b.start < a.end


@dataclass(frozen=True)
class Candidate:
    course: str
    bundle_id: str
    meetings: list[dict]
    slots: tuple[Slot, ...]
    metadata: dict


def _integer(value, low, high, field):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{field} must be an integer from {low} to {high}.")


def _text(value, field):
    if not isinstance(value, str) or not value.strip() or len(value) > 120:
        raise ValueError(f"{field} must have 1–120 characters.")


def _slots(item: dict, *, block=False) -> tuple[Slot, ...]:
    """Return no slots for uncertain meetings. Blocks always need a time."""
    if not isinstance(item, dict):
        raise ValueError("Meetings and blocks must be objects.")
    if block:
        _text(item.get("label"), "Block name")
    else:
        for field in ("kind", "section", "location"):
            _text(item.get(field), f"Meeting {field}")
    days = item.get("days")
    if days is None:
        days = []
    if not isinstance(days, list) or len(days) > 5:
        raise ValueError("Use a list of up to five weekdays.")
    for day in days:
        _integer(day, 0, 4, "Weekday")
    if len(set(days)) != len(days):
        raise ValueError("Each weekday must appear only once per meeting or block.")
    start, end = item.get("start"), item.get("end")
    if start is not None:
        _integer(start, 0, 1439, "Start minute")
    if end is not None:
        _integer(end, 1, 1440, "End minute")
    if start is not None and end is not None and end <= start:
        raise ValueError("End time must be after start time.")
    if start is None or end is None or not days:
        if block:
            raise ValueError("Choose at least one weekday and both times for the block.")
        return ()
    return tuple(Slot(day, start, end) for day in sorted(days))


def validate_request(courses: list[str], blocked: list[dict], preferences: dict[str, int],
                     instructors: dict[str, str] | None = None, prefer_grading: bool = False):
    """Check user input. An empty course list is allowed in a draft."""
    if not isinstance(courses, list) or len(courses) > MAX_COURSES:
        raise ValueError(f"Choose at most {MAX_COURSES} courses.")
    for course in courses:
        _text(course, "Course")
    if len(set(courses)) != len(courses):
        raise ValueError("Choose each course only once.")
    if not isinstance(blocked, list) or len(blocked) > MAX_BLOCKS:
        raise ValueError(f"Use at most {MAX_BLOCKS} blocked times.")
    for item in blocked:
        _slots(item, block=True)
    if not isinstance(preferences, dict) or set(preferences) - {"later", "gaps", "days"}:
        raise ValueError("Use later, gaps and days for schedule preferences.")
    for key, weight in preferences.items():
        _integer(weight, 0, 5, f"Weight for {key}")
    if instructors is not None:
        if not isinstance(instructors, dict) or set(instructors) - set(courses):
            raise ValueError("Choose instructors only for the selected courses.")
        for name in instructors.values():
            _text(name, "Instructor")
            if name.lower().strip() in {"tba", "staff", "unassigned"}:
                raise ValueError("An unassigned instructor cannot be pinned.")
    if type(prefer_grading) is not bool:
        raise ValueError("The grading policy preference must be true or false.")


def _prepare(course, bundles, blackouts, instructor=None):
    """Remove unusable bundles once, before exploring any combinations."""
    if not isinstance(bundles, list) or len(bundles) > MAX_BUNDLES:
        raise ValueError(f"Expected up to {MAX_BUNDLES} bundles for {course}.")
    seen, choices = set(), []
    uncertain = 0
    reason = None
    for bundle in bundles:
        if not isinstance(bundle, dict):
            raise ValueError(f"Invalid bundle for {course}.")
        key = bundle.get("id")
        _text(key, "Bundle ID")
        if key in seen:
            raise ValueError(f"Duplicate bundle ID {key} for {course}.")
        seen.add(key)
        if instructor and bundle.get("instructor") != instructor:
            continue
        meetings = bundle.get("meetings")
        if not isinstance(meetings, list) or not 1 <= len(meetings) <= MAX_MEETINGS:
            raise ValueError(f"Each bundle must have 1–{MAX_MEETINGS} meetings.")
        parts = [_slots(meeting) for meeting in meetings]
        if not all(parts) or bundle.get("status") == "incomplete":
            uncertain += 1
            continue
        slots = tuple(slot for part in parts for slot in part)
        if any(overlaps(a, b) for i, a in enumerate(slots) for b in slots[:i]):
            reason = f"Required meetings in {key} overlap. Check the linked sections."
            continue
        hit = next(((name, b.day) for b, name in blackouts
                    if any(overlaps(a, b) for a in slots)), None)
        if hit is not None:
            name, day = hit
            reason = f"{key} overlaps “{name}” on {WEEK[day]}. Try changing the block."
            continue
        fields = ("instructor", "source", "crn", "status", "grading", "copied", "gap")
        metadata = {k: bundle[k] for k in fields if k in bundle}
        choices.append(Candidate(course, key, meetings, slots, metadata))
    return sorted(choices, key=lambda c: c.bundle_id), uncertain, reason


def _rank(selected, weights):
    week = [[] for _ in WEEK]
    for candidate in selected:
        for slot in candidate.slots:
            week[slot.day].append(slot)
    days = [sorted(day) for day in week if day]
    gaps = sum(b.start - a.end for day in days for a, b in zip(day, day[1:]))
    earliest = min(day[0].start for day in days)
    # Each utility is 0–100. The shared denominator makes weights relative.
    utility = {
        "later": max(0, min(100, (earliest - 420) * 100 / 240)),
        "gaps": max(0, 100 - gaps / 6),
        "days": 100 - (len(days) - 1) * 10,
    }
    total = sum(weights.values())
    # Round the cumulative total so point labels add up without exceeding 100.
    contributions = {}
    running = score = 0
    for key, value in utility.items():
        running += value * weights[key] / total if total else 0
        rounded = round(running, 1)
        contributions[key] = round(rounded - score, 1)
        score = rounded
    if not total:
        score = 100
    return score, contributions, {"days": len(days), "gaps": gaps, "earliest": earliest}


def solve(courses: list[str], offerings: dict[str, list[dict]], blocked: list[dict],
          preferences: dict[str, int], limit: int = 5, max_nodes: int = DEFAULT_NODES, *,
          instructors: dict[str, str] | None = None, prefer_grading: bool = False) -> dict:
    """Select one known, compatible bundle per course and retain the best k.

    'visited' counts candidate attempts in the recursion, including rejected
    candidates. 'found' counts feasible leaves, even those outside the top k.
    """
    validate_request(courses, blocked, preferences, instructors, prefer_grading)
    instructors = instructors or {}
    if not courses:
        raise ValueError("Choose at least one course to generate a schedule.")
    if not isinstance(offerings, dict):
        raise ValueError("Offerings must map course codes to bundles.")
    _integer(limit, 1, MAX_RESULTS, "Result limit")
    _integer(max_nodes, 1, MAX_NODES, "Search limit")
    weights = {"later": 1, "gaps": 1, "days": 1, **preferences}
    blackouts = [(s, item["label"]) for item in blocked for s in _slots(item, block=True)]
    domains, messages = {}, []
    missing = impossible = False
    for course in sorted(courses):
        bundles = offerings.get(course, [])
        instructor = instructors.get(course)
        options, uncertain, reason = _prepare(course, bundles, blackouts, instructor)
        domains[course] = options
        if not bundles:
            missing = True
            messages.append(f"{course} has no section data. Try a different term or remove it.")
        elif instructor and not any(row.get("instructor") == instructor for row in bundles):
            missing = True
            messages.append(f"{course} has no published section here with {instructor}. "
                            "Clear the instructor filter or change terms.")
        elif uncertain:
            missing = True
            noun = "bundle" if uncertain == 1 else "bundles"
            messages.append(f"{course} had {uncertain} {noun} excluded because required meetings are "
                            "unconfirmed. Check Schedule Builder.")
        if not options and reason:
            messages.append(f"{course} has no usable timed bundles. {reason}")
            impossible |= not uncertain

    visited = found = 0
    best = []
    chosen = []
    witness = None

    # Try the smallest domains first. IDs break all ties deterministically.
    order = sorted(courses, key=lambda course: (len(domains[course]), course))

    def visit(depth):
        nonlocal visited, found, witness
        if depth == len(order):
            found += 1
            score, contributions, metrics = _rank(chosen, weights)
            ids = tuple((item.course, item.bundle_id) for item in chosen)
            policy_count = sum(item.metadata.get("grading") is True for item in chosen)
            rank = (-policy_count if prefer_grading else 0, -score, ids)
            if len(best) < limit or rank < best[-1][0]:
                by_course = {item.course: item for item in chosen}
                result = {
                    "score": score, "contributions": contributions, "metrics": metrics,
                    "gradingCount": policy_count,
                    "bundles": [
                        {"course": course, "id": by_course[course].bundle_id,
                         **by_course[course].metadata,
                         "meetings": by_course[course].meetings} for course in courses
                    ],
                }
                insort(best, (rank, result))
                if len(best) > limit:
                    best.pop()
            return True

        for option in domains[order[depth]]:
            if visited >= max_nodes:
                return False
            visited += 1
            conflict = next(((prev, a.day) for prev in chosen
                             for a in option.slots for b in prev.slots if overlaps(a, b)), None)
            if conflict is not None:
                if witness is None:
                    prev, day = conflict
                    witness = (f"{prev.course} {prev.bundle_id} and {option.course} "
                               f"{option.bundle_id} overlap on {WEEK[day]}.")
                continue
            chosen.append(option)
            complete = visit(depth + 1)
            chosen.pop()
            if not complete:
                return False
        return True

    if not visit(0):
        status = "partial"
        messages.append("Search limit reached. Results may be incomplete. Try fewer courses.")
    elif found:
        status = "complete"
    else:
        status = "missing_data" if missing and not impossible else "infeasible"
        if witness:
            messages.append("No combination of confirmed sections fits. For example, " +
                            witness + " Try another term or remove a course.")
    return {"status": status, "visited": visited, "found": found,
            "messages": messages, "schedules": [item[1] for item in best]}
