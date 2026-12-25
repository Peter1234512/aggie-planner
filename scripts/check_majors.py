#!/usr/bin/env python3
"""Plan every major the app has rules for, and every track, and say what doesn't fit.

    .venv/bin/python scripts/check_majors.py                             # Every major and track, a few at a time.
    .venv/bin/python scripts/check_majors.py --major neurobiology-bs     # Every track of one major.
    .venv/bin/python scripts/check_majors.py --list > docs/majors.md     # Write the page that lists them all.

Each time, a student with no classes yet starts in Winter 2027 and wants to graduate in Spring 2030. A plan passes when
it ends in time, no quarter goes over 21 units, every class comes after its prerequisites, and every list of the major is
filled. Unit minimums the suggested classes don't reach are printed, because the student has to add a class for them.
"""
import argparse
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend import majors, routes  # noqa: E402
from planner_app import words  # noqa: E402
from planner_app.engine import CATALOG  # noqa: E402  The one with the posted sections, like in the app.

GOAL, MOST = "Spring 2030", 21


def pairs(only=None):
    """(major, track or None) for every one."""
    return [(m, t) for m in only or routes.covered() for t in routes.tracks().get(m) or [None]]


def check(pair):
    """dict(major, track, seconds, finish, most, open, late, short, why) for one plan."""
    major, track = pair
    began = time.time()
    tracks = {major: track} if track else {}
    plan = dict(history=[], quarters={t: [] for t in CATALOG["terms"]}, minor=None, currentMajor=major, tracks=tracks)
    found = routes.generate(CATALOG, plan, dict(
        start="Winter 2027", graduation=GOAL, load=16, upTo=MOST, summers=False, breaks=[], lockedTerms=[], lockedCourses=[],
        searchLimit=2000, current=major, targets=[], tracks=tracks, year=CATALOG["year"]))
    out = dict(major=major, track=track, prep=len(found["comparisons"][0]["petition"]), seconds=round(time.time() - began, 1), finish=None, most=0, quarters={}, open=[], late=[], short="",
               why=found["messages"][:1])
    if not found["routes"]:
        return out
    route = found["routes"][0]
    after = routes.evaluate_selected(CATALOG, dict(plan, quarters={t: route["quarters"].get(t, []) for t in CATALOG["terms"]}), major)
    rows = [r for r in after["requirements"] if r["id"] != "major-units"]
    minimum = next(r for r in after["requirements"] if r["id"] == "major-units")
    return dict(out, finish=route["finishTerm"], quarters=route["quarters"], most=max(route["units"].values()),
                open=[f"{r['label']}: {r['detail']}" for r in rows if r["status"] == "remaining" and r["id"] != "units"],
                late=[f"{c['course']}: {c['message']}" for c in after["checks"] if c["status"] == "missing"],
                short=f"{minimum['planned']:g}/{minimum['target']}" if minimum["planned"] < minimum["target"] else "")


def wrong(result):
    """What breaks this plan, in words, or an empty list."""
    if not result["finish"]:
        return [f"No plan that finishes: {' '.join(result['why'])}", *result["open"]]
    late = CATALOG["terms"].index(result["finish"]) > CATALOG["terms"].index(GOAL)
    return [*([f"Ends in {result['finish']}"] if late else []), *([f"A quarter has {result['most']:g} units"] if result["most"] > MOST else []),
            *result["open"], *result["late"]]


def listing():
    """docs/majors.md: every major by college, its tracks and units, its catalog page and what to confirm."""
    every = CATALOG["majors"]
    lines = ["# Majors the app can plan", "",
             f"The planner has degree rules for {len(routes.PROGRAMS)} of the {len(every)} majors in the 2026–27 catalog. Each name links to the page "
             "the rules come from. This list is written by `scripts/check_majors.py --list`.", "",
             "Every plan is an estimate: **confirm the last column with an advisor**. \"Needs an OK\" means the department decides which "
             "classes count, so the app suggests some and says *check*. The catalog doesn't have the rules for changing into a major, so except "
             "for the eight majors with checked rules, the app marks those *needs review*."]
    for college in sorted(majors.NAMES.values()):
        lines += ["", f"## {college}", "", "| Major | Tracks | Major units | Confirm |", "| --- | --- | ---: | --- |"]
        for major in sorted((m for m in routes.PROGRAMS if every[m]["college"] == college), key=lambda m: every[m]["title"].casefold()):
            p, tracks = routes.PROGRAMS[major], routes.tracks().get(major) or {}
            each = [routes._program(major, {"tracks": {major: t}}) for t in tracks or [None]]
            units = sorted({x["minimum"] for x in each})
            asks = list(dict.fromkeys(name for x in each for name in x.get("confirm", {})))
            notes = ["Checked by hand: [details](routes.md#which-rules-are-modeled)."] if major in majors.REVIEWED else list(
                dict.fromkeys(x["review"] for x in each if x.get("review")))
            notes += [f"Needs an OK: {'; '.join(asks)}."] if asks else []
            lines.append(f"| [{words.major_name(major)}]({p['source']}) | {'; '.join(tracks.values()) or '—'} | "
                         f"{'–'.join(f'{n:g}' for n in dict.fromkeys((units[0], units[-1])))} | {' '.join(notes) or '—'} |")
    lines += ["", "## No set list of classes", "", "The app shows these majors' prep classes from the catalog, and can't make a plan:", ""]
    lines += [f"- [{words.major_name(k)}]({m['source']})" for k, m in sorted(every.items(), key=lambda x: x[1]["title"].casefold()) if k not in routes.PROGRAMS]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--major", action="append", choices=routes.covered())
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--list", action="store_true", help="Print docs/majors.md instead.")
    args = parser.parse_args()
    if args.list:
        return print(listing(), end="")
    with ProcessPoolExecutor(args.jobs) as pool:
        results = list(pool.map(check, pairs(args.major), chunksize=4))
    for r in results:
        name = f"{r['major']}{' · ' + r['track'] if r['track'] else ''}"
        for problem in wrong(r):
            print(f"WRONG  {name}: {problem}")
        if r["short"]:
            print(f"short  {name}: {r['short']} major units. The student adds a class.")
    bad = sum(bool(wrong(r)) for r in results)
    print(f"{len(results)} plans, {bad} wrong, slowest {max(r['seconds'] for r in results)} s.")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
