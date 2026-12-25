"""Replacing GE classes: what a swap would break, what fixes it, and trading for classes the student likes.

Every answer comes from the same plan check as the rest of the app (routes.evaluate_selected). This file
only turns it into plain words. No page is drawn here: see ge_replace.py for that.
"""
from __future__ import annotations

import json
import math
import re

import streamlit as st

from backend import breadth, ge_likes, ge_picker, ge_swap, routes, shared_ratings
from backend.sections import REAL_OFFERINGS

from . import engine, progress, sharing, words
from .engine import CATALOG, TERMS

NAMES = {"ge-" + code.lower(): name for code, (name, _) in ge_picker.AREAS.items()} | {
    "ge-topical": "the 52 units of big GE areas", "writing-lower": "English Composition", "writing-upper": "English Composition",
    "ahi": "American History & Institutions", "college-upper": "upper-division units"}
SHOWN = 12  # Classes listed at once.


def _record(plan, profile):
    return {"currentMajor": profile["major"], **engine.with_minor(plan, profile), "tracks": engine.profile_tracks(profile)}


def _name(row):
    return NAMES.get(row["id"], row["label"])


def _open(evaluation):
    """{requirement id: (its name, units still short)} for what the plan doesn't cover."""
    return {r["id"]: (_name(r), max(0, r.get("target", 0) - r.get("completed", 0) - r.get("planned", 0)))
            for r in evaluation["requirements"] if ge_swap.uncovered(r) and r["id"] != "units"}  # 180 units has its own line.


def swapped(plan, old, new, extra=None):
    """The plan with one class for another and, maybe, one more: extra is (class, quarter). No new class takes the old one out."""
    quarters = {t: [new if c == old else c for c in q if new or c != old] for t, q in plan["quarters"].items()}
    if extra:
        quarters[extra[1]] = quarters[extra[1]] + [extra[0]]
    return dict(plan, quarters=quarters)


def ge_classes(plan, profile, reasons, mine):
    """[(quarter, class)] for each planned GE that isn't also a major class.

    That's every class a GE rule or the history rule counts, and every one picked as a GE that isn't needed right now.
    """
    evaluation = engine.evaluate(plan, profile)
    roles = progress.roles(evaluation)
    history = {c for r in evaluation["requirements"] if r["id"] == "ahi" for c in r["counted"]}
    return [(t, c) for t in words.future_terms(engine.start_term(plan, profile["summers"])) for c in plan["quarters"].get(t, [])
            if "Major" not in roles.get(c, []) and ("GE" in roles.get(c, []) or c in history or (
                (c in mine or reasons.get(c, "").startswith("Covers ")) and engine.ge_areas(c, t)))]


def app_picks(plan, profile, reasons, mine):
    """[(quarter, class)] for the GEs the app picked: nothing the student added, moved, swapped or locked."""
    roles, retakes = progress.roles(engine.evaluate(plan, profile)), progress.retakes(plan)
    return [(t, c) for t, c in ge_classes(plan, profile, reasons, mine)
            if c not in mine and progress.kind(c, roles, reasons, retakes)[0] == "ge"
            and not reasons.get(c, "").startswith("Preparation for ")]  # Another class needs it first.


# ---- One swap: what it would break

def _opened(before, after):
    """[(id, name, units short now, units short after)] for each rule a change opens or makes worse."""
    was, now = _open(before), _open(after)
    return [(i, name, was.get(i, ("", 0))[1], short) for i, (name, short) in now.items() if i not in was or short > was[i][1]]


def _need_words(ident, name, was, short, row):
    if ident == "ahi":
        return "**American History & Institutions** wouldn't be covered. It isn't a GE, so the GE counters don't show it."
    if ident == "college-upper":
        return f"You'd have {row['completed'] + row['planned']:g} upper-division units (classes numbered 100 and up). You need {row['target']:g}."
    if ident == "ge-topical":
        return f"Your three big GE areas would add up to {row['completed'] + row['planned']:g} units. You need {row['target']:g}."
    if row.get("kind") == "units" and short:
        return f"**{name}** would be {words.unit_count(short)} short" + (f", not {was:g}." if was else ".")
    return f"**{name}** wouldn't be covered."


