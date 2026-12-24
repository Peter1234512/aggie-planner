"""The planning engine for the Streamlit app, with caching.

This is the same Python code the FastAPI server runs: importing backend.api
loads the catalog with its structured prerequisite rules. Every function here
takes plain data and returns plain data, so results can be cached and shared
safely between visitors (no visitor's data is stored outside their session).
"""
from __future__ import annotations

import datetime as dt
import json
import re

import streamlit as st
from pydantic import ValidationError

from backend import (breadth, choices, find, fouryear, ge_picker, gpa as gpa_tools, ics, minors, ratings as rmp, routes, switch,
                     year as year_tools)
from backend.api import CATALOG, Plan, YearRequest
from backend.degree import term_rank
from backend.sections import PROFESSORS, REAL_OFFERINGS
from backend.seed import TERMS

DS = "data-science-bs"
TOTAL_UNITS = 180
# About when each quarter's classes begin, used to find "next quarter".
STARTS = {"Fall": (9, 22), "Winter": (1, 5), "Spring": (3, 29), "Summer": (6, 22)}


# An update to the live app loads this file again but keeps the saved answers, so old ones would still show.
st.cache_data.clear()


def _key(*parts):
    return json.dumps(parts, sort_keys=True, separators=(",", ":"))


def tracks_for(major):
    return routes.tracks().get(major, {})


def modeled(major):
    return major in routes.PROGRAMS


def quarter_start(term):
    season, year = term.split()
    month, day = STARTS[season]
    return dt.date(int(year), month, day)


def next_quarter(today=None):
    """The first planning quarter that has not started yet."""
    today = today or dt.date.today()
    for term in TERMS:
        if quarter_start(term) > today:
            return term
    return TERMS[-1]


def quarter_over(term, today=None):
    """True once a quarter's classes are over: after its last day of instruction when the
    registrar's dates are known (data/calendar.v1.json), else once the next quarter starts."""
    today = today or dt.date.today()
    known = ics.dates(term)
    if known:
        return known["ends"] < today
    if term not in TERMS:
        return False
    index = TERMS.index(term)
    return index + 1 < len(TERMS) and quarter_start(TERMS[index + 1]) <= today


def start_term(plan, summers, today=None):
    """Where new planning begins: next quarter, after every recorded class."""
    start = TERMS.index(next_quarter(today))
    latest = max((term_rank(h.get("term")) for h in plan.get("history", []) if h.get("term")), default=None)
    for index in range(start, len(TERMS)):
        term = TERMS[index]
        if latest is not None and term_rank(term) <= latest:
            continue
        if not summers and term.startswith("Summer"):
            continue
        return term
    return TERMS[-1]


def quarters_between(first, second):
    """How many regular quarters `second` comes after `first`. Summers don't count."""
    a, b = TERMS.index(first), TERMS.index(second)
    return sum(not t.startswith("Summer") for t in TERMS[a + 1:b + 1]) if b >= a else -quarters_between(second, first)


def plain_error(error):
    """The first validation message, without Pydantic's wording."""
    if isinstance(error, ValidationError):
        message = error.errors()[0].get("msg", "")
    else:
        message = str(error)
    return re.sub(r"^(Value error|Assertion failed),\s*", "", message) or "That didn't work. Check and try again."


def validate(plan):
    """None when the plan is valid, else one plain sentence."""
    try:
        Plan.model_validate(plan)
    except ValidationError as error:
        return plain_error(error)
    return None


def major_now(profile):
    """The major the student is in. It isn't the plan's major while they wait to be approved for a switch."""
    return profile.get("now") or profile["major"]


def record(plan, profile):
    return dict(plan, currentMajor=major_now(profile), tracks=profile_tracks(profile))


def with_minor(plan, profile):
    """The plan with the student's minor, skipped classes and present major in it, so every check and every new plan knows them."""
    extra = {k: profile[k] for k in ("minor", "skipped") if profile.get(k)}
    if major_now(profile) != profile["major"]:
        extra["currentMajor"] = profile["now"]
    return dict(plan, **extra) if extra else plan


def minor_ids(major):
    """The minors this major can add."""
    return [m for m in minors.ids() if not minors.blocked(CATALOG, m, major)]


@st.cache_data(max_entries=32, show_spinner=False)
def _closest(key):
    plan, major, tracks = json.loads(key)
    found = []
    for minor, info, rows in routes.closeness(CATALOG, {"currentMajor": major, **plan, "tracks": tracks}, major):
        prep = sum(len(r["remaining"]) > 0 for r in rows if r["kind"] == "prep")
        found.append(dict(id=minor, name=info["name"], have=info["done"] + info["planned"], slots=info["slots"], prep=prep,
                          manual=bool(info["manual"])))
    return sorted(found, key=lambda m: (m["slots"] + m["prep"] - m["have"], m["manual"], m["name"]))


