"""Each visitor's plan lives only in their own browser session.

Nothing personal is stored on the server. Students keep their work by saving
a small file ("Save my plan") or by letting this browser remember it (see
device.py). Every change goes through the same validation as the web API.
"""
from __future__ import annotations

import copy
import datetime as dt
import json

import streamlit as st

from . import engine
from .engine import CATALOG, DS, TERMS

APP = "aggie-course-planner"
VERSION = 1
WIDGET_PREFIX = "w_"

DEFAULT_PROFILE = dict(major=DS, tracks={DS: "foundations"}, graduation="Spring 2030", load=16,
                       summers=False, ready=False)
DEFAULT_WEEK = dict(custom={}, blocked=[], pins={}, picks={}, likes=["gaps"])
DEFAULT_META = dict(route="", reasons={}, swaps={}, slots={})
LOADS = range(12, 18)  # units a quarter the plan allows: full time (12) through 17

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
    _bump()
    return None


def planned_term(code):
    return next((t for t, codes in plan()["quarters"].items() if code in codes), None)


def add_history(course, term, grade):
    new = copy.deepcopy(plan())
    status = "in_progress" if grade is None else "completed"
    new["history"].append(dict(course=course, status=status, grade=grade, term=term))
    # Taking it now or done: it no longer belongs in a future quarter.
    if grade is None or grade not in ("F", "NP", "D+", "D", "D-", "W", "I"):
        for t, codes in new["quarters"].items():
            new["quarters"][t] = [c for c in codes if c != course]
    return set_plan(new)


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


def locks():
    return st.session_state.get("locks", [])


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


def apply_route(route, start):
    """Use a generated route from `start` on. Earlier quarters stay as they are."""
    new = copy.deepcopy(plan())
    later = TERMS[TERMS.index(start):]
    for t in later:
        new["quarters"][t] = list(route["quarters"].get(t, []))
    error = set_plan(new)
    if not error:
        st.session_state.meta = dict(route=route["label"], reasons=route.get("reasons", {}),
                                     swaps=route.get("swaps", {}), slots=route.get("slots", {}))
    return error


def set_profile(**changes):
    new = {**profile(), **changes}
    error = check_profile(new)
    if error:
        return error
    st.session_state.profile = new
    _bump()
    return None


def check_profile(p):
    if p.get("major") not in CATALOG["majors"]:
        return "Pick a major from the list."
    if p.get("graduation") not in TERMS:
        return "Pick a graduation quarter from the list."
    if not isinstance(p.get("load"), int) or p["load"] not in LOADS:
        return f"Pick between {LOADS[0]} and {LOADS[-1]} units a quarter."
    if not isinstance(p.get("summers"), bool) or not isinstance(p.get("ready", False), bool):
        return "That saved plan has a setting this app doesn't understand."
    tracks = p.get("tracks") or {}
    if not isinstance(tracks, dict) or any(
            not isinstance(v, str) or v not in engine.tracks_for(k) for k, v in tracks.items()):
        return "Pick a track from the list."
    return None


# ---- Whole-plan actions

def reset():
    st.session_state.profile = copy.deepcopy(DEFAULT_PROFILE)
    st.session_state.plan = empty_plan()
    st.session_state.kept = []
    st.session_state.locks = []
    st.session_state.week = copy.deepcopy(DEFAULT_WEEK)
    st.session_state.meta = copy.deepcopy(DEFAULT_META)
    forget_widgets()
    _bump()


def load_sample():
    """A fictional Data Science student who failed one class."""
    reset()
    st.session_state.profile = {**DEFAULT_PROFILE, "ready": True}
    new = empty_plan()
    new["history"] = copy.deepcopy(SAMPLE_HISTORY)
    st.session_state.plan = new
    found = engine.make_routes(new, profile())
    best = next((r for r in found["routes"] if r["id"] == (found["comparison"] or {}).get("recommended")),
                found["routes"][0] if found["routes"] else None)
    if best:
        apply_route(best, found["start"])
    st.session_state.week["likes"] = ["gaps", "later"]
    _bump()


def snapshot():
    p = plan()
    return {"app": APP, "version": VERSION, "saved": dt.date.today().isoformat(),
            "profile": profile(),
            "plan": {"history": p["history"], "quarters": {t: c for t, c in p["quarters"].items() if c},
                     "exams": p.get("exams", [])},
            "kept": st.session_state.kept, "locks": locks(), "week": week(), "meta": st.session_state.meta}


def export_text():
    return json.dumps(snapshot(), ensure_ascii=False, indent=1)


def import_text(text):
    """Replace everything with a saved plan. None on success, else a message."""
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return "That file isn't a saved plan from this app."
    if not isinstance(data, dict) or data.get("app") != APP:
        return "That file isn't a saved plan from this app."
    if data.get("version") != VERSION:
        return "That plan was saved by a different version of this app."
    p = {**DEFAULT_PROFILE, **(data.get("profile") or {})}
    if isinstance(p.get("load"), int) and 8 <= p["load"] <= 24:
        # Plans saved before the 12-17 range keep the nearest allowed load.
        p["load"] = min(max(p["load"], LOADS[0]), LOADS[-1])
    error = check_profile(p)
    if error:
        return error
    raw = data.get("plan") or {}
    new = empty_plan()
    if (not isinstance(raw.get("history", []), list) or not isinstance(raw.get("quarters", {}), dict)
            or not isinstance(raw.get("exams", []), list)):
        return "That saved plan is damaged."
    new["history"] = raw.get("history", [])
    if raw.get("exams"):
        new["exams"] = raw["exams"]
    for t, codes in raw.get("quarters", {}).items():
        if t not in TERMS:
            return "That saved plan has a quarter this app doesn't plan for."
        new["quarters"][t] = codes
    error = engine.validate(new)
    if error:
        return error
    w = {**DEFAULT_WEEK, **(data.get("week") or {})}
    if (not isinstance(w.get("picks"), dict) or not isinstance(w.get("likes"), list)
            or any(v not in ("later", "gaps", "days") for v in w["likes"])
            or any(not isinstance(v, int) or not 0 <= v <= 2 for v in w["picks"].values())):
        return "That saved plan has schedule settings this app doesn't understand."
    error = engine.check_week(w)
    if error:
        return error
    meta = {**DEFAULT_META, **(data.get("meta") or {})}
    kept = [c for c in data.get("kept") or [] if isinstance(c, str)]
    planned = {c for codes in new["quarters"].values() for c in codes}
    locked = [c for c in data.get("locks") or [] if isinstance(c, str) and c in planned]
    slots = meta.get("slots") if isinstance(meta.get("slots"), dict) else {}
    slots = {c: [a for a in v if isinstance(a, str)] for c, v in slots.items()
             if c in planned and isinstance(v, list)}
    st.session_state.profile = p
    st.session_state.plan = new
    st.session_state.kept = kept
    st.session_state.locks = locked
    st.session_state.week = w
    st.session_state.meta = dict(route=str(meta.get("route", ""))[:80],
                                 reasons=meta.get("reasons") if isinstance(meta.get("reasons"), dict) else {},
                                 swaps=meta.get("swaps") if isinstance(meta.get("swaps"), dict) else {},
                                 slots=slots)
    forget_widgets()
    _bump()
    return None


def has_data():
    p = plan()
    return bool(p["history"] or p.get("exams") or any(p["quarters"].values()))
