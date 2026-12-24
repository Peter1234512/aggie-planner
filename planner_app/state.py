"""Each visitor's plan lives in their own browser session.

Without an account nothing personal is stored on the server. Students keep their
work by signing in with an email (account.py), by saving a small file ("Save my
plan") or by letting this browser remember it (device.py). Every change goes
through the same validation as the web API.
"""
from __future__ import annotations

import copy
import datetime as dt
import json

import streamlit as st

from backend import advising, course_ratings as rating, deadlines, ge_likes as liking, minors, professors, review, watch
from backend.sections import REAL_OFFERINGS

from . import engine
from .engine import CATALOG, DS, TERMS, term_rank

APP = "aggie-course-planner"
VERSION = 1
WIDGET_PREFIX = "w_"

# major: the one the plan is for. now: the one the student is in, while a switch waits for approval. None: the same one.
# minor: one of backend/minors.py's minors, or None.
# skipped: classes the student checked off on Switch major. No new plan or suggestion brings one back,
# unless the major or minor can't be finished without it.
# sample: this is the made-up student, so nothing in it is ever shared (sharing.py).
# decided: True once the student says they're staying in their major or picks a new one, False while they're
# thinking about switching, None when we haven't asked.
DEFAULT_PROFILE = dict(major=DS, tracks={DS: "foundations"}, graduation="Spring 2030", load=16,
                       summers=False, ready=False, now=None, minor=None, skipped=[], sample=False, decided=None)
# difficulty: the RateMyProfessors difficulty a student typed in, by professor (backend/professors.py).
# course_ratings: how hard the student found each class they finished (backend/course_ratings.py).
# watch: classes and sections the student wants a seat in, and reminder times (backend/watch.py).
# review: short recall blocks after each lecture (backend/review.py): on or off, minutes, and where per class.
DEFAULT_WEEK = dict(custom={}, blocked=[], pins={}, picks={}, likes=["gaps"],
                    review=dict(on=False, minutes=20, where={}), difficulty={}, course_ratings={},
                    watch=copy.deepcopy(watch.DEFAULT))
# questions: the student's own questions for an advisor, one a line (backend/advising.py).
DEFAULT_META = dict(route="", reasons={}, swaps={}, slots={}, questions="")
SAMPLE_QUESTION = "Is 16 units a quarter too much while I retake STA 035A?"
# Due dates (backend/deadlines.py), hours a day for one piece, and the last weekly reset (backend/reset.py).
DEFAULT_DUE = dict(items=[], per_day=2.0, reset=None)
PER_DAY = (1.0, 6.0)
DAMAGED = "That saved plan is damaged."
NOT_PASSED = ("F", "NP", "D+", "D", "D-", "W", "I")  # Grades a student can plan to retake.
LOADS = range(12, 18)  # units a quarter the plan allows: full time (12) through 17

SAMPLE_RATINGS = {"MAT 021A": 4, "STA 035A": 5, "ECS 032A": 2}  # Made up, like the sample student.
SAMPLE_HISTORY = [
    dict(course="MAT 021A", status="completed", grade="B+", term="Fall 2026"),
    dict(course="STA 035A", status="completed", grade="F", term="Fall 2026"),
    dict(course="ECS 032A", status="completed", grade="A-", term="Fall 2026"),
    dict(course="SOC 001", status="completed", grade="A", term="Fall 2026"),
]


def empty_plan():
    return {"history": [], "quarters": {t: [] for t in TERMS}}


def init():
    ss = st.session_state
    if "profile" not in ss:
        ss.profile = copy.deepcopy(DEFAULT_PROFILE)
    if "plan" not in ss:
        ss.plan = empty_plan()
    if "kept" not in ss:
        ss.kept = []
    if "locks" not in ss:
        ss.locks = []
    if "week" not in ss:
        ss.week = copy.deepcopy(DEFAULT_WEEK)
    if "meta" not in ss:
        ss.meta = copy.deepcopy(DEFAULT_META)
    if "due" not in ss:
        ss.due = copy.deepcopy(DEFAULT_DUE)
    if "ge_likes" not in ss:
        ss.ge_likes = copy.deepcopy(liking.DEFAULT)  # What the student likes, for picking GEs (backend/ge_likes.py).
    if "before" not in ss:
        ss.before = None  # The plan before a major switch, for undo_switch.
    if "revision" not in ss:
        ss.revision = 0
    if "restored" not in ss:
        ss.restored = False


def profile():
    return st.session_state.profile


def plan():
    return st.session_state.plan


def week():
    return st.session_state.week


def due():
    return st.session_state.due


def ge_likes():
    """What the student likes, for picking GE classes. (week["likes"] is something else: schedule choices.)"""
    return st.session_state.ge_likes


def set_ge_likes(**changes):
    """Save topics, the student's own words and the two filters. None, or a plain message."""
    new = {**ge_likes(), **changes}
    error = liking.check(new)
    if not error:
        st.session_state.ge_likes = new
    return error


