"""Rebuild data/activities.v1.json.gz: each class's weekly lecture, discussion and lab hours.

    python -m scripts.import_activities --cache FOLDER

They come from "Learning Activities" in the General Catalog's subject pages, read the same
polite way as scripts/import_catalog.py. Needs requirements-import.txt.
"""
import argparse
import datetime as dt
import gzip
import json
import re
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "activities.v1.json.gz"
NAMES = {"Laboratory": "Lab", "Discussion/Laboratory": "Discussion/lab", "Laboratory/Discussion": "Discussion/lab",
         "Lecture/Laboratory": "Lecture/lab", "Lecture/Lab": "Lecture/lab",
         "Discussionn": "Discussion"}  # The catalog's own typo, under MAT 108.


def _text(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def activities(page):
    """{'STA 013': [('Lecture', 3.0), ('Discussion', 1.0)]} from a catalog subject page."""
    result = {}
    for block in page.split('<div class="courseblock">')[1:]:
        code = re.search(r"detail-code[^>]*>\s*<b>([^<]+)</b>", block)
        listed = re.search(r"Learning Activities:\s*</em>(?:</span>)?(.*?)(?:</li>|<br/?>|</div>)", block, flags=re.S)
        if not code or not listed:
            continue
        parts = re.findall(r"([A-Z][A-Za-z/ -]*?) (\d+(?:\.\d+)?) hour\(s\)", _text(listed[1]))
        if parts and not re.search(r"\bor\b|\d-\d", _text(listed[1])):  # Choices and ranges settle nothing.
            result[_text(code[1])] = [(NAMES.get(name, name), float(hours)) for name, hours in parts]
    return result


def main():
    from scripts.import_catalog import BASE, SUBJECTS, YEAR, Source, indices

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache", required=True, type=Path, help="Folder that keeps the catalog pages")
    parser.add_argument("--offline", action="store_true", help="Use a complete cache without making requests")
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    with gzip.open(ROOT / "data" / "ucdavis.index.v2.json.gz", "rt", encoding="utf-8") as source:
        catalog = json.load(source)["courses"]
    source = Source(args.cache, args.offline)
    subjects, _, _ = indices(source)
    source.fetch(subjects)
    courses = {}
    for path in subjects:
        courses.update({c: rows for c, rows in activities(source.read(path)).items() if catalog.get(c, {}).get("undergraduate")})
    data = dict(version=1, year=YEAR, source=BASE + SUBJECTS, checked=dt.date.today().isoformat(), courses=dict(sorted(courses.items())))
    OUT.write_bytes(gzip.compress(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), mtime=0))
    print(f"{len(courses)} undergraduate classes, {OUT.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
