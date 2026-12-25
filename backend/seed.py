"""Load the local, versioned catalog and expand compact fixture meeting rows."""
import gzip
import json
from pathlib import Path

from . import prereqs

DATA = Path(__file__).resolve().parents[1] / "data"


def read(name):
    return json.loads((DATA / f"{name}.v1.json").read_text(encoding="utf-8"))


def minutes(value):
    if value is None:
        return None
    hour, minute = map(int, value.split(":"))
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise ValueError(f"Bad fixture time: {value}")
    return hour * 60 + minute


def expand(row):
    kind, section, days, start, end, room = row
    return dict(kind=kind, section=section, days=["MTWRF".index(d) for d in days],
                start=minutes(start), end=minutes(end), location=room)


def load_offerings(sections):
    return {
        term: {
            code: [{"id": key, "meetings": [expand(row) for row in rows]}
                   for key, rows in choices.items()]
            for code, choices in courses.items()
        }
        for term, courses in sections["terms"].items()
    }


DEMO = read("demo")
SECTIONS = read("sections")
OFFERINGS = load_offerings(SECTIONS)
TERMS = [f"{season} {year + int(season != 'Fall')}" for year in range(2026, 2032)
         for season in ("Fall", "Winter", "Spring", "Summer")]
CS = "computer-science-bs"


def load_catalog():
    """Retain vetted structured rules while exposing imported text for review."""
    base = read("catalog")
    # The public release carries the derived index. When present, prefer the
    # user's optional local import, including the full prerequisite wording.
    full = DATA / "ucdavis.v2.json.gz"
    path = full if full.is_file() else DATA / "ucdavis.index.v2.json.gz"
    with gzip.open(path, "rt", encoding="utf-8") as f:
        imported = json.load(f)
    courses = imported["courses"]
    prereqs.find_renamed(courses)
    for code, entry in courses.items():
        text = entry.get("prerequisiteText")
        entry["prereq"] = prereqs.latest(code) or ({"review": "Check the catalog prerequisite. " + text} if text else None)
    for code, known in base["courses"].items():
        whole = prereqs.latest(code)
        whole = whole if whole and '"review"' not in json.dumps(whole) else None
        courses[code].update({key: known[key] for key in ("prereq", "status", "note") if key in known})
        if whole:  # Every alternative the catalog lists, where the hand-written rule only asks to check them.
            courses[code]["prereq"] = whole
    from .eligibility import RULES
    for code, rule in RULES.items():
        courses[code]["prereq"] = rule
    base.update(courses=dict(sorted(courses.items())), majors=imported["majors"],
                terms=TERMS, version=imported["version"], coverage=imported["coverage"])
    return base


def availability(groups):
    return {
        "available": {term: list(rows) for term, rows in groups.items()},
        "tba": {term: [code for code, bundles in rows.items()
                       if all(any(m["start"] is None or m["end"] is None or not m["days"]
                                  for m in bundle["meetings"]) for bundle in bundles)]
                for term, rows in groups.items()},
    }


def empty_draft():
    return {
        "demo": False, "screen": "courses", "view": "calendar", "option": 0, "generated": False,
        "confirmed": False, "settings": None, "selected": None,
        "schedule": {"term": "Winter 2027", "courses": [], "blocked": [],
                     "preferences": {"later": 3, "gaps": 3, "days": 3}},
        "plan": {"history": [], "quarters": {term: [] for term in TERMS}},
    }


CATALOG = load_catalog()