def review_settings():
    """Review-block settings. Weeks saved before review blocks existed get the defaults."""
    return st.session_state.week.setdefault("review", copy.deepcopy(DEFAULT_WEEK["review"]))


def difficulty():
    """{professor: {"score", "on"}}: the RateMyProfessors difficulty the student typed in."""
    return st.session_state.week.setdefault("difficulty", {})


def set_difficulty(name, score):
    """Save the difficulty for a professor, or forget it when `score` is None. None, or a plain message."""
    new = {n: item for n, item in difficulty().items() if n != name}
    if score is not None:
        new[name] = professors.note(score)
    error = professors.check(new)
    if not error:
        st.session_state.week["difficulty"] = new
    return error


def course_ratings():
    """{class: {"score", "on"}}: how hard the student found it, 1 to 5. Weeks saved before this get none."""
    return st.session_state.week.setdefault("course_ratings", {})


def set_course_rating(code, score):
    """Save the rating of one class, or clear it when `score` is None. None, or a plain message."""
    new = {c: item for c, item in course_ratings().items() if c != code}
    if score is not None:
        new[code] = rating.note(score)
    error = rating.check(new)
    if not error:
        st.session_state.week["course_ratings"] = new
    return error


def set_review(**changes):
    """Change review settings (on, minutes, or where={code: place}). None, or a plain message."""
    new = copy.deepcopy(review_settings())
    if "where" in changes:
        new["where"] = {code: " ".join(place.split())[:40] for code, place in {**new["where"], **changes.pop("where")}.items()
                        if place and place.strip()}
    new.update(changes)
    error = review.check(new)
    if error:
        return error
    st.session_state.week["review"] = new
    return None


def watching():
    """The seat watch list. Weeks saved before it existed get an empty one."""
    return st.session_state.week.setdefault("watch", copy.deepcopy(watch.DEFAULT))


def _set_watch(**changes):
    new = {**watching(), **changes}
    error = watch.check(new, TERMS, CATALOG["courses"])
    if not error:
        st.session_state.week["watch"] = new
    return error


def watch_class(term, course, crns=()):
    """Watch a class for a seat: these CRNs, or any section. None, or a plain message."""
    return _set_watch(items=watch.put(watching()["items"], term, course, crns))


def stop_watching(term, course):
    return _set_watch(items=watch.drop(watching()["items"], term, course))


def set_watch_times(times):
    return _set_watch(times=sorted(times))


def _bump():
    st.session_state.revision += 1


def bump():
    """Redraw editors from saved data (after a rejected edit, for example)."""
    _bump()


def forget_widgets():
    """Drop form values so every form re-reads the (new) saved data."""
    for key in [k for k in st.session_state if isinstance(k, str) and k.startswith(WIDGET_PREFIX)]:
        del st.session_state[key]


def bind(key, value):
    """Show saved data in a keyed widget. Call it on every run, before the widget.

    Setting the value only on the first run isn't enough. When the page opens, the
    device-memory component asks for a rerun, which can cut the first run short.
    Streamlit then doesn't resend a value set in that earlier run, and the browser
    shows the widget's first option instead. Use this only for widgets whose
    on_change saves the value, so the saved data and the widget always agree.
    """
    st.session_state[key] = value


# ---- Changes to the plan. Each returns None on success or a plain message.

def set_plan(new):
    error = engine.validate(new)
    if error:
        return error
    st.session_state.plan = new
    kept = {c for codes in new["quarters"].values() for c in codes}
    st.session_state.kept = [c for c in st.session_state.kept if c in kept]
    st.session_state.locks = [c for c in st.session_state.get("locks", []) if c in kept]
    slots = st.session_state.meta.get("slots") or {}
    st.session_state.meta["slots"] = {c: a for c, a in slots.items() if c in kept}
    st.session_state.week["course_ratings"] = rating.keep(course_ratings(), new["history"])
    _set_skipped(profile().get("skipped") or [])
    _bump()
    return None


def _set_skipped(codes):
    """Save the skipped classes. One that's planned, or done, isn't skipped anymore."""
    there = {c for q in plan()["quarters"].values() for c in q} | {
        h["course"] for h in plan()["history"] if h.get("grade") not in NOT_PASSED}
    st.session_state.profile = {**profile(), "skipped": [c for c in dict.fromkeys(codes) if c not in there]}


def planned_term(code):
    return next((t for t, codes in plan()["quarters"].items() if code in codes), None)


def add_history(course, term, grade):
    if any(h["course"] == course and h.get("term") == term for h in plan()["history"]):
        return f"You already added {course} for {term}. Change its grade in the table, or pick the other quarter you took it."
    new = copy.deepcopy(plan())
    status = "in_progress" if grade is None else "completed"
    new["history"].append(dict(course=course, status=status, grade=grade, term=term))
    # Taking it now, done or an Incomplete to finish: it no longer belongs in a future quarter.
    if grade in (None, "I") or grade not in NOT_PASSED:
        for t, codes in new["quarters"].items():
            new["quarters"][t] = [c for c in codes if c != course]
    new["quarters"] = _still_ahead(new)
    return set_plan(new)


