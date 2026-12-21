"""Build the offline GE designation timeline from a cached General Catalog import."""

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import re

from lxml import html

if __package__:
    from . import import_catalog as catalog
else:
    import import_catalog as catalog


OUT = catalog.ROOT / "data" / "ge.v3.json.gz"
LABELS = {
    "Arts & Humanities": "AH", "Science & Engineering": "SE", "Social Sciences": "SS",
    "Writing Experience": "WE", "Oral Skills": "OL", "Visual Literacy": "VL",
    "American Cultures, Governance, & History": "ACGH", "Domestic Diversity": "DD",
    "World Cultures": "WC", "Quantitative Literacy": "QL", "Scientific Literacy": "SL",
}


def read_ge(raw):
    # Match full category names first. Some published abbreviations have
    # unmatched parentheses or an omitted letter. Never infer DL means DD.
    labels = [key for name, key in LABELS.items() if name in raw]
    odd = set(re.findall(r"\(([A-Z]{1,4})\)", raw)) - set(LABELS.values())
    review = bool(raw and (not labels or odd - {"S"} or ("S" in odd and "SS" not in labels)))
    return labels, review


def parse_page(page):
    for block in html.fromstring(page).xpath('//div[@class="courseblock"]'):
        heading = " ".join(catalog.text(span) for span in block.xpath("./h3/span"))
        code = catalog.HEADING.fullmatch(heading).group(1)
        if not 1 <= int(code.split()[1][:3]) <= 199:
            continue
        start = block.xpath('./div/p[contains(@class,"detail-prerequisite")]')
        versions = []
        for i, ul in enumerate(block.xpath(".//ul")):
            attrs = {}
            for item in ul.xpath("./li"):
                label, _, value = catalog.text(item).partition(":")
                attrs[label] = value.strip()
            effective = attrs.get("This course version is effective from, and including")
            if i and not effective:
                raise ValueError(f"Undated revision on {code}")
            ge, review = read_ge(attrs.get("General Education", ""))
            v = {"ge": ge}
            if effective:
                v["from"] = catalog.period(effective)
            if review:
                v["review"] = True
            if (i == 0 and start) or attrs.get("Prerequisite(s)"):
                v["prerequisite"] = True
            restriction = attrs.get("Enrollment Restriction(s)", "").lower().rstrip(".")
            if restriction:
                v["restricted"] = True
                if restriction in {"open to undergraduate students only", "open to undergraduates only"}:
                    v["restrictionType"] = "undergraduate"
                elif restriction.startswith(("pass one", "pass 1")):
                    v["restrictionType"] = "passes" if re.search(r"pass (?:two|2)", restriction) else "firstPass"
                else:
                    v["restrictionType"] = "review"
            if attrs.get("Credit Limitation(s)"):
                v["creditLimit"] = True
            versions.append(v)
        if not versions:
            raise ValueError(f"No version on {code}")
        versions.sort(key=lambda v: catalog.PERIODS.index(v["from"]) if "from" in v else -1)
        record = {"versions": versions}
        withdrawn = re.search(r"Starting ([^,]+), this course is no longer offered", catalog.text(block))
        if withdrawn:
            record["until"] = catalog.period(withdrawn.group(1))
        yield code, record


def build(cache, reference):
    with gzip.open(reference, "rt", encoding="utf-8") as f:
        index = json.load(f)
    if index["year"] != catalog.YEAR:
        raise ValueError("Catalog year mismatch.")
    pages = sorted(cache.glob("courses-subject-code__*.html"))
    if len(pages) != index["coverage"]["subjects"]:
        raise ValueError("Provide the complete 2026–27 import cache, including empty subject pages.")
    courses = {}
    engineering = []
    for page in pages:
        raw = page.read_text(encoding="utf-8")
        if "2026-2027 General Catalog" not in raw:
            raise ValueError(f"Wrong catalog at {page.name}")
        labels = html.fromstring(raw).xpath('//span[@class="title-college"]')
        if labels and catalog.text(labels[0]) == "College of Engineering":
            engineering.append(page.stem.split("__")[-1].upper())
        for code, record in parse_page(raw):
            if code in courses and courses[code] != record:
                raise ValueError(f"Conflicting GE versions for {code}")
            courses[code] = record
    expected = {k for k, c in index["courses"].items() if c["undergraduate"]}
    if courses.keys() != expected:
        raise ValueError(f"Course inventory mismatch {sorted(courses.keys() ^ expected)}")
    counts = Counter()
    for code, record in courses.items():
        src = index["courses"][code]
        if [v.get("effectiveFrom") for v in src.get("versions", [src])] != [
                v.get("from") for v in record["versions"]] or src.get("unavailableFrom") != record.get("until"):
            raise ValueError(f"Revision mismatch on {code}")
        versions = record["versions"]
        counts["versions"] += len(versions)
        counts["withGE"] += any(v["ge"] for v in versions)
        counts["changed"] += len({tuple(v["ge"]) for v in versions}) > 1
        counts["needsReview"] += any(v.get("review") for v in versions)
    return dict(version=3, year=catalog.YEAR, source=catalog.BASE + catalog.SUBJECTS, courses=courses,
                engineeringSubjects=engineering, coverage=dict(subjects=len(pages), courses=len(courses), **counts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--reference", type=Path, default=OUT.parent / "ucdavis.index.v2.json.gz")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    if args.out.resolve() in {args.reference.resolve(), catalog.OUT.resolve()}:
        parser.error("Choose a separate GE destination.")
    result = build(args.cache, args.reference)
    raw = json.dumps(result, sort_keys=True, separators=(",", ":")).encode()
    tmp = args.out.with_suffix(".partial")
    tmp.write_bytes(gzip.compress(raw, mtime=0, compresslevel=9))
    tmp.replace(args.out)
    print(result["coverage"])


if __name__ == "__main__":
    main()
