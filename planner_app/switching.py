"""Switch major: the planned classes you'd no longer need, and switching the plan with a preview."""
from __future__ import annotations

import streamlit as st

from . import engine, state, words


def _units(codes):
    return f"{sum(words.units(c) for c in codes):g} units"


def _facts(row, also=None):
    """What to know before dropping one class: when it's planned, what it was for, and what happens without it."""
    lines = [row["term"] + (f" · Was for {row['was'][0]}" if row["was"] else "")]
    if row.get("counts"):
        lines.append(f"Only counts for a GE now ({words.join_and(row['counts'])}). Skip it and the plan picks another GE.")
    if row.get("option"):
        lines.append(f"It could also fill {row['option']}, but your other classes already do.")
    if row["retake"]:
        lines.append(f":orange[:material/warning:] It's a retake. If you skip it, the {row['retake']} stays in your GPA.")
    if also:
        lines.append(f":blue[:material/link:] Comes out too. In your plan it needs {words.join_and(also)} first.")
    return "  \n".join(lines)


def _name(code):
    return f"**{code}** {words.course_title(code)}"


def finish_words(found, goal):
    if not found["finish"]:
        return "not known yet"
    late = engine.TERMS.index(found["finish"]) > engine.TERMS.index(goal) if found["finish"] in engine.TERMS else True
    return f"**{found['finish']}**, " + (f"after your goal of {goal}" if late else "on time")


def changes(found, profile, stay=(), why="Locked", target=None):
    """What a new plan changes: the finish date, classes in, out and moved, warnings, and the plan by quarter."""
    route = found["route"]
    lines = [f"**Graduation:** {finish_words(found, profile['graduation'])}"]
    if found.get("apply") and engine.major_now(profile) != target:
        lines.append(f"**You could apply:** {found['apply']}")
    if found["prep_done"]:
        lines.append("**Prep classes done:** " + ("already" if found["prep_done"] == "done" else found["prep_done"]))
    again = [c for c in found["added"] if c in (profile.get("skipped") or ())]
    if again:
        lines.append("**You skipped these before, but they're needed now:** " + words.codes(again))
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
                       "Go back and clear its box if you want to keep it.", icon=":material/warning:")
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
    again = profile["major"] == target
    st.markdown(("Your plan stays for" if again else f"From **{words.major_name(profile['major'])}** to") +
                f" **{info['name']}** in this planner only. It doesn't file anything with UC Davis, and you still have to apply.")
    if route:
        changes(found, profile, state.locks(), target=target)
    elif not found.get("prep_only"):
        st.warning("We couldn't fit a plan for this major with your goals. Try unlocking classes, more units a "
                   "quarter or a later graduation quarter. You can still change only your major.",
                   icon=":material/warning:")

    def switch(route=None):
        choice = dict(skipped=found.get("skipped", ()), keep=found.get("kept", ())) if route else {}
        error = state.switch_major(target, track, route, found["start"], **choice)
        if error:
            st.error(error, icon=":material/error:")
            return
        state.forget_widgets()
        st.switch_page("app_pages/plan.py")

    with st.container(horizontal=True, gap="small"):
        if route and st.button("Update my plan" if again else "Switch my plan", type="primary", icon=":material/swap_horiz:"):
            switch(route)
        if not again and st.button("Only change my major", type="secondary" if route else "primary",
                     help="Keeps every class where it is now. You can fix the plan yourself."):
            switch()
        st.download_button("Save my old plan first", state.export_text(), file_name="my-aggie-plan.json",
                           mime="application/json", icon=":material/download:", on_click="ignore", key="save_before_switch")
    st.caption("You can undo this on the Graduation plan page. Confirm with an advisor before you drop a class "
               "you're signed up for.")


# ---- The boxes: pick what to skip

PICKED = "w_skipping"  # Which boxes are checked, for which major. Cleared with the page's other form values.


def _picked(target):
    saved = st.session_state.get(PICKED) or {}
    return set(saved.get("codes", ())) if saved.get("major") == target else set()


def _pick(target, codes, key=None):
    """Check or clear the boxes for these classes. Without a key, exactly these are checked."""
    if key is None:
        new = set(codes)
    else:
        new = _picked(target) | set(codes) if st.session_state[key] else _picked(target) - set(codes)
    st.session_state[PICKED] = dict(major=target, codes=sorted(new))