def _still_ahead(saved):
    """The quarters without classes the student already tried then, or later. Only a later quarter can be the retake."""
    tried = {}
    for h in saved["history"]:
        if h["status"] == "completed" and h.get("term"):
            tried[h["course"]] = max(tried.get(h["course"], -1), term_rank(h["term"]))
    return {t: [c for c in codes if term_rank(t) > tried.get(c, -1)] for t, codes in saved["quarters"].items()}


def _back(quarters, history):
    """The quarters from before a change, without the classes the student has taken or is finishing since."""
    settled = {h["course"] for h in history if h.get("grade") == "I" or h.get("grade") not in NOT_PASSED}
    return _still_ahead(dict(history=history, quarters={t: [c for c in codes if c not in settled] for t, codes in quarters.items()}))


def set_history(rows):
    new = copy.deepcopy(plan())
    new["history"] = rows
    return set_plan(new)


def add_class(code, term, keep=True):
    if code not in CATALOG["courses"]:
        return "That class isn't in the UC Davis catalog."
    if term not in TERMS:
        return "Pick a quarter from the list."
    already = planned_term(code)
    if already:
        return f"{code} is already in {already}."
    new = copy.deepcopy(plan())
    new["quarters"][term] = new["quarters"][term] + [code]
    error = set_plan(new)
    if not error and keep and code not in st.session_state.kept:
        st.session_state.kept.append(code)
    return error


def remove_class(code):
    new = copy.deepcopy(plan())
    for t, codes in new["quarters"].items():
        new["quarters"][t] = [c for c in codes if c != code]
    return set_plan(new)


def move_class(code, term):
    new = copy.deepcopy(plan())
    for t, codes in new["quarters"].items():
        new["quarters"][t] = [c for c in codes if c != code]
    new["quarters"][term].append(code)
    error = set_plan(new)
    if not error and code not in st.session_state.kept:
        st.session_state.kept.append(code)
    return error


def swap_class(old, new_code):
    term = planned_term(old)
    if not term:
        return f"{old} isn't in your plan."
    new = copy.deepcopy(plan())
    new["quarters"][term] = [new_code if c == old else c for c in new["quarters"][term]]
    error = set_plan(new)
    if not error:
        st.session_state.kept = [c for c in st.session_state.kept if c != old] + [new_code]
    return error


def fill_slot(old, new_code):
    """Put the student's own GE pick where the plan held a place for that area."""
    if new_code != old:
        error = swap_class(old, new_code)
        if error:
            return error
    st.session_state.meta["slots"] = {c: a for c, a in (st.session_state.meta.get("slots") or {}).items()
                                      if c != old}
    if new_code not in st.session_state.kept:
        st.session_state.kept.append(new_code)
    _bump()
    return None


def replace_ge(old, new_code, extra=None):
    """The student's own pick instead of a GE. extra: (class, quarter) to add with it, so nothing is lost."""
    before = copy.deepcopy(plan())
    error = fill_slot(old, new_code)
    if error or not extra:
        return error
    error = add_class(*extra, keep=False)
    if error:
        set_plan(before)
        return error
    st.session_state.meta.setdefault("reasons", {})[extra[0]] = "Elective. Keeps your plan covered."
    return None


def use_trades(quarters, traded):
    """Use a plan whose GE picks were traded for classes the student likes. undo_switch puts the old plan back."""
    meta, new = st.session_state.meta, dict(quarters={t: list(q) for t, q in quarters.items()})
    slots = {c: a for c, a in (meta.get("slots") or {}).items() if c not in traded}
    route = dict(label=meta.get("route", ""), quarters=new["quarters"], slots=slots, kept=(),
                 reasons={**{c: why for c, why in (meta.get("reasons") or {}).items() if c not in traded},
                          **{c: "Covers GE. Matches what you like." for c in traded.values()}},
                 swaps={c: o for c, o in (meta.get("swaps") or {}).items() if c not in traded})
    return _replan(route, TERMS[0])


def locks():
    return st.session_state.get("locks", [])


def own_picks():
    """Classes that stay where they are in a new plan: the ones the student added, moved, swapped or locked."""
    return list(dict.fromkeys(st.session_state.kept + locks()))


def set_lock(code, on):
    """A locked class stays in its quarter: it can't be dragged, and a remade plan keeps it."""
    if on and not planned_term(code):
        return f"{code} isn't in your plan."
    rest = [c for c in locks() if c != code]
    st.session_state.locks = rest + [code] if on else rest
    _bump()
    return None


