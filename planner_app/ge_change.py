"""The rules of Pick GEs: which classes can be swapped and for what, where a new class fits, and the only way to save.

Nothing saved here opens a rule that was covered: a GE type, American History & Institutions, the major, the minor,
a prerequisite, upper-division units, the 180 units or the finish quarter. Every answer comes from likes.check and
likes.apart, which use the same plan check as the rest of the app. No page is drawn here: see ge_mine.py and ge_find.py.
"""
from __future__ import annotations

import json

import streamlit as st

from backend import ge_swap, routes
from backend.degree import term_rank
from backend.sections import REAL_OFFERINGS

from . import engine, likes, progress, state, words
from .engine import CATALOG

ANYTHING, SIMILAR, YOURS, LOCKED = "Swap for anything", "Swap for something similar", "You picked this", "Locked"
BIG = "a big GE area (Arts & Humanities, Science & Engineering or Social Sciences)"


# ---- The student's classes

def _needs(row):
    """What another class in this place has to cover, in one sentence."""
    ids = [i for i, _ in row["needs"]]
    names = list(dict.fromkeys(name for i, name in row["needs"] if i not in ("ge-topical", "college-upper")))
    parts = [f"cover {words.join_and(names)}"] if names else []
    if "ge-topical" in ids and not {"ge-ah", "ge-se", "ge-ss"} & set(ids):
        parts.append(f"count for {BIG}")
    if "college-upper" in ids:
        parts.append("be numbered 100 or higher")
    return f"Needs to also {words.join_and(parts)}." if parts else ""


def rule(row):
    """What can go in this class's place, in one sentence."""
    if row["needs"]:
        return _needs(row)
    if row["least"]:
        return f"Any class with at least {words.unit_count(row['least'])} works."
    return "Any class works. You don't need this one to graduate."


def _homes():
    """{class: "ge" or "free"}: which list a class was in first. It stays there, so a swap never makes one jump.

    A new major or minor starts over, because the same class can be for something else then.
    """
    goals = [state.profile()["major"], state.profile().get("minor")]
    if st.session_state.get("ge_homes", {}).get("goals") != goals:
        st.session_state.ge_homes = dict(goals=goals, lists={})
    return st.session_state.ge_homes["lists"]


def _fixed(code, roles, word, fills, first):
    """Why a class can't be swapped here, or None."""
    if word == "Retake":
        return "You're retaking it."
    if {"Major", "Minor"} & set(roles.get(code, ())):
        return f"For {words.join_and(['your major' if n == 'Major' else 'your minor' if n == 'Minor' else n for n in fills])}."
    if first or word.startswith("Prep for "):
        return f"{words.codes(first[:3]) or word.removeprefix('Prep for ')} {'needs' if len(first) < 2 else 'need'} it first."
    if "English Composition" in fills:
        return "For English Composition. Your college has its own list."
    return None


def classes(plan, profile):
    """(GE classes, free choice, can't be swapped): a dict for each planned class, in order.

    needs: the rules only this class covers. least: the smallest number of units that can take its place.
    fills: what it counts for in this plan, not every label it carries.
    """
    reasons, mine, homes = st.session_state.meta.get("reasons") or {}, state.own_picks(), _homes()
    evaluation = engine.evaluate(plan, profile)
    roles, counts, retakes = progress.roles(evaluation), progress.counts_for(evaluation), progress.retakes(plan)
    ge = {code for _, code in likes.ge_classes(plan, profile, reasons, mine)}
    lists, seen = dict(ge=[], free=[], fixed=[]), set()
    for term in words.future_terms(engine.start_term(plan, profile["summers"])):
        for code in plan["quarters"].get(term, []):
            kind, word = progress.kind(code, roles, reasons, retakes)
            fills = counts.get(code) or []
            types = [n for n in fills if n not in ("Major", "Minor")]
            if code not in ge and code not in homes and kind != "free" and not types:
                continue  # A major, minor or writing class with nothing to do with GE.
            apart = likes.apart(plan, profile, code)
            row = dict(term=term, course=code, units=words.units(code), fills=fills, needs=apart["covers"], least=apart["short"],
                       own=code in mine, locked=code in state.locks())
            row["why"] = _fixed(code, {} if code in homes else roles, word, fills, apart["first"])
            if row["why"]:
                if types or code in homes:
                    lists["fixed"].append(row)
                continue
            seen.add(code)
            row["tag"] = LOCKED if row["locked"] else YOURS if row["own"] else SIMILAR if row["needs"] else ANYTHING
            lists[homes.setdefault(code, "ge" if code in ge else "free")].append(row)
    for code in set(homes) - seen:
        del homes[code]
    return lists["ge"], lists["free"], lists["fixed"]


