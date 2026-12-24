"""Build the verified, term-specific section snapshot from public UC Davis schedules."""
import argparse
import json
import re
from html import unescape
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
CLASS_SEARCH = "https://registrar-apps.ucdavis.edu/courses/search/index.cfm"
MATH = "https://www.math.ucdavis.edu/undergrad/courses/current-course-offerings?term="
TERMS = {"Fall 2026": "202610", "Winter 2027": "202701"}
EDU = "https://education.ucdavis.edu/sites/main/files/file-attachments/undergrad_"
STARTUP = "https://startup.ucdavis.edu/courses/"


def meeting(kind, section, weekdays, start, end, location):
    return dict(kind=kind, section=section, days=["MTWRF".index(d) for d in weekdays],
                start=start, end=end, location=location or "TBA")


def math_time(value):
    """The department prints the meridiem once, after the end time."""
    match = re.fullmatch(r"([MTWRF]+) (\d{3,4})-(\d{3,4})\s*([AP]M)", value.replace(":", ""))
    if not match:
        raise ValueError(f"Unrecognized meeting time {value!r}")
    weekdays, start, end, am_pm = match.groups()

    def minute(clock):
        hour, minute = int(clock[:-2]), int(clock[-2:])
        if not 1 <= hour <= 12 or not 0 <= minute < 60:
            raise ValueError(f"Invalid clock time {clock}")
        return (hour % 12 + (12 if am_pm == "PM" else 0)) * 60 + minute

    a, b = minute(start), minute(end)
    if a > b:  # e.g. 1150-0100 PM
        a -= 720
    if not 0 <= a < b <= 1440 or b - a > 240:
        raise ValueError(f"Ambiguous time {value}")
    return weekdays, a, b


def parse_math(document, term):
    # The source occasionally omits closing tr tags. Start each row at a new tr.
    if f"Undergraduate Courses, {term}" not in document:
        raise ValueError(f"Wrong or missing math schedule for {term}")
    table = document.split(f"Undergraduate Courses, {term}", 1)[1].split("</table>", 1)[0]
    result = {}
    bundle = None
    for row in re.split(r"<tr\b[^>]*>", table, flags=re.I):
        raw = re.findall(r"<td\b[^>]*>(.*?)</td>", row, flags=re.I | re.S)
        cells = [" ".join(unescape(re.sub(r"<[^>]*>", "", c)).split()) for c in raw]
        if not cells:
            continue
        if len(cells) == 8:
            crn, key, _, name, _, _, room, times = cells
            bundle = None
            if crn.upper().startswith("CANCEL") or not crn:
                continue
            if not re.fullmatch(r"\d{5}", crn) or not re.fullmatch(r"MAT-\w+ - \w+", key):
                raise ValueError(f"Unexpected section {cells}")
            course, section = key.replace("MAT-", "MAT ").split(" - ")
            if ", " in name:
                last, first = name.split(", ", 1)
                name = f"{first} {last}"
            bundle = dict(id=section, crn=crn, instructor=name or "TBA",
                          source=MATH + TERMS[term], status="published", meetings=[])
            result.setdefault(course, []).append(bundle)
            kind = "Lab" if course == "MAT 022AL" else "Lecture"
        elif bundle is None:
            continue
        elif len(cells) == 5 and not any(cells[:3]):
            room, times = cells[-2:]
            if not times and not room:  # display spacer under single-meeting sections
                continue
            kind = "Lab" if course in {"MAT 019A", "MAT 019B", "MAT 019C", "MAT 027A"} else "Discussion"
        elif cells == ["", "", "", "TBA"]:
            room, times, kind = "TBA", "TBA", "Linked meeting"
        else:
            raise ValueError(f"Unexpected linked section {cells}")
        when = math_time(times) if times and times != "TBA" else ("", None, None)
        bundle["meetings"].append(meeting(kind, section, *when, room))
    if not result:
        raise ValueError("No math rows imported")
    for bundle in result.get("MAT 111", []):
        if len(bundle["meetings"]) == 1:
            bundle["status"] = "incomplete"
            bundle["meetings"].append(meeting("Paper/discussion", bundle["id"], "", None, None, "TBA"))
    return result


# Hand-transcribed from the school's public undergraduate schedule PDFs. Preserve
# surname-only instructor labels verbatim. Do not guess a full identity from them.
WINTER_EDU = """
39958 001 001 Mattingly MW 1610 1800 Wellman 2
20303 050 001 Winn MW 1000 1150 TLC 1215
20321 100 002 Rusoja TR 1210 1330 Temporary Classroom 3
20320 100 001 Mattingly TR 1030 1150 Temporary Classroom 3
20323 110 001 Beno MW 1000 1150 Wellman 126
20324 110 002 Albano MW 1210 1400 TLC 2215
20325 110 003 Sullivan MW 1410 1600 TLC 2215
39959 110 004 Carter_Ching MW 1610 1800 Olson 206
20326 115 001 Towers MW 0800 0950 Temporary Classroom 3
20327 115 002 Beno MW 1210 1400 Temporary Classroom 3
20330 119 A01 Welsh T 1510 1600 Temporary Classroom 1
39971 119 A02 Welsh R 1510 1600 Temporary Classroom 1
39961 120 002 Espinoza MW 1410 1600 Wellman 106
20331 120 001 Beno MW 1610 1800 TLC 2215
20332 122 001 Mattingly MW 1410 1600 Temporary Classroom 3
20333 130 001 Cuellar MW 1000 1150 Temporary Classroom 3
20334 150 001 TBA MW 1510 1700 Hart 1150
20338 155 A01 Blanco MW 1610 1800 Temporary Classroom 3
"""