def clear_future(start):
    new = copy.deepcopy(plan())
    for t in TERMS[TERMS.index(start):]:
        new["quarters"][t] = []
    return set_plan(new)


def with_route(route, start):
    """(plan, reasons) as they'd be with a generated route from `start` on. Earlier quarters stay as they are."""
    new = copy.deepcopy(plan())
    for t in TERMS[TERMS.index(start):]:
        new["quarters"][t] = list(route["quarters"].get(t, []))
    # A route calls a class it was told to keep "Kept by your lock". An elective is still an elective.
    old = st.session_state.meta.get("reasons") or {}
    # A GE pick is still a GE pick.
    reasons = {c: old[c] if why.startswith("Kept by your lock") and old.get(c, "").startswith(("Elective", "Covers ")) else why
               for c, why in route.get("reasons", {}).items()}
    return new, reasons


def apply_route(route, start):
    """Use a generated route from `start` on."""
    new, reasons = with_route(route, start)
    planned = {c for codes in new["quarters"].values() for c in codes}
    back = [c for c in profile().get("skipped") or [] if c in planned]
    # A GE spot the route was told to keep still holds a place, until the student picks a class for it.
    held = {c: a for c, a in (st.session_state.meta.get("slots") or {}).items() if c in route.get("kept", ())}
    error = set_plan(new)
    if not error:
        if back:
            _tell(f"{', '.join(back)} {'is' if len(back) == 1 else 'are'} back in your plan. You skipped "
                  f"{'it' if len(back) == 1 else 'them'} before, but your major or minor needs "
                  f"{'it' if len(back) == 1 else 'them'}. Confirm with an advisor.")
        st.session_state.meta = dict(route=route["label"], reasons=reasons,
                                     swaps=route.get("swaps", {}), slots={**held, **route.get("slots", {})},
                                     questions=questions())
    return error


def _tell(text):
    """Something the app did on its own, shown at the top of the next page."""
    st.session_state.flash_info = " ".join(filter(None, [st.session_state.get("flash_info"), text]))


def set_profile(**changes):
    new = {**profile(), **changes}
    # A new major can come from the minor's own department. Then the minor can't stay.
    lost = new.get("minor") if "major" in changes and "minor" not in changes and _no_minor(new) else None
    if lost:
        new["minor"] = None
    if new.get("now") == new["major"]:
        new["now"] = None
    error = check_profile(new)
    if error:
        return error
    st.session_state.profile = new
    if lost:
        _tell(f"We took the {minors.name(lost)} off your plan, because students in your new major can't have it. "
              "Confirm with an advisor.")
    _bump()
    return None


def _no_minor(p):
    """True when this major can't have this minor."""
    return p.get("minor") in minors.MINORS and bool(minors.blocked(CATALOG, p["minor"], p["major"]))


def check_profile(p):
    if p.get("major") not in CATALOG["majors"]:
        return "Pick a major from the list."
    if p.get("now") is not None and (not isinstance(p["now"], str) or p["now"] not in CATALOG["majors"]):
        return "That saved plan has a major this app doesn't know."
    if p.get("graduation") not in TERMS:
        return "Pick a graduation quarter from the list."
    if not isinstance(p.get("load"), int) or p["load"] not in LOADS:
        return f"Pick between {LOADS[0]} and {LOADS[-1]} units a quarter."
    if any(not isinstance(p.get(k, False), bool) for k in ("summers", "ready", "sample")) or "summers" not in p:
        return "That saved plan has a setting this app doesn't understand."
    if p.get("decided") is not None and not isinstance(p["decided"], bool):
        return "That saved plan has a setting this app doesn't understand."
    tracks = p.get("tracks") or {}
    if not isinstance(tracks, dict) or any(
            not isinstance(v, str) or v not in engine.tracks_for(k) for k, v in tracks.items()):
        return "Pick a track from the list."
    if p.get("minor") is not None and p["minor"] not in minors.ids():
        return "Pick a minor from the list."
    skipped = p.get("skipped") or []
    if not isinstance(skipped, list) or len(skipped) > 200 or any(
            not isinstance(c, str) or c not in CATALOG["courses"] for c in skipped):
        return "That saved plan has a skipped class this app doesn't know."
    if _no_minor(p):
        why = minors.blocked(CATALOG, p["minor"], p["major"])["text"]
        return f"Students in your major can't add the {minors.name(p['minor'])}. {why} Pick another minor."
    return None


# ---- Switching majors and adding a minor

PLAN_DETAILS = ("route", "reasons", "swaps", "slots")
CHANGES = ("swap", "add", "remove")  # What with_undo can say it undoes.


def switch_major(target, track=None, route=None, start=None, skipped=(), keep=()):
    """Plan for `target` and, with a route, use it. undo_switch puts the old plan back.

    The student is still in their old major until in_new_major, so classes are planned that way.
    skipped: classes the student chose to leave out. keep: ones they chose to keep, so a remade plan keeps them too.
    """
    return _replan(route, start, keep, major=target, now=engine.major_now(profile()), decided=True, skipped=[*(profile().get("skipped") or []), *skipped],
                   tracks={**(profile().get("tracks") or {}), **({target: track} if track else {})})


