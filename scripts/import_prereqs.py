#!/usr/bin/env python3
"""Read every undergraduate class's prerequisites and credit limits from the catalog.

    .venv/bin/python scripts/import_prereqs.py --cache "$cache"

It uses the same page cache and robots.txt check as scripts/import_catalog.py. Course codes
that aren't in the catalog any more are left out of a list of choices, and turned into a
"check this" rule anywhere else.
"""
import argparse
import gzip
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import import_catalog as catalog  # noqa: E402
from backend import prereqs  # noqa: E402


FIRST = re.compile(r"Pass One (?:is )?(?:restricted|open|limited)\b(?! to (?:all|upper division students|lower division students))", re.I)

OURS = {"Ask the department about an equivalent class.", "Or place into it with a placement exam.",
        "Or get the instructor's consent."}
KINDS = [("consent|approval|permission", "Needs consent. Ask the instructor or the department."),
         ("entry.level writing|subject a", "Needs the entry-level writing requirement done."),
         ("audition", "Needs an audition."), ("placement|diagnostic|qualifying score", "Needs a placement score."),
         ("standing", "Open only to some class levels. Check the catalog."),
         ("open (only )?to|only students|majors? only|restricted", "Open only to some students. Check the catalog.")]


def current(rule, courses, choice=False):
    """The rule with only classes the catalog still has. None when nothing is left of a choice."""
    if rule is None or "review" in rule:
        return rule
    if "course" in rule:
        if rule["course"] == "BIS 002":  # Short for part of BIS 002A, 002B and 002C, but the catalog doesn't say which.
            return {"review": "Ask about BIS 002, which could mean any class in that series."}
        # A cross-listed class (MAT 027A and BIS 027A) is the same class, so either one meets the rule.
        names = [rule["course"], *(courses.get(rule["course"], {}).get("aliases") or ())]
        found = [{**rule, "course": c} for c in names if c in courses and (
            c == rule["course"] or rule["course"] in (courses[c].get("aliases") or ()))]
        return prereqs._join("any", found) if found else None
    kind, parts = next(iter(rule.items()))
    kept = [current(p, courses, kind == "any") for p in parts]
    if kind == "any":
        kept = [p for p in kept if p]
        return prereqs._join("any", kept) if kept else None
    if choice and not all(kept):
        return None
    kept = [p or {"review": "Ask about " + ", ".join(sorted(named(o))) + ", which the catalog no longer lists."}
            for p, o in zip(kept, parts)]
    return prereqs._join("all", kept)


def in_our_words(rule):
    """The published file keeps the facts, not the catalog's sentences: a part nobody could read says what to look for."""
    if rule is None or "course" in rule:
        return rule
    if "review" in rule:
        text = rule["review"]
        if text in OURS or text.startswith("Ask about "):
            return rule
        codes = list(dict.fromkeys(re.findall(prereqs.CODE, text)))
        if codes:
            return {"review": "Check this part of the rule in the catalog. It mentions " + ", ".join(codes) + "."}
        return {"review": next((ours for pattern, ours in KINDS if re.search(pattern, text, re.I)),
                               "Check the rest of this rule in the catalog.")}
    kind, parts = next(iter(rule.items()))
    parts = [in_our_words(p) for p in parts]
    if kind == "all":  # Here it's needed too, not another way in.
        parts = [{"review": KINDS[0][1]} if p.get("review") == "Or get the instructor's consent." else p for p in parts]
    return prereqs._join(kind, parts)


def named(rule):
    if "course" in rule:
        return {rule["course"]}
    return set().union(*(named(p) for p in rule.get("any", rule.get("all", []))), set())


def limited_first(html):
    """Classes on a subject page whose Pass One is only for some students, by the entry for the latest quarter."""
    found = {}
    for block in re.split(r'<div class="courseblock\b', html)[1:]:
        code = re.search(r"([A-Z]{3})(?:\s|&#160;|\xa0)+(\d{3}[A-Z]*)", re.sub(r"<[^>]+>", " ", block[:1500]))
        if code:
            found[" ".join(code.groups())] = bool(FIRST.search(re.sub(r"<[^>]+>", " ", block)))
    return {code for code, limited in found.items() if limited}


def build(records, listed):
    """listed: the classes in the app's catalog. A class added since then waits for the next full import."""
    out, stats = {}, dict(classes=0, withRule=0, needReview=0, withLimit=0)
    for code, record in sorted(records.items()):
        if not record["undergraduate"] or code not in listed:
            continue
        stats["classes"] += 1
        rows = []
        for version in record.get("versions", [record]):
            text = version.get("prerequisiteText", "")
            rule, units = prereqs.parse(text)
            kept = current(rule, records)
            if rule and not kept:
                kept = {"review": text}
            kept = in_our_words(kept)
            row = [version.get("effectiveFrom") if "versions" in record else None, kept, units]
            if not rows or rows[-1][1:] != row[1:]:
                rows.append(row)
        entry = {}
        if any(r[1] or r[2] for r in rows):
            entry["needs"] = rows
            stats["withRule"] += 1
            stats["needReview"] += '"review"' in json.dumps(rows[-1][1])
        limit = {k: [c for c in v if c in records] for k, v in prereqs.credit_limits(record.get("creditLimit"), code).items()}
        limit = {k: v for k, v in limit.items() if v}
        if limit:
            entry["credit"] = limit
            stats["withLimit"] += 1
        if entry:
            out[code] = entry
    return out, stats


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=prereqs.PATH)
    args = parser.parse_args()
    source = catalog.Source(args.cache, False)
    records, first = {}, set()
    for path in catalog.indices(source)[0]:
        page = source.read(path)
        records.update(catalog.parse_subject(page, path))
        first |= limited_first(page)
    from backend.seed import CATALOG
    courses, stats = build(records, CATALOG["courses"])
    raw = json.dumps(dict(version="1.0.0", year=catalog.YEAR, source=catalog.BASE + catalog.SUBJECTS, stats=stats,
                          first=sorted(first & CATALOG["courses"].keys()),
                          courses=courses), ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    args.out.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