def _overlap(evaluation, code):
    """Why a class doesn't get all its units, like when it repeats part of one the student has."""
    row = next((e for e in evaluation["ledger"]["entries"] if e.get("course") == code and e["units"] < words.units(code)), None)
    return f" {code} doesn't get all its units. {row['detail']}" if row and row.get("detail") else ""


@st.cache_data(max_entries=256, show_spinner=False)
def _check(key):
    plan, profile, old, new, extra = json.loads(key)
    trial = swapped(plan, old, new, extra)
    before, after = engine.evaluate(plan, profile), engine.evaluate(trial, profile)
    rows = {r["id"]: r for r in after["requirements"]}
    opened = _opened(before, after)
    problems = [_need_words(*item, rows[item[0]]) for item in opened]
    short, was = (max(0, e["ledger"].get("remaining", 0)) for e in (after, before))
    late = ge_swap.out_of_order(before, after)
    if short > was and new not in [c["course"] for c in late]:  # A class that can't be taken yet earns nothing. Say only why.
        problems.append(f"Your plan would be {words.unit_count(short)} short of 180." + _overlap(after, new))
    problems += [f"**{c['course']}** in {c['term']}: {words.first_lower(words.needs_first(c))}." for c in late]
    limits = []
    for term in dict.fromkeys(t for t in TERMS if trial["quarters"].get(t) != plan["quarters"].get(t)):
        now, then = (sum(map(words.units, p["quarters"].get(term, []))) for p in (plan, trial))
        limits.append(dict(term=term, before=now, after=then, over=then > engine.limit(profile, term) and then > now))
    here, done = progress.finish(plan, profile, before), progress.finish(trial, profile, after)
    if here["complete"] and done["complete"] and TERMS.index(done["last"]) > TERMS.index(here["last"]):
        problems.append(f"You'd finish in {done['last']}, not {here['last']}.")
    term = next((t for t, q in trial["quarters"].items() if new in q), None)
    return dict(problems=problems, opened=[(i, name) for i, name, *_ in opened], short=max(0, short - was), limits=limits,
                was_complete=here["complete"], complete=done["complete"], last=done["last"], on_time=done["on_time"],
                unposted=bool(term in REAL_OFFERINGS and new not in REAL_OFFERINGS[term]),
                ask=[words.plain_check(c["message"]) for c in progress.double_checks(after) if c["course"] == new and c["term"] == term])


def _slim(profile):
    return {k: profile.get(k) for k in ("major", "now", "minor", "tracks", "skipped", "graduation", "load", "summers", "heavier")}


def check(plan, profile, old, new, extra=None):
    """Everything a swap would change, in plain words, before it's saved.

    No new class: what taking the old one out would change. No old class: what adding extra (class, quarter) would change.
    """
    return _check(engine._key(plan, _slim(profile), old, new, extra))


@st.cache_data(max_entries=256, show_spinner=False)
def _apart(key):
    plan, profile, code = json.loads(key)
    before, after = engine.evaluate(plan, profile), engine.evaluate(swapped(plan, code, None), profile)
    short, was = (max(0, e["ledger"].get("remaining", 0)) for e in (after, before))
    first, standing = [], 0
    for late in ge_swap.out_of_order(before, after):
        units = re.search(r"Requires (\d+) prior units\. Only ([\d.]+) projected", late.get("message", ""))
        if units:  # It waits for a number of units, like senior standing, and not for this class.
            standing = max(standing, math.ceil(int(units[1]) - float(units[2])))
        else:
            first.append(late["course"])
    return dict(covers=[(i, name) for i, name, *_ in _opened(before, after)], short=max(short - was, standing), first=first)


def apart(plan, profile, code):
    """What depends on this class, found by taking it out.

    covers: [(id, name)] of the rules that open up. short: the units the plan would be missing, for the degree or for a
    class that waits for a number of units. first: the classes that need it first.
    """
    return _apart(engine._key(plan, _slim(profile), code))


def covers(plan, profile, code):
    """[(id, name)]: the rules that open up when this class is taken out."""
    return apart(plan, profile, code)["covers"]


# ---- Which classes to show, and fixes

def rated(likes):
    """{class: average} when the student wants the easiest first, else {}."""
    return {c: average for c, (average, _) in sharing.averages().items()} if likes and likes.get("easiest") else {}