def decided():
    """True once the student knows which major the plan is for: they're staying, or they picked a new one."""
    return bool(profile().get("decided") or profile().get("now"))


def stay():
    """The student is staying in their major. A new major they had picked is dropped."""
    now = engine.major_now(profile())
    if now == profile()["major"]:
        return set_profile(decided=True)
    return _replan(None, None, major=now, now=None, decided=True)


def use_plan(route, start):
    """Use a new plan for the same goals. undo_switch puts the old plan back."""
    return _replan(route, start)


def in_new_major():
    """The switch was approved: from now on, plan as a student in the new major."""
    return _replan(None, None, now=None)


def change_minor(minor, route=None, start=None):
    """Add or drop (None) the minor and, with a route, plan for it. undo_switch puts the old plan back."""
    return _replan(route, start, minor=minor)


def put_back(code):
    """Put a skipped class back in the plan, with any skipped class it needs first. None, or a plain message."""
    had = {c for codes in plan()["quarters"].values() for c in codes}
    pinned = [c for c in dict.fromkeys(st.session_state.kept + locks()) if c in had]
    back, found = engine.put_back(plan(), profile(), code, pinned)
    rest = [c for c in profile()["skipped"] if c not in back]
    if not found or not found["route"]:
        return (f"We couldn't fit {code} in. Use Add a class to pick a quarter for it, or allow more units a quarter.")
    first = st.session_state.before  # A switch can still be undone after this.
    error = _replan(found["route"], found["start"], back, skipped=rest)
    if error:
        return error
    if first and not first.get("change"):
        st.session_state.before = first
    now = {c for codes in plan()["quarters"].values() for c in codes}
    said = [f"{code} is back in {planned_term(code)}."]
    if len(back) > 1:
        said.append(f"It needs {', '.join(back[1:])} first, so {'that' if len(back) == 2 else 'those'} came back too.")
    if had - now:
        said.append(f"We took out {', '.join(sorted(had - now))} to make room.")
    st.session_state.flash_ok = " ".join(said)
    return None


def _snapshot():
    """The goals and the plan as they are, for undo_switch."""
    old = profile()
    return copy.deepcopy(dict(
        major=old["major"], now=old.get("now"), tracks=old.get("tracks") or {}, minor=old.get("minor"), kept=st.session_state.kept, locks=locks(),
        skipped=old.get("skipped") or [], decided=old.get("decided"),
        quarters={t: codes for t, codes in plan()["quarters"].items() if codes},
        meta={k: st.session_state.meta.get(k) or DEFAULT_META[k] for k in PLAN_DETAILS}))


def with_undo(change, action, *args):
    """Make one small change to the plan, and keep the way back.

    change: [one of CHANGES, class, ...], so the undo bar can say what it undoes. A switch from before it can still be undone after.
    """
    last, before = st.session_state.before, _snapshot()
    error = action(*args)
    if not error:
        st.session_state.before = {**before, "change": list(change), "older": last.get("older") if last and last.get("change") else last}
    return error


def forget_undo():
    """The student keeps the last change. An older one can still be undone."""
    st.session_state.before = (st.session_state.before or {}).get("older")


def _replan(route, start, keep=(), **changes):
    before = _snapshot()
    error = set_profile(**changes)
    if error:
        return error
    if route:
        error = apply_route(route, start)
        if error:
            set_profile(major=before["major"], now=before["now"], tracks=before["tracks"], minor=before["minor"], skipped=before["skipped"],
                        decided=before["decided"])
            return error
    planned = {c for codes in plan()["quarters"].values() for c in codes}
    st.session_state.kept = list(dict.fromkeys(st.session_state.kept + [c for c in keep if c in planned]))
    _set_skipped(profile()["skipped"])
    st.session_state.before = before
    return None


def undo_switch():
    """Put back the major, minor and plan from before the switch. Grades and due dates added since stay."""
    before = st.session_state.before
    if not before:
        return "There's nothing to undo."
    new = copy.deepcopy(plan())
    new["quarters"] = _back({t: before["quarters"].get(t, []) for t in TERMS}, new["history"])
    error = set_plan(new) or set_profile(major=before["major"], now=before.get("now"), tracks=before["tracks"], minor=before.get("minor"),
                                         skipped=before.get("skipped") or [], decided=before.get("decided", True))
    if error:
        return error
    _set_skipped(profile()["skipped"])
    planned = {c for codes in new["quarters"].values() for c in codes}
    st.session_state.kept = [c for c in before["kept"] if c in planned]
    st.session_state.locks = [c for c in before["locks"] if c in planned]
    st.session_state.meta = {**DEFAULT_META, **copy.deepcopy(before["meta"]), "questions": questions()}
    forget_undo()
    return None


