"""Join public term schedules to a separately curated evidence index, entirely offline."""
import json
from pathlib import Path

from . import ratings

DATA = Path(__file__).resolve().parents[1] / "data"
DEPARTMENTS = {"MAT": "Mathematics", "EDU": "Education", "ECS": "Computer Science",
               "EEC": "Electrical and Computer Engineering",
               "ENG": "Engineering", "ECI": "Civil and Environmental Engineering"}


def profile(name, subject, source, index):
    """One instructor: department, evidence and a RateMyProfessors link (backend/ratings.py)."""
    department = DEPARTMENTS.get(subject, subject)
    # A surname or a duplicate profile never establishes a unique identity.
    link = ratings.link(name, subject)
    match = "matched" if link["status"] == "profile" else "unverified"
    # Education schedules list surnames only, sometimes two ("Carter Ching").
    if subject == "EDU" or ratings.surname_only(name) or name in index["uncertain"]:
        match = "uncertain"
    return dict(name=name, department=department, source=source, match=match,
                rmp=link["url"] if match == "matched" else None, link=link,
                evidence=index["evidence"].get(name, []))


def load():
    raw = json.loads((DATA / "sections.v2.json").read_text(encoding="utf-8"))
    index = json.loads((DATA / "professors.v2.json").read_text(encoding="utf-8"))
    if raw["version"] != 2 or index["version"] != 2:
        raise ValueError("Unsupported schedule or instructor snapshot")
    instructors, counts = {}, {}
    for term, courses in raw["terms"].items():
        bundles = [bundle for choices in courses.values() for bundle in choices]
        counts[term] = dict(courses=len(courses), bundles=len(bundles),
                            incomplete=sum(b["status"] == "incomplete" for b in bundles))
        for course, rows in courses.items():
            subject = course.split()[0]
            for row in rows:
                name = row.get("instructor")
                row["grading"] = False
                if not name or name.lower() in {"staff", "tba", "unassigned"}:
                    row["instructor"] = "TBA"
                    continue
                if name not in instructors:
                    instructors[name] = profile(name, subject, row["source"], index)
                instructor = instructors[name]
                if instructor["department"] != DEPARTMENTS.get(subject, subject):
                    raise ValueError(f"Disambiguate {name} before joining departments")
                row["grading"] = any(e["course"] == course and e["grading"]
                                     for e in instructor["evidence"])
    stats = dict(terms=counts, professors=len(instructors),
                 matched=sum(p["match"] == "matched" for p in instructors.values()),
                 policies=sum(bool(item["grading"]) for p in instructors.values()
                              for item in p["evidence"]))
    return raw["terms"], dict(sorted(instructors.items())), stats


REAL_OFFERINGS, PROFESSORS, SECTION_STATS = load()