def active(likes):
    """True when there's something the student likes to look for."""
    return ge_likes.active(likes, rated(likes))


def source(likes):
    """{class: the like it matches} for every like, whatever else is in the plan."""
    return ge_likes.liked(CATALOG, likes, rated(likes))


def _why_not(opens, before, after):
    """What a swap opens, in a few words, for the list. The full check comes when it's picked."""
    names = list(dict.fromkeys(NAMES.get(i, "") for i in sorted(opens | (after["open"] - before["open"])) if i != "units"))
    names = [n for n in names if n and n != NAMES["ge-topical"]] or [n for n in names if n]
    return [f"opens up {words.join_and(names)}"] * bool(names) + ["under 180 units"] * (
        after["short"] > before["short"]) + ["prerequisite not met"] * bool(ge_swap.out_of_order(before, after))


@st.cache_data(max_entries=128, show_spinner=False)
def _options(key):
    plan, profile, old, query, likes, only, scores = json.loads(key)
    record, major, liked = _record(plan, profile), profile["major"], ge_likes.liked(CATALOG, likes, scores)
    term = next(t for t, q in plan["quarters"].items() if old in q)
    before, quick = ge_swap.facts(engine.evaluate(plan, profile)), ge_swap._quick(CATALOG, record, major)
    taken, posted = ge_picker._used(plan), REAL_OFFERINGS.get(term)
    base = lambda c: ge_likes.base(c, CATALOG["courses"])  # noqa: E731  The online version of a class is the same class.
    same_class = {base(c): status for c, status in taken.items() if c != old}
    if query:
        found = [c for c in engine.search_courses(query, limit=60) if engine.course(c).get("units")]
    else:
        pool = ge_likes.pool(CATALOG, record, {}, term)
        same = words.units(old)
        # Liked first, then ones with posted times, the easiest if asked, the ones the planner prefers, and the same units.
        first = lambda c: (c not in liked, posted is not None and c not in posted, shared_ratings.ease(scores, c))  # noqa: E731
        found = sorted(pool, key=lambda c: (*first(c), c not in ge_picker.PREFERRED, words.units(c) != same))
        # Take turns between subjects, so the list isn't twelve classes from one department.
        turn = {}
        turns = {c: turn.setdefault(c.split()[0], []).append(c) or len(turn[c.split()[0]]) for c in found}
        found.sort(key=lambda c: (*first(c), turns[c]))
    good, rest = [], []
    for code in found:
        if base(code) in same_class or code == old or len(good) >= SHOWN:
            if query and (status := taken.get(code) or same_class.get(base(code))):
                rest.append(dict(course=code, status=status))
            continue
        trial = ge_swap.put(record, term, old, code)
        opens = ge_swap._quick(CATALOG, trial, major) - quick
        after = {} if opens and (only or not query) else ge_swap.facts(routes.evaluate_selected(CATALOG, trial, major))
        fits = not opens and not ge_swap.worse(before, after)
        row = dict(course=code, status=None, fits=fits, opens=[] if fits or not after else _why_not(opens, before, after), like=liked.get(code), open=not (engine.course(code).get("prerequisiteText")
                                                                                        or engine.course(code).get("prereq")))
        if fits:
            good.append(row)
        elif query and not only and len(rest) < SHOWN:
            rest.append(row)
    return good, [r for r in rest if not r.get("status")], [r for r in rest if r.get("status")][:3]


def options(plan, profile, old, query="", likes=None, only=False):
    """(classes that keep everything covered, other search results, ones already taken or planned).

    With no search: GE classes with no prerequisites, the student's likes first. A search looks at every class.
    """
    return _options(engine._key(plan, _slim(profile), old, " ".join(query.split()), likes or {}, only, rated(likes)))