def closest_minors(plan, profile):
    """The minors this major can add, the ones with the fewest classes to go first."""
    return _closest(_key(plan, profile["major"], profile_tracks(profile)))


def profile_tracks(profile):
    major = profile["major"]
    track = (profile.get("tracks") or {}).get(major)
    return {major: track} if track and track in tracks_for(major) else {}


@st.cache_data(max_entries=256, show_spinner=False)
def _evaluate(key):
    plan, major, tracks = json.loads(key)
    return routes.evaluate_selected(CATALOG, {"currentMajor": major, **plan, "tracks": tracks}, major)


def evaluate(plan, profile):
    return _evaluate(_key(with_minor(plan, profile), profile["major"], profile_tracks(profile)))


@st.cache_data(max_entries=256, show_spinner=False)
def _gpa(key):
    plan, major, tracks = json.loads(key)
    ledger = _evaluate(key)["ledger"]
    return gpa_tools.summary(CATALOG, {"currentMajor": major, **plan, "tracks": tracks}, ledger, major)


def gpa(plan, profile):
    return _gpa(_key(with_minor(plan, profile), profile["major"], profile_tracks(profile)))


@st.cache_data(max_entries=256, show_spinner=False)
def _what_if(key):
    plan, major, guesses = json.loads(key)
    return gpa_tools.what_if(CATALOG, plan, major, guesses)


def what_if(plan, profile, guesses):
    return _what_if(_key(plan, profile["major"], guesses))


def settings(plan, profile, kept=(), targets=()):
    """Route settings. `kept` classes stay in their quarters."""
    planned = {c for codes in plan.get("quarters", {}).values() for c in codes}
    start = start_term(plan, profile["summers"])
    graduation = profile["graduation"]
    if TERMS.index(graduation) < TERMS.index(start):
        graduation = start
    return dict(summers=profile["summers"], breaks=[], searchLimit=2000, tracks=profile_tracks(profile),
                current=major_now(profile), targets=list(targets), year=CATALOG["year"], start=start,
                graduation=graduation, load=min(max(int(profile["load"]), 12), 17),
                lockedCourses=sorted({c for c in kept if c in planned}), lockedTerms=[])


@st.cache_data(max_entries=64, show_spinner=False)
def _routes(key):
    plan, goals = json.loads(key)
    return routes.generate(CATALOG, plan, goals)


@st.cache_data(max_entries=64, show_spinner=False)
def _needed_first(key):
    plan, major, tracks, start, kept = json.loads(key)
    return sorted(switch.needed_first(CATALOG, {"currentMajor": major, **plan, "tracks": tracks}, major, start, kept))


def make_routes(plan, profile, kept=()):
    """Route options for the plan's major. Kept classes stay where they are."""
    goals = settings(plan, profile, kept, [profile["major"]] if major_now(profile) != profile["major"] else ())
    goals["only"] = [profile["major"]]
    result = _routes(_key(with_minor(plan, profile), goals))
    mine = [r for r in result["routes"] if r["major"] == profile["major"]]
    if not mine and goals["lockedCourses"] and modeled(profile["major"]):
        # A new plan can drop the class a kept one needs first. Keep that one where it is too.
        extra = _needed_first(_key(with_minor(plan, profile), profile["major"], goals["tracks"], goals["start"],
                                   goals["lockedCourses"]))
        if extra:
            again = dict(goals, lockedCourses=sorted({*goals["lockedCourses"], *extra}))
            second = _routes(_key(with_minor(plan, profile), again))
            if any(r["major"] == profile["major"] for r in second["routes"]):
                result = second
                mine = [r for r in result["routes"] if r["major"] == profile["major"]]
    comparison = next((c for c in result["comparisons"] if c["id"] == profile["major"]), None)
    return dict(routes=mine, comparison=comparison, messages=result["messages"], start=goals["start"],
                graduation=goals["graduation"])


@st.cache_data(max_entries=128, show_spinner=False)
def _ge(key):
    plan, major, tracks, area, term, query = json.loads(key)
    rec = {"currentMajor": major, **plan, "tracks": tracks}
    evaluation = _evaluate(_key(plan, major, tracks))
    found = ge_picker.options(CATALOG, rec, evaluation, area, term, query, limit=60)
    if not query:  # Don't suggest a class the student skipped. Searching for it still finds it.
        found = dict(found, options=[o for o in found["options"] if o["course"] not in rec.get("skipped", ())])
    return found


