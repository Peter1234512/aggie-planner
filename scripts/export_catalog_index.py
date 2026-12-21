"""Produce an offline factual index from the local General Catalog import."""

import argparse
import gzip
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FULL = ROOT / "data" / "ucdavis.v2.json.gz"
INDEX = ROOT / "data" / "ucdavis.index.v2.json.gz"

# Keep only explicit course IDs. Require a threshold to immediately follow
# its course ID, with no attempt to infer rules from a nearby free-form GPA.
MENTION = re.compile(r"\b([A-Z]{3} [0-9]{3}[A-Z0-9]{0,2})\b(?: ([A-D][+-]?) or (?:better|higher)\b)?")
TERMS = {
    "placement": r"\bplacement\b",
    "permission": r"\b(?:permission|consent|approval)\b",
    "class standing": r"\bstanding\b",
    "concurrent enrollment": r"\bconcurrent(?:ly)?\b",
    "prior experience": r"\bexperience\b",
    "secondary school preparation": r"\bhigh school\b",
    "writing placement": r"\b(?:ELWR|entry.level writing)\b",
}
FIELDS = {
    "title", "units", "maxUnits", "unitsText", "variableUnits", "aliases", "aliasReview",
    "crossListingReview", "semester", "effectiveFrom", "unavailableFrom", "source",
    "additionalSources", "year", "status", "undergraduate",
}
PROGRAM_FIELDS = {"id", "college", "degree", "title", "year", "status", "source", "admissionStatus"}


def summary(value, *, credit=False):
    """List mentions, including legacy codes. Never infer AND, OR or equivalence."""
    if not value:
        return ""
    references = []
    for code, grade in MENTION.findall(value):
        item = f"{code} (≥ {grade})" if grade and not credit else code
        if item not in references:
            references.append(item)
    parts = ["Course references include " + ", ".join(references) + "."] if references else []
    if credit:
        parts.append("Check the full credit restriction in the catalog before counting units.")
    else:
        topics = [topic for topic, regex in TERMS.items() if re.search(regex, value, re.I)]
        if topics:
            parts.append("Review " + ", ".join(topics) + ".")
        parts.append("Check the full prerequisite rule and alternatives in the catalog.")
    return " ".join(parts)


def facts(course):
    """Use an allowlist for every revision so new prose fields stay private."""
    result = {k: course[k] for k in FIELDS if k in course}
    result["prerequisiteText"] = summary(course["prerequisiteText"])
    if "creditLimit" in course:
        result["creditLimit"] = summary(course["creditLimit"], credit=True)
    if "versions" in course:
        result["versions"] = [facts(v) for v in course["versions"]]
    return result


def group_name(label):
    """Retain subject and track names, removing instructional clauses in headings."""
    parts = []
    for segment in label.split(" · "):
        part = re.split(r";|[,:] +choose\b|\. Also\b| \((?:Do not|not included)\b",
                        segment, maxsplit=1, flags=re.I)[0].strip()
        if re.search(r"^(?:choose|take|complete|important|all core|five courses|six additional|and$|or$)\b",
                     part, re.I) or len(part.split()) > 8 or "…" in part:
            continue
        if part and part not in parts:
            parts.append(part)
    return " · ".join(parts) or "Course options"


def export_index(source):
    if source.get("format") == "facts-index":
        raise ValueError("Use the full catalog import as input.")
    labels, majors = {}, {}
    for key, major in source["majors"].items():
        record = {k: major[k] for k in PROGRAM_FIELDS}
        if major["admissionStatus"] == "closed":
            record["admissionNote"] = "Closed or suspended. Check the program page for current admission details."
        used = set()
        record["groups"] = []
        for i, group in enumerate(major["groups"], 1):
            title = group_name(group["label"])
            if title in used:
                title += f" · Group {i}"
            used.add(title)
            labels[key, group["label"]] = title
            record["groups"].append(dict(label=title, courses=group["courses"], status=group["status"]))
        majors[key] = record

    courses = {}
    for code, course in source["courses"].items():
        record = facts(course)
        record["groups"] = []
        for match in course["groups"]:
            ref = {"major": match["major"], "label": labels[match["major"], match["label"]]}
            if "via" in match:
                ref["via"] = match["via"]
            record["groups"].append(ref)
        courses[code] = record
    metadata = {k: source[k] for k in ("version", "year", "coverage", "audit", "sources")}
    return dict(metadata, format="facts-index", majors=majors, courses=courses)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=FULL)
    parser.add_argument("--out", type=Path, default=INDEX)
    args = parser.parse_args()
    if args.out.resolve() in {FULL.resolve(), args.source.resolve()}:
        parser.error("Choose a separate destination for the public index.")
    with gzip.open(args.source, "rt", encoding="utf-8") as handle:
        index = export_index(json.load(handle))
    raw = json.dumps(index, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    temp = args.out.with_suffix(".partial")
    temp.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
    temp.replace(args.out)
    print(f"{len(index['courses']):,} codes, {len(index['majors'])} degree entries → {args.out}")


if __name__ == "__main__":
    main()