@st.cache_data(max_entries=128, show_spinner=False)
def _extra(key):
    plan, profile, old, new, likes, scores = json.loads(key)
    major, liked = profile["major"], ge_likes.liked(CATALOG, likes, scores)
    before = engine.evaluate(plan, profile)
    trial = _record(swapped(plan, old, new), profile)
    after = engine.evaluate(swapped(plan, old, new), profile)
    now, bad = ge_swap.facts(before), ge_swap._quick(CATALOG, _record(plan, profile), major)
    opened = {i for i, *_ in _opened(before, after)}
    if ge_swap.out_of_order(now, after):
        return None  # Another class can't fix a missing prerequisite.
    areas = {i[3:].upper() for i in opened if i.startswith("ge-") and i != "ge-topical"}
    short = max(0, after["ledger"].get("remaining", 0)) - now["short"]
    start = engine.start_term(plan, profile["summers"])
    ahead = [t for t in TERMS[TERMS.index(start):] if plan["quarters"].get(t)]
    room = {t: engine.limit(profile, t) - sum(map(words.units, trial["quarters"][t])) for t in ahead}

    def helps(code):
        got = set(breadth.designations(code, ahead[-1]))
        return (areas <= got and ("ahi" not in opened or code in breadth.HISTORY)
                and ("college-upper" not in opened or breadth._upper(code)) and words.units(code) >= short)

    found = [c for c in ge_likes.pool(CATALOG, trial, {}) if helps(c)]
    found.sort(key=lambda c: (words.units(c), c not in liked, c not in ge_picker.PREFERRED))
    for code in found[:40]:
        # The quarter with the most room. In a quarter with posted classes, only one that's posted.
        for term in sorted(ahead, key=lambda t: -room[t]):
            if room[term] < words.units(code):
                break
            if term in REAL_OFFERINGS and code not in REAL_OFFERINGS[term]:
                continue
            more = dict(trial, quarters={**trial["quarters"], term: trial["quarters"][term] + [code]})
            if not ge_swap._quick(CATALOG, more, major) - bad and not ge_swap.worse(
                    now, ge_swap.facts(routes.evaluate_selected(CATALOG, more, major))):
                return code, term
            break
    return None


def extra_class(plan, profile, old, new, likes=None):
    """(class, quarter) that fixes everything a swap breaks when it's added too, or None. Tried with the full check."""
    return _extra(engine._key(plan, _slim(profile), old, new, likes or {}, rated(likes)))


# ---- Use what I like

@st.cache_data(max_entries=64, show_spinner=False)
def _trades(key):
    plan, profile, spots, likes, week, scores = json.loads(key)
    fits = lambda term, codes, code: engine.times_fit(term, codes, code, week)  # noqa: E731
    new, traded, stays = ge_swap.like(CATALOG, _record(plan, profile), profile["major"], [tuple(s) for s in spots], likes,
                                      profile["load"], fits, scores)
    return new["quarters"], traded, stays


def trades(plan, profile, spots, likes, week=None):
    """(new quarters, {old class: new class}, {class that stays: why}). Nothing the plan covers is lost."""
    if not active(likes) or not spots:
        return plan["quarters"], {}, {}
    return _trades(engine._key(plan, _slim(profile), spots, likes, {k: (week or {}).get(k) for k in (
        "custom", "blocked", "likes", "pins")}, rated(likes)))


def why_stays(ids):
    """Why a GE pick stayed, for one row of the preview."""
    if ids == "liked":
        return "it already fits what you like"
    names = list(dict.fromkeys(NAMES.get(i, "a degree rule") for i in ids))
    # A big area that opens up takes the 52-unit total with it. Say it once.
    names = [n for n in names if n != NAMES["ge-topical"]] or names
    return (f"nothing you like would also cover {words.join_and(names)}" if names else "nothing else you like fits in its place")


def on_route(route, plan, profile, likes, mine, week=None):
    """A plan the planner just made, with its GE picks traded for classes the student likes."""
    if not route or not active(likes):
        return route
    new = dict(plan, quarters={**plan["quarters"], **{t: list(q) for t, q in route["quarters"].items()}})
    quarters, traded, _ = trades(new, profile, app_picks(new, profile, route["reasons"], set(mine)), likes, week)
    return with_likes(route, quarters, traded)


def with_likes(route, quarters, traded):
    """The route after trades. A class the student likes isn't a spot to fill anymore."""
    done = engine.retitle(route, quarters, traded)
    return dict(done, slots={c: a for c, a in done["slots"].items() if c not in traded.values()},
                reasons={**done["reasons"], **{c: "Covers GE. Matches what you like." for c in traded.values()}})