def _saved_before(raw, history, deep=True):
    """The undo part of a saved plan, or None when it's missing or damaged. The plan itself still opens."""
    if not isinstance(raw, dict) or not isinstance(raw.get("quarters"), dict) or set(raw["quarters"]) - set(TERMS):
        return None
    if any(not isinstance(codes, list) for codes in raw["quarters"].values()):
        return None
    meta = raw.get("meta") if isinstance(raw.get("meta"), dict) else {}
    # As in undo_switch: a class taken since the switch is on My grades, not in the old plan.
    raw = dict(raw, quarters=_back(raw["quarters"], history))
    lists = {k: [c for c in raw.get(k) or [] if isinstance(c, str)] for k in ("kept", "locks", "skipped")
             if isinstance(raw.get(k) or [], list)}
    if (len(lists) < 3 or check_profile({**DEFAULT_PROFILE, "major": raw.get("major"), "now": raw.get("now"), "tracks": raw.get("tracks"),
                                         "minor": raw.get("minor"), "skipped": lists["skipped"], "decided": raw.get("decided", True)})
            or engine.validate(dict(history=history, quarters={**empty_plan()["quarters"], **raw["quarters"]}))):
        return None
    change = raw.get("change")
    small = isinstance(change, list) and len(change) > 1 and change[0] in CHANGES and all(
        isinstance(c, str) and c in CATALOG["courses"] for c in change[1:4])
    more = dict(change=change[:4], older=_saved_before(raw.get("older"), history, False) if deep else None) if small else {}
    return dict(**more, major=raw["major"], now=raw.get("now"), tracks=raw.get("tracks") or {}, minor=raw.get("minor"), decided=raw.get("decided", True), quarters=raw["quarters"], **lists,
                meta=dict(route=str(meta.get("route", ""))[:80],
                          **{k: meta[k] if isinstance(meta.get(k), dict) else {} for k in PLAN_DETAILS[1:]}))


# ---- Whole-plan actions

def reset():
    st.session_state.profile = copy.deepcopy(DEFAULT_PROFILE)
    st.session_state.plan = empty_plan()
    st.session_state.kept = []
    st.session_state.locks = []
    st.session_state.week = copy.deepcopy(DEFAULT_WEEK)
    st.session_state.meta = copy.deepcopy(DEFAULT_META)
    st.session_state.due = copy.deepcopy(DEFAULT_DUE)
    st.session_state.ge_likes = copy.deepcopy(liking.DEFAULT)
    st.session_state.before = None
    forget_widgets()
    _bump()


def load_sample(minor="mathematics"):
    """A fictional Data Science student with a Mathematics minor who failed one class."""
    reset()
    st.session_state.profile = {**DEFAULT_PROFILE, "ready": True, "minor": minor, "sample": True, "decided": True}
    new = empty_plan()
    new["history"] = copy.deepcopy(SAMPLE_HISTORY)
    st.session_state.plan = new
    found = engine.make_routes(new, profile())
    best = next((r for r in found["routes"] if r["id"] == (found["comparison"] or {}).get("recommended")),
                found["routes"][0] if found["routes"] else None)
    if best:
        apply_route(best, found["start"])
    st.session_state.week["likes"] = ["gaps", "later"]
    st.session_state.week["course_ratings"] = {c: rating.note(n) for c, n in SAMPLE_RATINGS.items()}
    st.session_state.week["review"]["on"] = True
    st.session_state.week["watch"]["items"] = sample_watch(found["start"])
    st.session_state.due["items"] = sample_due()
    st.session_state.meta["questions"] = SAMPLE_QUESTION
    _bump()


def is_sample():
    """The made-up student, also after changes, and in plans saved before the mark existed."""
    history = plan()["history"]
    return bool(profile().get("sample")) or all(row in history for row in SAMPLE_HISTORY)


def sample_watch(term):
    """The sample student wants a seat in one posted section and in any section of a class without posted times."""
    planned = plan()["quarters"].get(term, [])
    posted = {c: [b["crn"] for b in REAL_OFFERINGS.get(term, {}).get(c, []) if b.get("crn")] for c in planned}
    known = next((c for c in planned if len(posted[c]) > 1), None)
    other = next((c for c in planned if not posted[c]), None)
    items = watch.put([], term, known, posted[known][1:2]) if known else []
    return watch.put(items, term, other) if other else items


