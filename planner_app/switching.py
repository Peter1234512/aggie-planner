"""Switch major: the planned classes you'd no longer need, and switching the plan with a preview."""
from __future__ import annotations

import streamlit as st

from . import engine, state, words


def _units(codes):
    return f"{sum(words.units(c) for c in codes):g} units"


def _line(row):
    """One class you'd no longer need, with anything to know before dropping it."""
    text = f"**{row['course']}** {words.course_title(row['course'])} · {row['term']}"
    if row["was"]:
        text += f"  \n:gray[Was for {row['was'][0]}.]"
    if row["option"]:
        text += f" :gray[It could also fill {row['option']}, but your other classes already do.]"
    if row["retake"]:
        text += f"  \n:orange[:material/warning:] It's a retake. If you drop it, the {row['retake']} stays in your GPA."
    if row["locked"]:
        text += "  \n:material/lock: Locked, so it stays in your plan."
    return "- " + text


def finish_words(found, goal):
    if not found["finish"]:
        return "not known yet"
    late = engine.TERMS.index(found["finish"]) > engine.TERMS.index(goal) if found["finish"] in engine.TERMS else True
    return f"**{found['finish']}**, " + (f"after your goal of {goal}" if late else "on time")


def changes(found, profile, stay=(), why="Locked"):
    """What a new plan changes: the finish date, classes in, out and moved, warnings, and the plan by quarter."""
    route = found["route"]
    lines = [f"**Graduation:** {finish_words(found, profile['graduation'])}"]
    if found["prep_done"]:
        lines.append("**Prep classes done:** " + ("already" if found["prep_done"] == "done" else found["prep_done"]))
    for label, codes in (("Taken out", found["removed"]), ("Added", found["added"]),
                         ("Moved to another quarter", found["moved"])):
        if codes:
            lines.append(f"**{label}** ({len(codes)} · {_units(codes)}): " + words.codes(codes))
    if stay:
        lines.append(f"**{why}, so they stay:** " + words.codes(stay))
    st.markdown("\n\n".join(lines))
    for row in found["unneeded"]:
        if row["retake"] and row["course"] in found["removed"]:
            st.warning(f"**{row['course']}** is a retake. Without it, the {row['retake']} stays in your GPA. "
                       "Lock it on the Graduation plan page first if you want to keep it.", icon=":material/warning:")
    if found["missing"]:
        st.warning("The new plan still misses: " + ", ".join(found["missing"]) + ".", icon=":material/warning:")
    for row in found["problems"]:
        st.warning(f"**{row['course']}** in {row['term']}: {row['message']}", icon=":material/warning:")
    with st.expander("See the new plan by quarter", icon=":material/calendar_view_week:"):
        added = set(found["added"])
        for term in engine.TERMS:
            codes = route["quarters"].get(term)
            if codes:
                st.markdown(f"**{term}** · {_units(codes)}\n" + "\n".join(
                    f"- {c} {words.course_title(c)}" + (" :blue-badge[New]" if c in added else "") for c in codes))


@st.dialog("Switch my plan", width="large")
def _preview(found, info, target, track):
    profile = state.profile()
    route = found["route"]
    st.markdown(f"From **{words.major_name(profile['major'])}** to **{info['name']}** in this planner only. "
                "It doesn't file anything with UC Davis, and you still have to apply.")
    if route:
        changes(found, profile, state.locks())
    elif not found.get("prep_only"):
        st.warning("We couldn't fit a plan for this major with your goals. Try unlocking classes, more units a "
                   "quarter or a later graduation quarter. You can still change only your major.",
                   icon=":material/warning:")

    def switch(route=None):
        error = state.switch_major(target, track, route, found["start"])
        if error:
            st.error(error, icon=":material/error:")
            return
        state.forget_widgets()
        st.switch_page("app_pages/plan.py")

    with st.container(horizontal=True, gap="small"):
        if route and st.button("Switch my plan", type="primary", icon=":material/swap_horiz:"):
            switch(route)
        if st.button("Only change my major", type="secondary" if route else "primary",
                     help="Keeps every class where it is now. You can fix the plan yourself."):
            switch()
        st.download_button("Save my old plan first", state.export_text(), file_name="my-aggie-plan.json",
                           mime="application/json", icon=":material/download:", on_click="ignore", key="save_before_switch")
    st.caption("You can undo this on the Graduation plan page. Confirm with an advisor before you drop a class "
               "you're signed up for.")


def _unneeded(found, info, current):
    rows, name = found["unneeded"], info["name"]
    needs = f"{name}, a GE or your minor" if state.profile().get("minor") else f"{name} or a GE"
    if not any(state.plan()["quarters"].values()):
        st.markdown(f"You don't have planned classes yet. We can make a plan for {name}.")
        return
    if rows:
        count = words.plural(len(rows), "planned class", "planned classes")
        why = (f"{'counts' if len(rows) == 1 else 'count'} for {current} but not for {needs}" if found["known"] else
               f"{'does' if len(rows) == 1 else 'do'}n't count for {needs}")
        st.markdown(f"**{count}** ({_units([r['course'] for r in rows])}) {why}. "
                    "They still count toward your 180 units, so if you drop them, other classes have to fill those units.")
        half = (len(rows) + 1) // 2
        for column, part in zip(st.columns(2, gap="large"), (rows[:half], rows[half:])):
            column.markdown("\n".join(_line(r) for r in part))
    else:
        st.markdown(f"None. Every class you've planned still counts for {needs}.")
    if found["only_ge"]:
        st.markdown("**These would only count for a GE:** " + words.codes(r["course"] for r in found["only_ge"]) +
                    ". Keep one if you like it, or pick a GE that sounds more fun.")
    if not found["known"]:
        st.caption(f"We don't have every rule for {current}, so this list can include classes you picked just for units.")


def card(info, target, track):
    """The list and the switch button, for majors whose rules the app has."""
    profile = state.profile()
    current = words.major_name(profile["major"])
    found = engine.switch_plan(state.plan(), profile, target, track, state.locks())
    with st.container(border=True, key="card_unneeded"):
        st.subheader("You won't need these if you switch", anchor=False)
        _unneeded(found, info, current)
        if st.button("Switch my plan to this major", type="primary", icon=":material/swap_horiz:",
                     help="Shows what would change first."):
            _preview(found, info, target, track)
        st.caption("This is the app's own check with the 2026–27 catalog rules. No class you need for the new major "
                   "waits on the ones listed. Confirm with an advisor.")


def only_major(info, target, track):
    """For majors where the app only has the prep classes: change the major, keep the classes."""
    st.caption(f"We only have the prep classes for {info['name']}, so we can't tell which planned classes you'd no "
               "longer need, or make a plan for it. Ask the department.")
    if st.button("Plan as if I switched", icon=":material/swap_horiz:"):
        _preview(dict(route=None, start=None, prep_only=True), info, target, track)