def ge_options(plan, profile, area, term, query=""):
    return _ge(_key(with_minor(plan, profile), profile["major"], profile_tracks(profile), area, term, query))


@st.cache_data(max_entries=128, show_spinner=False)
def _four(key):
    plan, major, tracks, goals = json.loads(key)
    evaluation = _evaluate(_key(plan, major, tracks))
    return fouryear.view(CATALOG, {"currentMajor": major, **plan, "tracks": tracks}, goals, evaluation)


def four_year(plan, profile):
    """The four-year grid: running units toward 180, offering marks and the on-time answer."""
    goals = settings(plan, profile)
    return _four(_key(with_minor(plan, profile), profile["major"], profile_tracks(profile), goals))


def ge_needs(plan, profile):
    return ge_picker.needs(evaluate(plan, profile))


@st.cache_data(max_entries=64, show_spinner=False)
def _spots(key):
    plan, major, tracks = json.loads(key)
    return routes.open_spots(CATALOG, {"currentMajor": major, **plan, "tracks": tracks}, major)


def ge_left(plan, profile):
    """About how many GE classes are still needed: the planner's own GE spots, plus missing writing classes.

    The counters can't be added up for this. One class can fill a big area and a skill, and major and minor
    classes that aren't in the plan yet will fill some too, so the planner has to place those first.
    """
    evaluation = evaluate(plan, profile)
    counts = ge_picker.counters(evaluation)
    if counts["cert"]:
        return 0
    writing = ge_picker.missing_writing(evaluation)
    if not any(row["need"] for row in [counts["total"], *counts["areas"], *counts["skills"]]):
        return 0
    if modeled(profile["major"]) and any(
            r["status"] == "remaining" and r["area"] in ("major", "minor") for r in evaluation["requirements"]):
        start = start_term(plan, profile["summers"])
        mine = [c for t in TERMS[TERMS.index(start):] for c in plan["quarters"].get(t, [])]
        found = make_routes(plan, profile, mine)["routes"]
        if found:
            return max(1, len(found[0]["slots"]) + writing)
    spots = _spots(_key(with_minor(plan, profile), profile["major"], profile_tracks(profile)))
    return max(1, sum(bool(item.get("ge")) for item in spots) + writing)


@st.cache_data(max_entries=64, show_spinner=False)
def _switch(key):
    plan, current, target, goals = json.loads(key)
    return switch.summary(CATALOG, plan, current, target, goals)


def switch_summary(plan, profile, target, track=None):
    goals = settings(plan, profile)
    tracks = dict(goals["tracks"])
    if track and track in tracks_for(target):
        tracks[target] = track
    goals.update(tracks=tracks, lockedCourses=[])
    return _switch(_key(with_minor(plan, profile), major_now(profile), target, goals))


@st.cache_data(max_entries=64, show_spinner=False)
def _dates(key):
    plan, major, goals = json.loads(key)
    return routes.plan_dates(CATALOG, plan, major, goals)


def switch_dates(plan, profile):
    """While a switch is planned: when the classes in the plan let the student apply, and what holds it back. Else None."""
    if major_now(profile) == profile["major"] or not modeled(profile["major"]):
        return None
    return _dates(_key(with_minor(plan, profile), profile["major"], settings(plan, profile)))


def sooner(plan, profile, target, track, apply, kept=()):
    """[(what to change, quarter)] for each change that lets the student apply before `apply`.

    It tries summer classes, 17 units a quarter and both. When the plan is already for `target`,
    it also tries another order for the same goals. Only a sooner quarter the planner finds is listed.
    """
    if not apply or major_now(profile) == target:
        return []
    found, load = [], 17
    tries = [("summer", dict(summers=True)), ("units", dict(load=load)), ("both", dict(summers=True, load=load))]
    for name, change in ([("order", {})] if profile["major"] == target else []) + tries:
        if change and all(profile[k] == v for k, v in change.items()) or name == "both" and (profile["summers"] or profile["load"] == load):
            continue
        if name == "order":
            dates = (make_routes(plan, profile, kept)["comparison"] or {}).get("milestones") or {}
        else:
            dates = switch_summary(plan, {**profile, **change}, target, track)["milestones"] or {}
        term = (dates.get("apply") or {}).get("term")
        best = min([apply, *(t for _, t in found)], key=term_rank)
        if term and term_rank(term) < term_rank(best if name == "both" else apply):
            found.append((name, term))
    return found