def sample_due(today=None):
    """Made-up due dates for the sample student: three finished (to learn from), one late and four ahead."""
    today = today or dt.date.today()
    rows = [("pastproj1", "project", "ECS 032A", "Project 2", -40, 6, 9),
            ("pastpaper1", "project", "SOC 001", "Final paper", -25, 5, 8),
            ("pastexam1", "exam", "MAT 021A", "Final exam", -30, 8, 7),
            ("lateprobset0", "homework", "ECS 032B", "Problem set 0", -2, 2, None),
            ("upessay1", "project", "UWP 007", "Essay 1", 6, 4, None),
            ("upprobset1", "homework", "ECS 032B", "Problem set 1", 4, 3, None),
            ("upexam1", "exam", "MAT 021B", "Midterm 1", 9, 6, None),
            ("upproj1", "project", "STA 035A", "Project 1", 16, 8, None)]
    items = [dict(id=i, kind=k, course=c, title=t, due=(today + dt.timedelta(days=d)).isoformat(), hours=float(h),
                  actual=None if a is None else float(a), done=a is not None, steps_done=[])
             for i, k, c, t, d, h, a in rows]
    items[3]["steps_done"] = [0]  # Problem set 0: started, never turned in as finished.
    return items


# ---- Due dates. Each returns None on success or a plain message.

def add_due(course, title, kind, when, hours):
    import secrets
    title = (title or "").strip()
    item = dict(id=secrets.token_hex(4), kind=kind, course=(course or "").strip()[:16], title=title,
                due=when.isoformat(), hours=float(hours) if hours else deadlines.KINDS[kind]["guess"],
                actual=None, done=False, steps_done=[])
    error = deadlines.check(due()["items"] + [item])
    if error:
        return error
    due()["items"].append(item)
    _bump()
    return None


def _due_item(item_id):
    return next((i for i in due()["items"] if i["id"] == item_id), None)


def set_due_step(item_id, index, on):
    item = _due_item(item_id)
    if item:
        steps = set(item.get("steps_done") or [])
        steps.add(index) if on else steps.discard(index)
        item["steps_done"] = sorted(steps)


def finish_due(item_id, actual):
    item = _due_item(item_id)
    if not item:
        return "That due date is gone."
    if actual is not None and not 0 < float(actual) <= deadlines.LIMITS["hours"]:
        return "Use 0.5 to 200 hours."
    item["done"] = True
    item["actual"] = float(actual) if actual else None
    _bump()
    return None


def reopen_due(item_id):
    item = _due_item(item_id)
    if item:
        item["done"] = False
        item["actual"] = None
        _bump()


def remove_due(item_id):
    due()["items"] = [i for i in due()["items"] if i["id"] != item_id]
    _bump()


def set_per_day(hours):
    due()["per_day"] = min(max(float(hours), PER_DAY[0]), PER_DAY[1])


def set_step_plan(item_id, index, text):
    """When and where the student will do one step ("2pm, Shields Library")."""
    item = _due_item(item_id)
    if not item:
        return
    plans = dict(item.get("plans") or {})
    # Shown inside :blue[...] on Due dates, so square brackets become round ones.
    text = " ".join((text or "").split()).replace("[", "(").replace("]", ")")[:60]
    if text:
        plans[str(index)] = text
    else:
        plans.pop(str(index), None)
    item["plans"] = plans


def questions():
    """The student's own questions for an advisor, as typed (one a line)."""
    return st.session_state.meta.get("questions", "")


def set_questions(text):
    """Save the student's own advisor questions. None, or a plain message."""
    error = advising.check_questions(text)
    if error:
        return error
    st.session_state.meta["questions"] = "\n".join(advising.own_questions(text))
    return None


def finish_reset(today=None):
    due()["reset"] = (today or dt.date.today()).isoformat()
    _bump()


def snapshot():
    p = plan()
    return {"app": APP, "version": VERSION, "saved": dt.date.today().isoformat(),
            "profile": profile(),
            "plan": {"history": p["history"], "quarters": {t: c for t, c in p["quarters"].items() if c},
                     "exams": p.get("exams", [])},
            "kept": st.session_state.kept, "locks": locks(), "week": week(), "meta": st.session_state.meta,
            "due": due(), "ge_likes": ge_likes(), "before": st.session_state.before}


def export_text():
    return json.dumps(snapshot(), ensure_ascii=False, indent=1)


def import_text(text):
    """Replace everything with a saved plan. None on success, else a message.

    The whole file is read and checked first, so one that can't be opened changes nothing.
    """
    try:
        error, found = _read(text)
    except (TypeError, ValueError, KeyError, AttributeError, RecursionError):
        return DAMAGED  # A value of a kind the checks below don't expect.
    if error:
        return error
    before = found.pop("before")
    for key, value in found.items():
        st.session_state[key] = value
    _set_skipped(profile().get("skipped") or [])
    st.session_state.before = before
    forget_widgets()
    _bump()
    return None


def _trimmed(saved):
    """A plan without stray spaces around its words. The check ignores them, but nothing else does."""
    return dict(saved, history=[{k: (v.strip() or None if isinstance(v, str) else v) for k, v in row.items()} for row in saved["history"]],
                quarters={t: [c.strip() for c in codes] for t, codes in saved["quarters"].items()})


