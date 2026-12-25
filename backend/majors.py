"""Every major's degree rules: the reviewed ones in data/rules.v2.json and the ones read from the catalog in data/majors/.

A file in data/majors/ holds one college. Its programs use the same shape, plus:

    same      {class: [versions or classes that count in its place]} for required classes
    fields    [{labels, sizes, note}]: areas where the student picks the depth, like four classes in one, three in another
    confirm   {list: text}: a list the department decides, so the app says "check" and never "done"
    accept    "total" is the units a list needs. "reach" is the upper-division units the whole major needs.

A track is written out in full. The first one is the program's own rules, so it only has a name.
"""
from pathlib import Path
import json

DATA = Path(__file__).resolve().parents[1] / "data"
RULES = json.loads((DATA / "rules.v2.json").read_text())
NAMES = {"letters": "College of Letters & Science", "engineering": "College of Engineering",
         "agriculture": "College of Agricultural & Environmental Sciences", "biology": "College of Biological Sciences",
         "management": "Graduate School of Management"}


def _read():
    programs = dict(RULES["programs"])
    for path in sorted((DATA / "majors").glob("*.json")):
        found = json.loads(path.read_text())
        for major, program in found["programs"].items():
            programs[major] = {"petition": [], **program, "checked": found["checked"],
                               "change": {**found["change"], "source": program["source"], **program.get("change", {})}}
    return programs


PROGRAMS = _read()
REVIEWED = tuple(RULES["programs"])  # Checked by hand, line by line. tests/test_all_majors.py plans every one of the others.
CHANGE = {major: p["change"] for major, p in PROGRAMS.items() if "change" in p}  # Change-of-major rules kept as data.
COLLEGE = {major: p.get("college", "engineering") for major, p in PROGRAMS.items()}