def next_after(plan, code):
    """The finished or current class this one continues, like ECS 032A for ECS 032B. Else None."""
    have = {h["course"] for h in plan["history"] if h["status"] == "in_progress"
            or h["status"] == "completed" and h.get("grade") not in routes.NO_CREDIT}
    return None if code in have else choices.follows(code, have)


def ask_36(plan, profile, target, track, apply):
    """The sooner quarter to apply if the CS department let this student take ECS 36B and 36C, or None.

    Only for a student outside the computing majors who finished ECS 36A and no later class in
    either series. The plan itself stays on ECS 32B, 32C and 34, which don't need permission.
    """
    now = major_now(profile)
    have = {h["course"] for h in plan["history"] if h["status"] == "completed" and h.get("grade") not in routes.NO_CREDIT}
    if (not apply or target not in routes.CS_MAJORS or now in routes.CS_MAJORS | {routes.CE} or "ECS 036A" not in have
            or have.intersection(routes.SERIES_36[1:] + routes.SERIES_32[1:])):
        return None
    goals = dict(settings(plan, profile), targets=[target], only=[target], ask36=True)
    if track in tracks_for(target):
        goals["tracks"] = {**goals["tracks"], target: track}
    result = _routes(_key(with_minor(plan, profile), goals))
    found = next((c for c in result["comparisons"] if c["id"] == target), {})
    term = ((found.get("milestones") or {}).get("apply") or {}).get("term")
    return term if term and term_rank(term) < term_rank(apply) else None


@st.cache_data(max_entries=64, show_spinner=False)
def _switch_plan(key):
    plan, current, target, goals, locks, keep, prefer = json.loads(key)
    return switch.switch_plan(CATALOG, plan, current, target, goals, locks, keep, prefer)


def switch_plan(plan, profile, target, track=None, locks=(), keep=(), prefer="switch"):
    """The planned classes a switch makes unneeded, and a new plan for the target major.

    `locks` stay in their quarters. `keep` classes stay in the plan, in any quarter.
    prefer: "switch" to apply as soon as possible, or "graduate" to finish as soon as possible.
    """
    goals = settings(plan, profile)
    goals.update(tracks={**goals["tracks"], **({target: track} if track in tracks_for(target) else {})})
    return _switch_plan(_key(with_minor(plan, profile), profile["major"], target, goals, sorted(locks), sorted(keep), prefer))


@st.cache_data(max_entries=128, show_spinner=False)
def _dependents(key):
    plan, current, target, goals, codes, skip = json.loads(key)
    return switch.dependents(CATALOG, plan, current, target, goals, codes, skip)


def switch_choice(plan, profile, target, track, locks, skip, prefer="switch", keep=()):
    """The new plan when the student skips only the classes they checked, and keeps the rest.

    also: {class: the skipped classes it needs first}, which come out with them. skipped: everything that comes out by choice.
    keep: more classes that stay, like skipped ones the student is putting back.
    """
    found = switch_plan(plan, profile, target, track, locks, keep, prefer)
    boxes = [r["course"] for r in found["unneeded"] + found["only_ge"] if r["box"]]
    skip = sorted(set(skip) & set(boxes))
    also = _dependents(_key(plan, profile["major"], target, settings(plan, profile), sorted(boxes), skip)) if skip else {}
    out = sorted({*skip, *also})
    chosen = switch_plan(plan, dict(profile, skipped=sorted({*(profile.get("skipped") or ()), *out})), target, track,
                         locks, stay := list(dict.fromkeys([c for c in [*boxes, *keep] if c not in out])), prefer)
    return dict(chosen, also=also, skipped=out, kept=stay)


def restore(plan, profile, codes):
    """(plan, profile, classes) with skipped classes in the plan again, for a check before anything is saved."""
    back = list(dict.fromkeys(c for code in codes for c in _with_first(plan, profile, code)))
    start = start_term(plan, profile["summers"])
    return (dict(plan, quarters={**plan["quarters"], start: plan["quarters"].get(start, []) + back}),
            dict(profile, skipped=[c for c in profile.get("skipped") or () if c not in back]), back)


def minor_statistics(minor, codes):
    """What to say when these statistics classes aren't on the list of a minor's class that needs statistics, or None.

    (classes that need statistics, what they take)
    """
    needs = minors.statistics(CATALOG, minor, routes.structured_prereqs())
    left = {c: takes for c, takes in needs.items() if not set(takes) & set(codes)}
    return (list(left), [c for c in minors.STATS if any(c in t for t in left.values())]) if left else None


