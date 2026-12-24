"""Add sections from Class Search pages that a person saved in their own browser.

The Registrar's Class Search is public but turns programs away, so nothing here
contacts it. Someone searches one quarter there, saves the results page, and this
script reads the file:

    python -m scripts.import_class_search "Winter 2027" page.html [more.html] --saved 2026-12-24

backend/class_search.py says what the list shows and how a meeting's type is worked out.
The saved page doesn't say which quarter was picked, so the quarter is typed in by hand.
"""
import argparse
import datetime as dt
import gzip
import json
import re
from html import unescape
from pathlib import Path

from backend.class_search import activities, label, teacher, times
from backend.sections import CLASS_SEARCH as SOURCE
from backend.sections import NO_ROOM

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = ROOT / "data" / "sections.v2.json"


def _text(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def subjects(page):
    """{'STA': 'Statistics'}: the names in the page's own Subject Area list."""
    return {code: name for name, code in
            (re.fullmatch(r"(.+) \(([A-Z]{3})\)", _text(o)).groups()
             for o in re.findall(r"<option[^>]*>([^<]*)", page) if re.fullmatch(r".+ \([A-Z]{3}\)", _text(o)))}


def parse(page):
    """{course: [bundle]} in the page's order, and the rows that have no public CRN."""
    found = re.search(r"Search Results:\s*(\d+)\s*CRN", _text(page))
    if not found:
        raise ValueError("This isn't a Class Search results page.")
    sections, private, rows = {}, [], 0
    for row in re.split(r"<tr\b", page)[1:]:
        if "viewCourse(" not in row:
            continue
        cells = re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", row, flags=re.S)
        if len(cells) != 6:
            raise ValueError(f"Expected 6 columns, found {len(cells)}: {_text(row)[:120]}")
        rows += 1
        crn, when = _text(cells[0]).split(" ", 1)
        course, letter = _text(cells[1]), _text(cells[2]).split()[0]
        name = _text(re.sub(r"<em>.*?</em>", "", cells[4], flags=re.S))
        if not re.fullmatch(r"\d{5}", crn):  # "@": you ask the department for the CRN.
            private.append(course)
            continue
        if not re.fullmatch(r"[A-Z]{3} \d{3}[A-Z]{0,2}", course):
            raise ValueError(f"Unexpected course {course!r}")
        section = letter if letter != "-" else f"CRN {crn}"
        bundle = sections.setdefault(crn, dict(course=course, id=section, crn=crn, instructor=teacher(name),
                                               source=SOURCE, status="published", meetings=[]))
        if (bundle["course"], bundle["id"]) != (course, section):
            raise ValueError(f"CRN {crn} is listed for two sections")
        days, start, end = times(when)
        bundle["meetings"].append(dict(kind="Class", section=section, days=days, start=start, end=end,
                                       location=NO_ROOM if days else "TBA"))
        if not days:
            bundle["status"] = "incomplete"
    if rows != int(found[1]):
        raise ValueError(f"The page says {found[1]} rows, but {rows} were read. Save the whole page again.")
    courses = {}
    for bundle in sections.values():
        courses.setdefault(bundle.pop("course"), []).append(bundle)
    return courses, private


# ---- Joining the sections the app already has
def _when(bundle):
    return sorted((m["days"], m["start"] or 0, m["end"] or 0) for m in bundle["meetings"])


def merge(have, new):
    """The new sections, keeping a department's own entry (with rooms and full names) when its times still match.

    A course on the page replaces the course's old list. Returns the courses and a line for each surprise.
    """
    merged, said = dict(have), []
    for course, bundles in new.items():
        old = {b["crn"]: b for b in have.get(course, [])}
        rows = []
        for bundle in bundles:
            known = old.pop(bundle["crn"], None)
            same = known and _when(known) == _when(bundle)
            if known and not same:
                said.append(f"{course} CRN {bundle['crn']}: times changed")
            rows.append(known if same else bundle)
        said += [f"{course} CRN {crn}: no longer listed" for crn in old]
        merged[course] = rows
    return merged, said


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("term", help='The quarter that was searched, like "Winter 2027"')
    parser.add_argument("pages", nargs="+", type=Path, help="Saved Class Search results pages")
    parser.add_argument("--saved", type=dt.date.fromisoformat, default=dt.date.today(), help="Day the pages were saved")
    parser.add_argument("--sections", type=Path, default=SECTIONS)
    args = parser.parse_args()
    snapshot = json.loads(args.sections.read_text(encoding="utf-8"))
    if args.term not in snapshot["terms"]:
        parser.error(f"Use one of {', '.join(snapshot['terms'])}")
    with gzip.open(ROOT / "data" / "ucdavis.index.v2.json.gz", "rt", encoding="utf-8") as source:
        catalog = json.load(source)["courses"]

    new, names, skipped, arranged = {}, {}, set(), set()
    for path in args.pages:
        page = path.read_text(encoding="utf-8", errors="strict")
        found, private = parse(page)
        names.update(subjects(page))
        arranged |= {c for c in private if catalog.get(c, {}).get("undergraduate")}
        for course, bundles in found.items():
            if catalog.get(course, {}).get("undergraduate"):
                new[course] = bundles
            else:
                skipped.add(course)
        print(f"{path.name}: {sum(map(len, found.values()))} sections of {len(found)} courses. "
              f"No public CRN: {', '.join(sorted(set(private))) or 'none'}")
    print("Not undergraduate courses in the catalog, left out:", ", ".join(sorted(skipped)) or "none")

    for course, bundles in new.items():
        label(bundles, activities().get(course))
    vague = sorted({c for c, x in new.items() for b in x if len(b["meetings"]) > 1 for m in b["meetings"] if m["kind"] == "Class"})
    print("More than one meeting and no type:", ", ".join(vague) or "none")

    courses, said = merge(snapshot["terms"][args.term], new)
    snapshot["terms"][args.term] = courses
    print("\n".join(said) or "Nothing the app had was changed.")
    crns = [b["crn"] for bundles in courses.values() for b in bundles]
    if len(crns) != len(set(crns)):
        raise ValueError(f"Duplicate CRN in {args.term}")
    saved = snapshot.setdefault("classSearch", {}).setdefault(args.term, {})
    for subject in {c.split()[0] for c in new}:
        saved[subject] = args.saved.isoformat()
        snapshot.setdefault("subjects", {})[subject] = names.get(subject, subject)
    # Offered, but you ask the department for the CRN. Without this they'd look like they aren't offered.
    fresh = {c.split()[0] for c in new}
    before = snapshot.setdefault("arranged", {}).get(args.term, [])
    snapshot["arranged"][args.term] = sorted(arranged | {c for c in before if c.split()[0] not in fresh})
    args.sections.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{args.term}: added or refreshed {sum(map(len, new.values()))} sections of {len(new)} courses.")


if __name__ == "__main__":
    main()
