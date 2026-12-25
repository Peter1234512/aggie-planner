"""Add my GEs to my plan: the preview on Pick GEs. engine.add_ges does the planning."""
from __future__ import annotations

import streamlit as st

from backend import ge_picker

from . import engine, ge_counts, likes, progress, state, ui, words
from .engine import TERMS

OPEN = "ge_adding"


def _free(plan, roles, reasons):
    """Planned classes that only fill units, so they can make room."""
    retakes = progress.retakes(plan)
    return [c for codes in plan["quarters"].values() for c in codes
            if progress.kind(c, roles, reasons, retakes)[0] == "free"]


def button(plan, profile, to_go):
    """The button itself, with what it will do. Nothing when every GE is covered."""
    if not to_go:
        return
    if not engine.modeled(profile["major"]):
        st.caption(f"We don't have every rule for {words.major_name(profile['major'])} yet, so we can't place your GEs for "
                   "you. Add them yourself below.")
        return
    if st.button("Add my GEs to my plan", type="primary", icon=":material/auto_fix_high:"):
        st.session_state[OPEN] = True
        st.rerun()
    st.caption("Puts every GE you still need next to your other classes. You see it all before it's saved."
               if progress.future_terms(plan, profile) else
               "You don't have a plan yet, so this makes the whole plan: your major, minor and GE classes. You see it all "
               "before it's saved.")


def _close():
    st.session_state.pop(OPEN, None)


def _fixes(plan, profile, mine, free):
    """Only changes that work when the planner tries them."""
    with st.spinner("Trying what would fix it..."):
        fixes = engine.ge_fixes(plan, profile, mine, free)
    if not fixes:
        st.caption("More units a quarter and summer classes don't fix it. Take out or unlock a class you don't need, or "
                   "ask an advisor.")
        return
    st.markdown("**This would fix it:**")
    for index, (what, change, finish) in enumerate(fixes):
        if st.button(what, key=f"ge_fix_{index}", icon=":material/build:", help=f"You'd finish in {finish}."):
            ui.show_message(state.set_profile(**change), "Changed your goals.")
            st.rerun()


def _by_quarter(plan, new, fresh, counts, week, extra):
    """Each quarter that gets a class: its units before and after, and what each new class is for."""
    for term in TERMS:
        codes = [c for c in new["quarters"].get(term, []) if c in fresh]
        if not codes:
            continue
        before = sum(map(words.units, plan["quarters"].get(term, [])))
        after = sum(map(words.units, new["quarters"][term]))
        lines = [f"**{term}** · {before:g} → {after:g} units"]
        for code in codes:
            fills = words.join_and(counts.get(code) or ["Units toward 180"])
            when = ui.times_words(term, new["quarters"][term], code, week)
            unit = " · keeps you at 180 units" if code in extra and code in counts else ""
            lines.append(f"- **{code}** {words.course_title(code)}  \n  :gray[{fills}{unit} · {when}]")
        st.markdown(lines[0] + "\n\n" + "\n".join(lines[1:]))


def view(plan, profile):
    """The preview: what goes in, where, what it's for, and when the student would finish."""
    reasons = st.session_state.meta.get("reasons", {})
    mine = state.own_picks()
    free = _free(plan, progress.roles(engine.evaluate(plan, profile)), reasons)
    week = state.week()
    st.header("Add your GEs", anchor=False)
    with st.spinner("Finding room for your GEs..."):
        found = engine.add_ges(plan, profile, mine, free, week)
    route = found["route"]
    if not route:
        full = [f"**{t}** already has {n:g} units of classes you added, more than the {engine.limit(profile, t)} you'd like" for t, n in found["full"]]
        st.warning("We couldn't fit your GEs in. " + (words.join_and(full) + ". Move or remove some first." if full else
                                                      " ".join(found["messages"][:2])), icon=":material/warning:")
        _fixes(plan, profile, mine, free)
        if st.button("Cancel"):
            _close()
            st.rerun()
        return
    # New GEs come from what the student likes. Classes that were already planned stay.
    route = likes.on_route(route, plan, profile, state.ge_likes(), [c for q in plan["quarters"].values() for c in q], week)
    new, why = state.with_route(route, found["start"])
    evaluation = engine.evaluate(new, profile)
    counts = ge_picker.counters(evaluation)
    covered = not any(r["need"] for r in [counts["total"], *counts["areas"], *counts["skills"]]) if not counts["cert"] else True
    ahead = lambda p: {c: t for t in TERMS[TERMS.index(found["start"]):] for c in p["quarters"].get(t, [])}  # noqa: E731
    old, now = ahead(plan), ahead(new)
    fresh = [c for c in now if c not in old]
    moved = [f"{c} to {now[c]}" for c in old if c in now and now[c] != old[c]]
    out = [c for c in old if c not in now]
    extra = [c for c in fresh if why.get(c, "").startswith("Elective")]
    done = progress.finish(new, profile, evaluation)
    finish = route["finishTerm"] or done["last"]
    said = "Every GE is covered" if covered else "Some GEs are still open"
    if found["on_time"]:
        st.success(f"{said}, and you'd finish in **{finish}**, on time.", icon=":material/check_circle:")
    else:
        st.warning(f"{said}, but it doesn't all fit by {profile['graduation']}. You'd finish in **{finish}**.",
                   icon=":material/schedule:")
        _fixes(plan, profile, mine, free)
    ui.over_note(route)
    if done["missing"]:
        st.caption("Still missing after this: " + ", ".join(r["label"] for r in done["missing"][:6]) + ".")
    with st.container(horizontal=True):
        if st.button("Use this plan", type="primary", icon=":material/check:"):
            error = state.use_plan(route, found["start"])
            if not error:
                _close()
                st.session_state.flash_ok = f"Added {words.plural(len(fresh), 'class', 'classes')} to your plan."
            ui.show_message(error)
            st.rerun()
        if st.button("Cancel"):
            _close()
            st.rerun()
    with st.container(border=True, key="card_ge_new", gap="small"):
        st.subheader(words.plural(len(fresh), "new class", "new classes"), anchor=False)
        if extra:
            st.caption(f"{words.plural(len(extra), 'class', 'classes')} here {'is' if len(extra) == 1 else 'are'} only so you still "
                       "reach 180 units. Swap for anything you like.")
        _by_quarter(plan, new, fresh, progress.counts_for(evaluation), week, extra)
    if moved:
        st.markdown(f"**These would move:** {words.join_and(moved)}.")
    if out:
        st.markdown(f"**These would come out:** {words.codes(out)}.")
    most = max((sum(map(words.units, q)) for q in new["quarters"].values()), default=0)
    st.caption(f"Classes you added, moved or locked stay where they are. No quarter goes over {max(most, profile['load']):g} units. "
               "Where it says no times yet, check Schedule Builder before you sign up.")
    if ge_counts.late(dict(plan, quarters={t: [c for c in q if c in fresh] for t, q in new["quarters"].items()})):
        st.caption("GE labels after Summer 2027 are a guess from this year's catalog. Check each new catalog.")
