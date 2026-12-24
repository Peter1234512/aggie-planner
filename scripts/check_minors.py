#!/usr/bin/env python3
"""Plan every minor with every major the app can plan, and say what doesn't fit.

    .venv/bin/python scripts/check_minors.py                       # Every pair, a few at a time.
    .venv/bin/python scripts/check_minors.py --major data-science-bs --minor business

For each pair, a student with no classes yet gets a plan. The check passes when the plan has every class
the minor needs, each after its own prerequisites, or when the app says exactly what it couldn't place.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend import minors, routes  # noqa: E402
from backend.seed import CATALOG  # noqa: E402

MAJORS = ("computer-science-bs", "computer-science-engineering-bs", "computer-engineering-bs",
          "electrical-engineering-bs", "statistics-ab", "statistics-bs", "data-science-bs",
          "economics-ab", "mathematics-bs", "psychology-ab")
SETTINGS = dict(start="Winter 2027", graduation="Summer 2032", load=20, summers=False, breaks=[], locks=[],
                tracks={"statistics-bs": "applied"}, searchLimit=300, cap=20)


def check(pair):
    """dict(major, minor, seconds, finish, missing, unsaid, problems) for one pair."""
    major, minor = pair
    began = time.time()
    plan = dict(history=[], quarters={t: [] for t in CATALOG["terms"]}, minor=minor, currentMajor=major)
    settings = dict(SETTINGS, current=major, targets=[major], year=CATALOG["year"])
    found = routes.generate(CATALOG, plan, settings)
    out = dict(major=major, minor=minor, seconds=round(time.time() - began, 1), route=bool(found["routes"]))
    if not found["routes"]:
        return dict(out, why=found["messages"][:1])
    route = found["routes"][0]
    after = routes.evaluate_selected(CATALOG, dict(plan, quarters=route["quarters"]), major)
    rows = [r for r in after["requirements"] if r["area"] == "minor"]
    used = [t for t in CATALOG["terms"] if route["quarters"].get(t)]
    said = " ".join(map(str, [*found["messages"], *route.get("warnings", []), *route.get("messages", [])]))
    missing = [r["label"].split(": ", 1)[1] for r in rows if r["status"] == "remaining"]
    planned = {c for codes in route["quarters"].values() for c in codes}
    counted = {c for r in rows for c in r["counted"]}
    problems = [c for c in after["checks"] if c["status"] == "missing" and c["course"] in counted & planned]
    return dict(out, finish=used[-1], missing=missing, unsaid=[m for m in missing if m not in said],
                review=[r["label"].split(": ", 1)[1] for r in rows if r["status"] == "review" and r["kind"] in ("pick", "manual", "units")],
                units=next((f"{r['planned']:g}/{r['target']}" for r in rows if r["id"] == "minor-units"), ""),
                problems=[f"{p['course']}: {p['message']}" for p in problems], classes=sorted(counted))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--major", action="append", choices=MAJORS)
    parser.add_argument("--minor", action="append", choices=minors.ids())
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--json", type=Path, help="Save every result here.")
    args = parser.parse_args()
    pairs = [(a, b) for a in args.major or MAJORS for b in args.minor or minors.ids() if not minors.blocked(CATALOG, b, a)]
    with ProcessPoolExecutor(args.jobs) as pool:
        results = list(pool.map(check, pairs, chunksize=2))
    bad = [r for r in results if not r["route"] or r["unsaid"] or r["problems"]]
    if args.json:
        args.json.write_text(json.dumps(results, indent=1))
    for r in bad:
        print(r["major"], "+", r["minor"], "|", r.get("why") or r["unsaid"] or r["problems"])
    slow = sorted(r["seconds"] for r in results)
    print(f"{len(results)} pairs, {len(bad)} to fix, {sum(bool(r.get('missing')) for r in results)} say what's missing. "
          f"Typical {slow[len(slow) // 2]} s, slowest {slow[-1]} s.")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