def _read(text):
    """(None, everything a saved plan holds), or (a message, None)."""
    try:
        data = json.loads(text.removeprefix("\ufeff"))  # Some editors put this mark at the start of a file.
    except (ValueError, TypeError):
        return "That file isn't a saved plan from this app.", None
    if not isinstance(data, dict) or data.get("app") != APP:
        return "That file isn't a saved plan from this app.", None
    if data.get("version") != VERSION:
        return "That plan was saved by a different version of this app.", None
    p = {**DEFAULT_PROFILE, **(data.get("profile") or {})}
    if isinstance(p.get("load"), int) and 8 <= p["load"] <= 24:
        # Plans saved before the 12-17 range keep the nearest allowed load.
        p["load"] = min(max(p["load"], LOADS[0]), LOADS[-1])
    error = check_profile(p)
    if error:
        return error, None
    raw = data.get("plan") or {}
    new = empty_plan()
    if (not isinstance(raw.get("history", []), list) or not isinstance(raw.get("quarters", {}), dict)
            or not isinstance(raw.get("exams", []), list)):
        return DAMAGED, None
    new["history"] = raw.get("history", [])
    if raw.get("exams"):
        new["exams"] = raw["exams"]
    for t, codes in raw.get("quarters", {}).items():
        if t not in TERMS:
            return "That saved plan has a quarter this app doesn't plan for.", None
        new["quarters"][t] = codes
    error = engine.validate(new)
    if error:
        return error, None
    new = _trimmed(new)
    new["quarters"] = _still_ahead(new)  # Older saved plans kept a failed class in the quarter it was failed.
    if "decided" not in (data.get("profile") or {}) and (new["history"] or any(new["quarters"].values())):
        p["decided"] = True  # Saved before the app asked about switching. A student with classes already knows their major.
    w = {**copy.deepcopy(DEFAULT_WEEK), **(data.get("week") or {})}
    if (not isinstance(w.get("picks"), dict) or not isinstance(w.get("likes"), list)
            or any(v not in ("later", "gaps", "days") for v in w["likes"])
            or any(not isinstance(v, int) or not 0 <= v <= 2 for v in w["picks"].values())):
        return "That saved plan has schedule settings this app doesn't understand.", None
    error = (engine.check_week(w) or review.check(w["review"]) or professors.check(w["difficulty"]) or rating.check(w["course_ratings"])
             or watch.check(w["watch"], TERMS, CATALOG["courses"]))
    if error:
        return error, None
    if any(day not in range(5) for busy in w["blocked"] for day in busy["days"]):
        return "That saved plan has a busy time on a day this app doesn't show.", None
    likes = data.get("ge_likes") or {}
    error = liking.check(likes)
    if error:
        return error, None
    meta = {**DEFAULT_META, **(data.get("meta") or {})}
    saved_due = {**DEFAULT_DUE, **(data.get("due") or {})}
    error = deadlines.check(saved_due.get("items"))
    if error:
        return error, None
    per_day = saved_due.get("per_day")
    if isinstance(per_day, bool) or not isinstance(per_day, (int, float)) or not PER_DAY[0] <= per_day <= PER_DAY[1]:
        return "That saved plan has due-date settings this app doesn't understand.", None
    last_reset = saved_due.get("reset")
    try:
        last_reset = None if last_reset is None else dt.date.fromisoformat(last_reset).isoformat()
    except (TypeError, ValueError):
        return "That saved plan has due-date settings this app doesn't understand.", None
    error = advising.check_questions(meta.get("questions") or "")
    if error:
        return "That saved plan has advisor questions this app can't read. " + error, None
    kept = [c for c in data.get("kept") or [] if isinstance(c, str)]
    planned = {c for codes in new["quarters"].values() for c in codes}
    locked = [c for c in data.get("locks") or [] if isinstance(c, str) and c in planned]
    reasons = meta.get("reasons") if isinstance(meta.get("reasons"), dict) else {}
    reasons = {c: why for c, why in reasons.items() if isinstance(why, str)}
    slots = meta.get("slots") if isinstance(meta.get("slots"), dict) else {}
    slots = {c: [a for a in v if isinstance(a, str)] for c, v in slots.items()
             if c in planned and isinstance(v, list)}
    return None, dict(
        profile=p, plan=new, kept=kept, locks=locked,
        week={**w, "course_ratings": rating.keep(w["course_ratings"], new["history"])},
        ge_likes={**copy.deepcopy(liking.DEFAULT), **likes},
        due={"items": saved_due["items"], "per_day": float(per_day), "reset": last_reset},
        meta=dict(route=str(meta.get("route", ""))[:80], reasons=reasons,
                  swaps=meta.get("swaps") if isinstance(meta.get("swaps"), dict) else {},
                  slots=slots, questions=meta.get("questions") or ""),
        before=_saved_before(data.get("before"), new["history"]))


def has_data():
    p = plan()
    return bool(p["history"] or p.get("exams") or any(p["quarters"].values()) or due()["items"])
