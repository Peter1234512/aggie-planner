"""Help a student choose their own GE classes.

For one GE area, or every area at once, list catalog courses that carry a GE
designation in the chosen quarter. Searches use backend/find.py, the same
search as every other course picker. UC Davis lets one course count toward one topical area (AH, SE, SS)
and one core literacy at the same time, so a "2-for-1" class is one that also
fills a still-needed area of the other kind. Those come first, then classes
with no prerequisites, then lower division. Nothing here changes the plan: the
student picks, the planner checks.
"""
from __future__ import annotations

import re

from . import breadth, find, shared_ratings

AREAS = {
    "AH": ("Arts & Humanities", "Art, music, literature, history, philosophy, languages."),
    "SE": ("Science & Engineering", "Biology, chemistry, physics, earth science, engineering."),
    "SS": ("Social Sciences", "Psychology, sociology, economics, politics, anthropology."),
    "WE": ("Writing Experience", "Classes with a lot of writing."),
    "OL": ("Oral Skills", "Speaking, presenting, or extra writing."),
    "VL": ("Visual Literacy", "Understanding images, film, design and art."),
    "ACGH": ("American Cultures & History", "U.S. cultures, government and history."),
    "DD": ("Domestic Diversity", "Diversity within the United States."),
    "WC": ("World Cultures", "Cultures outside the United States."),
    "QL": ("Quantitative Literacy", "Working with numbers and data."),
    "SL": ("Scientific Literacy", "How science works and what it means."),
}
ANY = "ANY"
FAILED = ("F", "NP", "W", "D-", "D", "D+")
ROW_IDS = {code: "ge-" + code.lower() for code in AREAS}
TOPICAL = frozenset(("AH", "SE", "SS"))
# Independent study, internships and similar numbers are not real GE choices.
SPECIAL = re.compile(r" (09[2-9]|19[2-9]|29\d|[2-9]\d\d)[A-Z]*$")
PREFERRED = frozenset(breadth.PREFERRED)


def needs(evaluation):
    """Units still needed per GE area after completed and planned work."""
    rows = {r["id"]: r for r in evaluation.get("breadth", {}).get("rows", [])}
    result = {}
    for code, row_id in ROW_IDS.items():
        row = rows.get(row_id)
        if not row:
            continue
        done, planned, target = row["completed"], row["planned"], row["target"]
        result[code] = dict(code=code, name=AREAS[code][0], hint=AREAS[code][1], target=target,
                            done=done, planned=planned, need=max(0, target - done - planned),
                            status=row["status"], counted=row.get("counted", []))
    topical = rows.get("ge-topical")
    if topical:
        result["TOPICAL"] = dict(code="TOPICAL", name="Total topical breadth",
                                 hint="Arts & Humanities + Science & Engineering + Social Sciences together.",
                                 target=topical["target"], done=topical["completed"],
                                 planned=topical["planned"],
                                 need=max(0, topical["target"] - topical["completed"] - topical["planned"]),
                                 status=topical["status"], counted=topical.get("counted", []))
    return result


ENGLISH = "ENGLISH"
TOTAL = "TOPICAL"
TYPICAL = 4  # Most classes are 4 units. Only for "about how many classes".