def _groups(rows):
    """Classes with the same subject and number (STA 035A, 035B, 035C) go together, soonest first."""
    found = {}
    for row in rows:
        subject, number = row["course"].split()
        found.setdefault(f"{subject} {int(number[:3])}", []).append(row)
    return list(found.items())


def _box(target, label, rows, chosen, key):
    """One checkbox for these classes. A class that comes out with another one is checked and can't be cleared."""
    codes = [r["course"] for r in rows]
    out = [c for c in codes if c in chosen["skipped"]]
    state.bind(key, len(out) == len(codes))
    st.checkbox(label, key=key, disabled=all(c in chosen["also"] for c in codes), on_change=_pick, args=(target, codes, key))
    return len(out)


def _one(target, row, chosen):
    code = row["course"]
    with st.container(gap=None, key=f"skipbox_{code}"):
        _box(target, f"Skip {_name(code)}", [row], chosen, f"w_skip_{code}")
        st.caption(_facts(row, chosen["also"].get(code)))


def _group(target, name, rows, chosen):
    if len(rows) == 1:
        _one(target, rows[0], chosen)
        return
    with st.container(gap=None, key=f"skipbox_{name}"):
        out = _box(target, f"Skip the **{name} series** ({len(rows)} classes)", rows, chosen, f"w_skip_{name}")
        lines = [", ".join(f"{r['course']} in {r['term']}" for r in rows) +
                 (f". {out} of {len(rows)} skipped." if 0 < out < len(rows) else ".")]
        lines += [f":orange[:material/warning:] {r['course']} is a retake. If you skip it, the {r['retake']} stays in your GPA."
                  for r in rows if r["retake"]]
        st.caption("  \n".join(lines))
    with st.expander(f"Choose {name} class by class"):
        for row in rows:
            _one(target, row, chosen)


PREFER = "w_switch_prefer"
WAYS = {"switch": "Switching soonest", "graduate": "Graduating soonest"}


def _prefer():
    return st.session_state.get(PREFER) or "switch"


def _dates(option):
    return f"apply in {option['apply'] or 'a quarter we don’t know yet'}, graduate in {option['finish']}"


def _pick_way(chosen):
    """When the soonest switch and the soonest graduation are different plans, the student picks."""
    other = chosen.get("other")
    if not other:
        return
    both = {_prefer(): _dates(chosen), other["prefer"]: _dates(other)}
    state.bind(PREFER, _prefer())
    st.radio("The fastest switch and the fastest graduation are two different plans. Which matters more to you?", list(WAYS),
             format_func=lambda way: f"{WAYS[way]}: {both[way]}", key=PREFER)


def _summary(found, chosen, info, soonest):
    """What the checked boxes would do, before anything is saved."""
    goal, route = state.profile()["graduation"], chosen["route"]
    st.markdown("**If you switch with these choices**")
    out = chosen["skipped"]
    lines = ["- **Taken out:** " + (f"{words.plural(len(out), 'class', 'classes')}, {_units(out)}" if out else
                                    "nothing yet. Check a box to skip a class.")]
    if route:
        left = route["tally"]["remaining"]
        lines.append(f"- **Still needed to reach 180:** {left:g} units" +
                     ("" if left else f", because the new plan adds classes for {info['name']}"))
        if chosen["apply"]:
            late = engine.quarters_between(soonest, chosen["apply"]) if soonest else 0
            lines.append(f"- **You could apply:** {chosen['apply']}" + (
                f", {words.plural(late, 'quarter')} later than the soonest we found" if late > 0 else ""))
        lines.append(f"- **Graduation:** {finish_words(chosen, goal)}")
    st.markdown("\n".join(lines))
    if not route:
        st.warning("We can't fit every class you're keeping into your quarters. Skip some more, or allow more units a "
                   "quarter.", icon=":material/warning:")
    elif found["finish"] and engine.TERMS.index(found["finish"]) < engine.TERMS.index(chosen["finish"]):
        st.caption(f":material/lightbulb: The classes you're keeping make your plan longer. Skip more and you could finish "
                   f"in **{found['finish']}**.")


