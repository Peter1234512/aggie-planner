"""RateMyProfessors links for UC Davis instructors. Link out only.

RateMyProfessors' terms forbid scraping, so the app never fetches, stores or
shows their ratings. (A student can type in a difficulty number they saw there,
kept only in their own plan: backend/professors.py.) Every instructor gets one link:

- A profile link, only when the name is in the hand-checked list in
  data/professors.v2.json for the department teaching the class.
- Otherwise a "Search RateMyProfessors" link for the name at UC Davis.

A surname alone, an initial instead of a first name, or a name on the
"uncertain" list is never a confirmed match: it always gets the search link.
Nothing about the student is sent anywhere; the student's browser opens the
link only when they press it.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
SCHOOL_LEGACY_ID = 1073  # University of California Davis on RateMyProfessors
SEARCH_LABEL = "Search RateMyProfessors"
PROFILE_LABEL = "RateMyProfessors profile"
NOBODY = {"", "tba", "staff", "unassigned", "the staff"}
# Subjects each hand-checked list was checked for. A same-name instructor in
# another department may be a different person, so they get a search link.
MATH = frozenset({"MAT"})
ENGINEERING = frozenset({"ENG", "EEC"})


def _index():
    data = json.loads((ROOT / "data" / "professors.v2.json").read_text(encoding="utf-8"))
    known = {}
    for name, legacy in data.get("profileIds", {}).items():
        known[_plain(name)] = (name, legacy, MATH, data.get("department", "Mathematics"))
    for name, legacy in data.get("engineeringIds", {}).items():
        known[_plain(name)] = (name, legacy, ENGINEERING, "Engineering")
    return known, {_plain(n) for n in data.get("uncertain", [])}


def _plain(name):
    text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    return " ".join(text.lower().replace(".", " ").replace("-", " ").split())


KNOWN, UNCERTAIN = _index()


def search_url(name):
    return f"https://www.ratemyprofessors.com/search/professors/{SCHOOL_LEGACY_ID}?q={quote(name.strip())}"


def profile_url(legacy_id):
    return f"https://www.ratemyprofessors.com/professor/{legacy_id}"


def surname_only(name):
    """'Smith', 'J. Smith', 'Smith, J' or 'J Smith': not enough to know who it is."""
    words = [w for w in re.split(r"[\s,]+", (name or "").strip()) if w]
    full = [w for w in words if len(w.rstrip(".")) > 1]
    return len(full) < 2


def link(name, subject=None):
    """The one RateMyProfessors link for an instructor teaching `subject` (like "MAT").

    Returns name, status ("profile", "search" or "none"), url, label and a plain note.
    """
    name = (name or "").strip()
    if name.lower() in NOBODY:
        return dict(name=name or "TBA", status="none", url=None, label=None,
                    note="No instructor is listed yet.")
    search = dict(name=name, status="search", url=search_url(name), label=SEARCH_LABEL)
    key = _plain(name)
    if surname_only(name):
        return {**search, "note": "Only a last name is listed, so this searches UC Davis for it."}
    if key in UNCERTAIN:
        return {**search, "note": "More than one professor could have this name. Check the department."}
    found = KNOWN.get(key)
    if not found:
        return {**search, "note": "Searches UC Davis for this name. Check the department matches."}
    _, legacy, subjects, department = found
    if subject and subject.upper() not in subjects:
        return {**search, "note": f"Our checked profile is for a {department} instructor. "
                                  "Search to see if it's the same person."}
    return dict(name=name, status="profile", url=profile_url(legacy), label=PROFILE_LABEL,
                note=f"Profile checked by hand ({department}).")


def links(names, subject=None):
    """{name: link} for each distinct name, in order."""
    return {n: link(n, subject) for n in dict.fromkeys((n or "").strip() for n in names) if n}