def _count(code, name, hint, rows):
    """One counter from the rows breadth.evaluate made. `counted` lists the classes those rows really used."""
    target, done, planned = (sum(r[k] for r in rows) for k in ("target", "completed", "planned"))
    need = max(0, target - done - planned)
    return dict(code=code, name=name, hint=hint, target=target, done=done, planned=planned, need=need,
                classes=-(-need // TYPICAL), counted=list(dict.fromkeys(c for r in rows for c in r["counted"])),
                source=rows[0]["source"],
                # The units are there, but something about them has to be confirmed first.
                confirm=not need and any(r["status"] == "review" for r in rows))


def counters(evaluation):
    """Every type of GE with its units: the total, the three big areas, and the nine skills.

    dict(total, areas, skills, cert). A posted IGETC or Cal-GETC covers lower-division GE, so then
    there's nothing to count: `cert` names it and the rest is empty.
    """
    rows = {r["id"]: r for r in evaluation["breadth"]["rows"]}
    if "ge-topical" not in rows:
        posted = rows.get("ge-cert")
        return dict(total=None, areas=[], skills=[], cert=posted["label"] if posted else "Your transfer record",
                    source=posted["source"] if posted else breadth.G)
    # English composition is part of GE in the catalog, but each college has its own list of classes.
    english = _count(ENGLISH, "English Composition", "Two writing classes. Your college has its own list.",
                     [rows["writing-lower"], rows["writing-upper"]])
    kinds = {code: _count(code, *AREAS[code], [rows[key]]) for code, key in ROW_IDS.items()}
    return dict(total=_count(TOTAL, "All three together", "", [rows["ge-topical"]]),
                areas=[kinds[c] for c in breadth.TOP], skills=[english, *(kinds[c] for c in breadth.CORE)],
                cert=None, source=breadth.G)


def missing_writing(evaluation):
    """How many of the two English composition classes aren't done or planned."""
    return sum(r["status"] != "completed" and not r["counted"]
               for r in evaluation["breadth"]["rows"] if r["id"] in ("writing-lower", "writing-upper"))


def _used(plan):
    """Courses that already count: {code: what to tell the student}."""
    used = {}
    for h in plan.get("history", []):
        if h.get("status") == "in_progress":
            used[h["course"]] = "Taking it now"
        elif h.get("grade") not in FAILED:
            used[h["course"]] = "Already taken"
    for term, codes in plan.get("quarters", {}).items():
        for c in codes:
            used.setdefault(c, "In your plan for " + term)
    return used


def _short(text, limit=140):
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[:limit - 1].rsplit(" ", 1)[0] + "…"


_INDEX = {}


def _index(catalog):
    """Search index over every course with a GE designation in any year."""
    key = id(catalog["courses"])
    if key not in _INDEX:
        _INDEX.clear()
        courses = catalog["courses"]
        _INDEX[key] = find.Index({c: courses[c] for c in breadth.COURSES if c in courses})
    return _INDEX[key]


def area_info(area):
    if area == ANY:
        return dict(code=ANY, name="Any GE area", hint="Every class that counts for a GE area.")
    return dict(code=area, name=AREAS[area][0], hint=AREAS[area][1])


def _offered_from(course, term):
    """False once the catalog says the course is discontinued for this term."""
    gone = course.get("unavailableFrom")
    return not gone or breadth._rank(term) < breadth._rank(gone)


def options(catalog, plan, evaluation, area, term, query="", limit=40, rated=None):
    """Ranked GE choices in one quarter, for one area or for every area (ANY).

    Browsing hides classes already taken or planned. A search shows them too,
    marked, so a student who types their class always finds it. Special-study
    numbers and classes under 2 units still count, so they are listed last with
    a note instead of being left out. rated: {class: average}, to list the ones
    students rate easiest first.
    """
    if area != ANY and area not in AREAS:
        raise ValueError("Unknown GE area.")
    remaining = {code for code, row in needs(evaluation).items() if row["need"] > 0 and code in AREAS}
    from .ge_likes import base  # The online version of a class is the same class.
    used = _used(plan)
    same = {base(c, catalog["courses"]): c for c in used}
    offered = set(catalog.get("available", {}).get(term, []))
    courses = catalog["courses"]
    query = (query or "").strip()
    tiers = {code: tier for tier, code in _index(catalog).ranked(query)} if query else None
    found, elsewhere = [], []
    for code in (tiers if tiers is not None else breadth.COURSES):
        codes = [c for c in breadth.designations(code, term) if c in AREAS]
        course = courses.get(code)
        if not codes or not course or course.get("undergraduate") is False or not _offered_from(course, term):
            continue
        if area != ANY and area not in codes:
            if tiers is not None and len(elsewhere) < 5:
                elsewhere.append(dict(course=code, title=course.get("title", ""),
                                      ge=[dict(code=c, name=AREAS[c][0]) for c in codes]))
            continue
        twin = same.get(base(code, courses))
        status = used.get(code) or (twin and f"Same class as {twin}")
        if status and tiers is None:
            continue
        units = course.get("units") or 0
        special = SPECIAL.search(code) is not None
        note = ("Special study or internship: needs a faculty sponsor. Confirm GE credit with an advisor."
                if special else f"Only {units:g} unit{'s' if units != 1 else ''}." if units < 2 else "")
        prereq_text = _short(course.get("prerequisiteText", ""))
        number = int(re.sub(r"\D", "", code.split()[1])[:3] or 0)
        if area == ANY:
            helps = sorted(c for c in codes if c in remaining)
        else:
            # Only the other kind of area can be filled by the same units.
            helps = sorted(c for c in codes if c in remaining and c != area
                           and (c in TOPICAL) != (area in TOPICAL))
        is_open = not prereq_text and not course.get("prereq")
        found.append(dict(
            course=code, title=course.get("title", ""), units=units,
            ge=[dict(code=c, name=AREAS[c][0]) for c in codes],
            helps=[dict(code=c, name=AREAS[c][0]) for c in helps],
            prereq=prereq_text, open=is_open,
            level="upper" if number >= 100 else "lower", offered=code in offered,
            source=course.get("source"), special=special or units < 2, note=note,
            status=status, addable=not status,
            _rank=((tiers[code],) if tiers is not None else (),
                   special or units < 2, shared_ratings.ease(rated or {}, code), not helps, not is_open, number >= 100,
                   code not in offered, code not in PREFERRED, units != 4, -len(helps), code)))
    found.sort(key=lambda row: row["_rank"])
    for row in found:
        del row["_rank"]
    return dict(area=area_info(area), term=term, total=len(found),
                options=found if limit is None else found[:limit],
                elsewhere=elsewhere if not found else [])