def _with_first(plan, profile, code):
    """This skipped class and any other skipped class it needs first."""
    skipped, back = list(profile.get("skipped") or ()), [code]
    expressions = routes.structured_prereqs()
    for one in back:  # Grows while it runs: a class put back can need another one.
        last = dict(plan, quarters={**plan["quarters"], TERMS[-1]: plan["quarters"].get(TERMS[-1], []) + [one]})
        if any(c["course"] == one and c["status"] == "missing" for c in evaluate(last, profile)["checks"]):
            refs = routes._refs(expressions.get(one) or CATALOG["courses"][one].get("prereq"))
            back += [c for c in dict.fromkeys(refs) if c in skipped and c not in back]
    return back


def put_back(plan, profile, code, keep=()):
    """(classes, new plan) with a skipped class in the plan again, plus any other skipped class it needs first.

    `keep` classes stay in their quarters. The new plan is None when the app can't plan this major.
    """
    trial, rest, back = restore(plan, profile, [code])
    return back, switch_plan(trial, rest, profile["major"], profile_tracks(profile).get(profile["major"]), keep, back)


def first_for(codes, added):
    """The classes in `added` that `codes` need first."""
    return minors.first_for(CATALOG, routes.structured_prereqs(), codes, added)


def minor_plan(plan, profile, minor, keep=()):
    """The plan with this minor added: which classes go in, come out or move, and the new finish date.

    `keep` classes stay in their quarters. None when the app can't plan this major.
    """
    return switch_plan(plan, dict(profile, minor=minor), profile["major"], profile_tracks(profile).get(profile["major"]), keep)


@st.cache_data(max_entries=64, show_spinner=False)
def _year(key):
    quarters, custom, blocked, prefs, pins, fall, summer = json.loads(key)
    return year_tools.build(quarters, REAL_OFFERINGS, custom, blocked, prefs, pins, fall, summer)


def year_schedule(quarters, week, fall, summer):
    return _year(_key(quarters, week["custom"], week["blocked"], preferences(week["likes"]),
                      week["pins"], fall, summer))


def preferences(likes):
    """Plain choices -> solver weights (0-5)."""
    return {"later": 5 if "later" in likes else 1, "gaps": 5 if "gaps" in likes else 1,
            "days": 5 if "days" in likes else 1}


def check_week(week):
    """None when typed-in sections and busy times are valid, else a sentence."""
    try:
        YearRequest.model_validate({"quarters": {}, "custom": week["custom"], "blocked": week["blocked"],
                                    "pins": week["pins"]})
    except ValidationError as error:
        return plain_error(error)
    return None


COURSE_INDEX = find.Index(CATALOG["courses"])


def search_courses(query, limit=40):
    """Undergraduate courses for a search, best first (rules in backend/find.py)."""
    return COURSE_INDEX.search(query, keep=lambda c: CATALOG["courses"][c].get("undergraduate") is not False,
                               limit=limit)


def ge_areas(code, term=None):
    """GE areas a course counts for, in the given quarter or the catalog year."""
    return [a for a in breadth.designations(code, term or TERMS[0]) if a in ge_picker.AREAS]


def course(code):
    return CATALOG["courses"].get(code) or {}


def sections(code):
    """Published sections for a course in each quarter we have times for."""
    return {term: rows[code] for term, rows in REAL_OFFERINGS.items() if code in rows}


def professors():
    return PROFESSORS


@st.cache_resource(show_spinner=False)
def _professor_index():
    teaching, known = instructors(), professors()
    rows = []
    for name in sorted(set(teaching) | set(known)):
        codes = list(dict.fromkeys(c for c, _ in teaching.get(name, [])))
        titles = [course(c).get("title", "") for c in codes]
        rows.append((name, name, known.get(name, {}).get("department", ""), codes + titles))
    return find.Choices(rows)


def search_professors(query, limit=30):
    """Professors for a search, best first: name, then department and the classes they teach."""
    return _professor_index().search(query, limit) if query.strip() else []


def instructors():
    """Everyone teaching in the published sections, with what they teach."""
    teaching = {}
    for term, rows in REAL_OFFERINGS.items():
        for code, bundles in rows.items():
            for bundle in bundles:
                name = bundle.get("instructor")
                if name and name != "TBA":
                    teaching.setdefault(name, set()).add((code, term))
    return {name: sorted(rows, key=lambda r: (term_rank(r[1]), r[0])) for name, rows in sorted(teaching.items())}


def rmp_link(name, course=None):
    """The RateMyProfessors link for an instructor teaching `course`: a checked profile or a search."""
    return rmp.link(name, course.split()[0] if course else None)