def _stays(found, info):
    """Classes on the list with no box, and why."""
    name, done = info["name"], {h["course"] for h in state.plan()["history"]}
    lines = []
    for row in found["unneeded"] + found["only_ge"]:
        if row["box"]:
            continue
        if row["locked"]:
            lines.append(f"- {_name(row['course'])}: :material/lock: Locked, so it stays in your plan.")
        elif row["repeats"]:
            why = "you already have" if row["repeats"] in done else f"{name} needs"
            lines.append(f"- {_name(row['course'])}: comes out if you switch. It overlaps **{row['repeats']}**, which {why}, "
                         "so you wouldn't get full credit for both.")
        elif found["route"]:
            lines.append(f"- {_name(row['course'])}: stays, because another class in the new plan needs it first.")
        else:
            lines.append(f"- {_name(row['course'])} · {row['term']}")
    if lines:
        st.markdown("\n".join(lines))


def _choose(found, info, current, target, track, soonest):
    """The list with a box for each class. Returns the plan that fits the student's choices."""
    rows, name = found["unneeded"] + found["only_ge"], info["name"]
    needs = f"{name}, a GE or your minor" if state.profile().get("minor") else f"{name} or a GE"
    if not any(state.plan()["quarters"].values()):
        st.markdown(f"You don't have planned classes yet. We can make a plan for {name}.")
        return found
    if not rows:
        st.markdown(f"None. Every class you've planned still counts for {needs}.")
        return found
    count = words.plural(len(rows), "planned class", "planned classes")
    if found["known"]:
        why = f"{'was' if len(rows) == 1 else 'were'} for {current}, and {name} doesn't ask for {'it' if len(rows) == 1 else 'them'}"
    else:
        why = f"{'isn' if len(rows) == 1 else 'aren'}'t on {name}'s list"
    st.markdown(f"**{count}** ({_units([r['course'] for r in rows])}) {why}. ")
    boxes = [r for r in rows if r["box"]]
    if not boxes:
        _stays(found, info)
        return found
    codes = [r["course"] for r in boxes]
    st.markdown("Check the ones you want to **skip**. A class you don't check stays in your plan.")
    picked = _picked(target) & set(codes)
    with st.container(horizontal=True, gap="small"):
        st.button(f"Skip all {len(codes)}", icon=":material/done_all:", key="skip_all", on_click=_pick, args=(target, codes),
                  disabled=picked == set(codes))
        st.button("Clear the boxes", icon=":material/remove_done:", key="skip_none", on_click=_pick, args=(target, ()),
                  disabled=not picked)
    with st.spinner("Checking your choices..."):
        chosen = engine.switch_choice(state.plan(), state.profile(), target, track, state.locks(), sorted(picked), _prefer())
    groups = _groups(sorted(boxes, key=lambda r: engine.TERMS.index(r["term"])))
    half = (len(groups) + 1) // 2
    for column, part in zip(st.columns(2, gap="large"), (groups[:half], groups[half:])):
        with column:
            for label, members in part:
                _group(target, label, members, chosen)
    _stays(found, info)
    if not found["known"]:
        st.caption(f"We don't have every rule for {current}, so this list can include classes you picked just for units.")
    _pick_way(chosen)
    _summary(found, chosen, info, soonest)
    return chosen


def card(info, target, track):
    """The list, the boxes and the switch button, for majors whose rules the app has."""
    profile = state.profile()
    now, again = engine.major_now(profile), profile["major"] == target
    current = words.major_name(now if again else profile["major"])
    found = engine.switch_plan(state.plan(), profile, target, track, state.locks(), prefer=_prefer())
    soonest = ((info["milestones"] or {}).get("apply") or {}).get("term")
    with st.container(border=True, key="card_unneeded"):
        st.subheader("You won't need these if you switch", anchor=False)
        chosen = _choose(found, info, current, target, track, soonest)
        if st.button("Update my plan with these choices" if again else "Switch my plan to this major", type="primary", icon=":material/swap_horiz:",
                     help="Shows what would change first."):
            _preview(chosen, info, target, track)
        st.caption("This is the app's own check with the 2026–27 catalog rules. A class only gets a box when nothing you need "
                   "waits on it. Confirm with an advisor before you drop a class you're signed up for.")


def only_major(info, target, track):
    """For majors where the app only has the prep classes: change the major, keep the classes."""
    st.caption(f"We only have the prep classes for {info['name']}, so we can't tell which planned classes you'd no "
               "longer need, or make a plan for it. Ask the department.")
    if st.button("Plan as if I switched", icon=":material/swap_horiz:"):
        _preview(dict(route=None, start=None, prep_only=True), info, target, track)