SPRING_EDU = """
38631 081 001 Bettis W 1410 1600 EPHSCI 1317
38632 081 002 Mendle F 0900 1050 EPHSCI 1317
38643 100 001 Montano TR 1340 1500 Temporary Classroom 3
38644 100 002 Patterson TR 1510 1630 TLC 1215
38647 110 003 Martin MW 1210 1400 TLC 2215
38648 110 004 Carter_Ching MW 1410 1600 Wellman 126
38645 110 001 Mattingly MW 0800 0950 TLC 2215
38646 110 002 Mattingly MW 1000 1150 TLC 1010
54197 121 001 Martorell MW 1210 1400 Temporary Classroom 3
54198 122 001 Uchikoshi_Tonkovich MW 1000 1150 Temporary Classroom 3
38656 150 001 Martinez MW 1410 1600 Shields 167
54199 150 002 Montano MW 1000 1150 Wellman 230
54200 154 001 Martinez MW 1610 1800 Wellman 119
38663 181 001 Salim R 1610 1800 EPHSCI
38664 183 001 Pinter W 0800 0950 EPHSCI
38665 185 001 Higgs MW 1410 1600 Olson 250
"""


def education(rows, source):
    def clock(value):
        return int(value[:2]) * 60 + int(value[2:])

    result = {}
    for row in rows.strip().splitlines():
        crn, course, section, instructor, days, start, end, room = row.split(maxsplit=7)
        sessions = [meeting("Class", section, days, clock(start), clock(end), room)]
        if course == "119":
            sessions[0]["kind"] = "Discussion"
            sessions.insert(0, meeting("Lecture", section, "TR", 820, 900, "Temporary Classroom 3"))
        fieldwork = course in {"081", "100", "130", "181", "183"}
        if fieldwork:
            sessions.append(meeting("Fieldwork", section, "", None, None, "TBA"))
        result.setdefault("EDU " + course, []).append(dict(
            id=section, crn=crn, instructor=instructor.replace("_", " "),
            source=EDU + source, meetings=sessions, status="incomplete" if fieldwork else "published"))
    return result


def startup():
    # CRNs identify these offerings. The announcement does not give a section code.
    result = {}
    for course, crn, name, rows in [
        ("ENG 008", "21223", "Aaron Anderson", [("Class", "MWF", 910, 960, "TBA")]),
        ("ECI 189C", "40601", "Nathan Sedlander",
         [("Lecture", "MW", 730, 810, "Bainer Hall 1503"),
          ("Discussion", "W", 820, 870, "Bainer Hall 1503")]),
    ]:
        key = "CRN " + crn
        result[course] = [dict(id=key, crn=crn, instructor=name, source=STARTUP,
                               status="published", meetings=[meeting(k, key, *m) for k, *m in rows])]
    return result


def incomplete_engineering(terms):
    # The ECE department gives two CRNs but does not assign a weekday to
    # either laboratory. Preserve that gap instead of inferring a pairing.
    terms["Fall 2026"]["EEC 189L"] = [
        dict(id=f"CRN {crn}", crn=crn, instructor="Marina Radulaski", status="incomplete",
             source="https://ece.ucdavis.edu/special-topics",
             meetings=[meeting("Lecture", f"CRN {crn}", "MW", 850, 930, "TBA"),
                       meeting("Lab", f"CRN {crn}", "", 1090, 1200, "Kemper Hall 2161")])
        for crn in ("22425", "22426")
    ]
    terms["Winter 2027"]["ECS 189G"] = [
        dict(id="CRN 19982", crn="19982", instructor="TBA", status="incomplete",
             source="https://cs.ucdavis.edu/course-special-topics",
             meetings=[meeting("Class", "CRN 19982", "", None, None, "TBA")])
    ]


def keep_class_search(old, snapshot):
    """Carry over what scripts/import_class_search.py added, so a rebuild from the departments doesn't lose it."""
    for term, courses in old["terms"].items():
        for course, bundles in courses.items():
            if any(b["source"] == CLASS_SEARCH for b in bundles):
                snapshot["terms"].setdefault(term, {})[course] = bundles
    for key in ("classSearch", "subjects", "arranged"):
        if key in old:
            snapshot[key] = old[key]
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", type=Path, help="Directory with 202610.html and 202701.html")
    parser.add_argument("--output", type=Path, default=ROOT / "data/sections.v2.json")
    args = parser.parse_args()
    terms = {}
    for term, code in TERMS.items():
        if args.offline:
            html = (args.offline / f"{code}.html").read_text(encoding="utf-8")
        else:
            with urlopen(MATH + code, timeout=30) as response:
                html = response.read().decode("utf-8")
        terms[term] = parse_math(html, term)
    terms["Winter 2027"].update(education(WINTER_EDU, "202701_schedule_1.pdf"))
    terms["Winter 2027"].update(startup())
    terms["Spring 2027"] = education(SPRING_EDU, "202703_schedule_0.pdf")
    incomplete_engineering(terms)
    snapshot = dict(version=2, year="2026–27", terms=terms)
    current = ROOT / "data/sections.v2.json"
    if current.is_file():
        snapshot = keep_class_search(json.loads(current.read_text(encoding="utf-8")), snapshot)
    for term, courses in terms.items():
        crns = [b["crn"] for bundles in courses.values() for b in bundles]
        if len(crns) != len(set(crns)):
            raise ValueError(f"Duplicate CRN in {term}")
        print(term, len(courses), "courses,", len(crns), "bundles")
    args.output.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
