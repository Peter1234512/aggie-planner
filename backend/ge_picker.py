"""Help a student choose their own GE classes.

For one GE area, list catalog courses that carry that designation in the chosen
quarter. UC Davis lets one course count toward one topical area (AH, SE, SS)
and one core literacy at the same time, so a "2-for-1" class is one that also
fills a still-needed area of the other kind. Those come first, then classes
with no prerequisites, then lower division. Nothing here changes the plan: the
student picks, the planner checks.
"""
from __future__ import annotations

import re

from . import breadth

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


def _used(plan):
    used = {h["course"] for h in plan.get("history", []) if h.get("status") == "in_progress"
            or h.get("grade") not in ("F", "NP", "W", "D-", "D", "D+")}
    used.update(c for codes in plan.get("quarters", {}).values() for c in codes)
    return used


def _short(text, limit=140):
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[:limit - 1].rsplit(" ", 1)[0] + "…"


def options(catalog, plan, evaluation, area, term, query="", limit=40):
    """Ranked GE choices for one area in one quarter."""
    if area not in AREAS:
        raise ValueError("Unknown GE area.")
    remaining = {code for code, row in needs(evaluation).items() if row["need"] > 0 and code in AREAS}
    used = _used(plan)
    offered = set(catalog.get("available", {}).get(term, []))
    courses = catalog["courses"]
    words = [w for w in re.split(r"\s+", query.lower().strip()) if w]
    found = []
    for code in breadth.COURSES:
        codes = breadth.designations(code, term)
        if area not in codes or code in used or SPECIAL.search(code):
            continue
        course = courses.get(code)
        if not course or course.get("undergraduate") is False or course.get("unavailableFrom"):
            continue
        units = course.get("units") or 0
        if units < 2:
            continue
        haystack = (code + " " + course.get("title", "")).lower()
        if words and not all(w in haystack for w in words):
            continue
        prereq_text = _short(course.get("prerequisiteText", ""))
        number = int(re.sub(r"\D", "", code.split()[1])[:3] or 0)
        # Only the other kind of area can be filled by the same units.
        helps = sorted(c for c in codes if c in remaining and c != area
                       and (c in TOPICAL) != (area in TOPICAL))
        found.append(dict(
            course=code, title=course.get("title", ""), units=units,
            ge=[dict(code=c, name=AREAS[c][0]) for c in codes if c in AREAS],
            helps=[dict(code=c, name=AREAS[c][0]) for c in helps],
            prereq=prereq_text, open=not prereq_text and not course.get("prereq"),
            level="upper" if number >= 100 else "lower", offered=code in offered,
            source=course.get("source"),
            _rank=(not helps, not (not prereq_text and not course.get("prereq")), number >= 100,
                   code not in offered, code not in PREFERRED, units != 4, -len(helps), code)))
    found.sort(key=lambda row: row["_rank"])
    for row in found:
        del row["_rank"]
    return dict(area=dict(code=area, name=AREAS[area][0], hint=AREAS[area][1]),
                term=term, total=len(found), options=found[:limit])