def can_remove(row):
    return not row["needs"] and not row["least"] and not row["locked"]


# ---- Where a class the student found can go

@st.cache_data(max_entries=512, show_spinner=False)
def _places(key):
    plan, profile, new, spots = json.loads(key)
    record, major = likes._record(plan, profile), profile["major"]
    before, quick, found = ge_swap.facts(engine.evaluate(plan, profile)), ge_swap._quick(CATALOG, record, major), []
    for term, old in spots:
        trial = ge_swap.put(record, term, old, new)
        if ge_swap._quick(CATALOG, trial, major) - quick:
            continue
        audit = routes.evaluate_selected(CATALOG, trial, major)
        if not ge_swap.worse(before, ge_swap.facts(audit)):
            found.append(dict(old=old, ask=any(c["course"] == new and c["status"] == "review" for c in audit["checks"])))
    return found


def places(plan, profile, new, rows):
    """The student's classes this one can take the place of, best first. Nothing opens with any of them.

    Best: no open question about it, no quarter over the limit, posted that quarter, one the app picked, and nothing depends on it.
    """
    rows = [r for r in rows if not r["locked"]]
    found = {f["old"]: f["ask"] for f in _places(engine._key(plan, likes._slim(profile), new, [(r["term"], r["course"]) for r in rows]))}
    size = words.units(new)

    def order(row):
        total = sum(map(words.units, plan["quarters"][row["term"]])) - row["units"] + size
        return (found[row["course"]], total > engine.limit(profile, row["term"]) and size > row["units"],
                row["term"] in REAL_OFFERINGS and new not in REAL_OFFERINGS[row["term"]], row["own"], bool(row["needs"]), size != row["units"])

    return sorted((r for r in rows if r["course"] in found), key=order)


def _rooms(plan, profile, code):
    done = progress.finish(plan, profile, engine.evaluate(plan, profile))
    ends = [done["last"]] if done["complete"] else [profile["graduation"], *filter(None, [done["last"]])]
    last = max(map(term_rank, ends))
    found = [t for t in words.future_terms(engine.start_term(plan, profile["summers"]), profile["summers"])
             if term_rank(t) <= last and sum(map(words.units, plan["quarters"].get(t, []))) + words.units(code) <= engine.limit(profile, t)]
    found.sort(key=lambda t: t in REAL_OFFERINGS and code not in REAL_OFFERINGS[t])
    return (t for t in found if not likes.check(plan, profile, None, code, (code, t))["problems"])


def rooms(plan, profile, code):
    """Quarters where one more class fits: there's room, what it needs is done, and the finish isn't later.

    Ones where it isn't in the posted classes come last.
    """
    return list(_rooms(plan, profile, code))


def has_room(plan, profile, code):
    return next(_rooms(plan, profile, code), None) is not None


# ---- Saving

def save(old=None, new=None, extra=None):
    """Swap, add (extra alone) or remove (old alone). None, or why not: a change that opens something is never saved here."""
    plan, profile = state.plan(), state.profile()
    if old in state.locks():
        return f"You locked {old}. Unlock it first."
    if old and not state.planned_term(old):
        return f"{old} isn't in your plan anymore."
    found = likes.check(plan, profile, old, new or (extra[0] if extra and not old else None), extra)
    if found["problems"]:
        return "That would open something your plan covers now, so we didn't save it. " + " ".join(found["problems"]).replace("**", "")
    if new:
        homes = _homes()
        error = state.with_undo(["swap", old, new, *(extra or ())[:1]], state.replace_ge, old, new, extra)
        if not error and homes.get(old) == "ge":
            homes[new] = "ge"  # The new class takes the old one's place in the list, GE label or not.
        return error
    if old:
        return state.with_undo(["remove", old], state.remove_class, old)
    return state.with_undo(["add", extra[0]], state.add_class, *extra)
