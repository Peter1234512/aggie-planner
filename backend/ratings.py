"""RateMyProfessors links for UC Davis instructors. Link out only.

RateMyProfessors' terms forbid scraping, so the app never fetches, stores or
shows their ratings. (A student can type in a difficulty number they saw there,
kept only in their own plan: backend/professors.py.) Every instructor gets one link:

- A profile link, only when the name is in the hand-checked list in
  data/professors.v2.json for the department teaching the class.
- For a class list that only gives an initial ("A. Farris"), a likely page: the one
  UC Davis page found for that last name, initial and subject. It carries the full
  name and says to check it's the same person ("likely" in the same file).
- Otherwise a "Search RateMyProfessors" link for the name at UC Davis.

A surname alone, an initial instead of a first name, or a name on the
"uncertain" list is never a confirmed match: it gets a likely page or the search link.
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
    likely = {(subject, _short(name)): page for subject, names in data.get("likely", {}).items()
              for name, page in names.items()}
    return known, {_plain(n) for n in data.get("uncertain", [])}, likely


def _plain(name):
    text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    return " ".join(text.lower().replace(".", " ").replace("-", " ").split())


def search_url(name):
    return f"https://www.ratemyprofessors.com/search/professors/{SCHOOL_LEGACY_ID}?q={quote(name.strip())}"


def profile_url(legacy_id):
    return f"https://www.ratemyprofessors.com/professor/{legacy_id}"


def surname_only(name):
    """'Smith', 'J. Smith', 'Smith, J' or 'J. Smith Lee': not enough to know who it is."""
    first, last = _split(name)
    return not last or not any(len(w.rstrip(".")) > 1 for w in first)


def _split(name):
    """(first names, last names). One name alone, or anything after a lone initial, is a last name."""
    last, comma, first = (name or "").partition(",")
    if comma:
        return first.split(), last.split()
    words = last.split()
    if len(words) < 2:
        return [], words
    if len(words[0].rstrip(".")) == 1 and not any(len(w.rstrip(".")) == 1 for w in words[1:]):
        return words[:1], words[1:]
    if len(words[-1].rstrip(".")) == 1:  # "Smith J"
        return words[-1:], words[:-1]
    return words[:-1], words[-1:]


def _short(name):
    """'a farris' for both 'A. Farris' and the 'Farris, A' that Schedule Builder shows."""
    first, last = _split(name)
    return _plain(" ".join(first + last))


KNOWN, UNCERTAIN, LIKELY = _index()


def last_name(name):
    """'Zhang' for 'Melissa Zhang', 'Fuquene Patino' for 'J. Fuquene Patino'."""
    return " ".join(_split(name)[1]) or (name or "").strip()


def search(name, note):
    """A UC Davis search. With only an initial it looks for everyone with that last name."""
    wanted = last_name(name) if surname_only(name) else name
    return dict(name=name, status="search", url=search_url(wanted), label=SEARCH_LABEL, note=note)


def link(name, subject=None):
    """The one RateMyProfessors link for an instructor teaching `subject` (like "MAT").

    Returns name, status ("profile", "likely", "search" or "none"), url, label and a plain note.
    """
    name = (name or "").strip()
    if name.lower() in NOBODY:
        return dict(name=name or "TBA", status="none", url=None, label=None,
                    note="No instructor is listed yet.")
    key = _plain(name)
    if surname_only(name):
        page = LIKELY.get(((subject or "").upper(), _short(name)))
        if page:
            return dict(name=name, status="likely", url=profile_url(page["id"]), label=f"{page['name']} on RateMyProfessors",
                        note=f"Needs review: the class list only says {name}. The page we found is for {page['name']}, "
                             f"listed under {page['listed']} at UC Davis. Check it's the same person.")
        return search(name, "Only a last name is listed, so this searches UC Davis for it." if not _split(name)[0] else
                      f"The class list only says {name}, so this searches UC Davis for the last name. Check the department.")
    if key in UNCERTAIN:
        return search(name, "More than one professor could have this name. Check the department.")
    found = KNOWN.get(key)
    if not found:
        return search(name, "Searches UC Davis for this name. Check the department matches.")
    _, legacy, subjects, department = found
    if subject and subject.upper() not in subjects:
        return search(name, f"Our checked profile is for a {department} instructor. "
                            "Search to see if it's the same person.")
    return dict(name=name, status="profile", url=profile_url(legacy), label=PROFILE_LABEL,
                note=f"Profile checked by hand ({department}).")


def links(names, subject=None):
    """{name: link} for each distinct name, in order."""
    return {n: link(n, subject) for n in dict.fromkeys((n or "").strip() for n in names) if n}
