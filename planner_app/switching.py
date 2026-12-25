"""Switch major: the planned classes you'd no longer need, and switching the plan with a preview."""
from __future__ import annotations

import streamlit as st

from backend import minors

from . import engine, state, ui, words


def _units(codes):
    return f"{sum(words.units(c) for c in codes):g} units"


def _minor_facts(code):
    """What the student's minor has to do with a class they could skip, when its list has the class."""
    minor = state.profile().get("minor")
    if not minor or not minors.listed(minor, code):
        return []
    line = f"It's on the {minors.name(minor)}'s list too, but your other classes already cover that."
    rule = minors.share_rule(engine.CATALOG, minor, state.profile()["major"])
    if rule["status"] == minors.REVIEW:
        line += (" We couldn't check how many classes can count for both your major and minor. :orange-badge[needs review] "
                 f"[Source ↗]({rule['source']})")
    return [line]


def statistics_note(codes, minor=None):
    """The classes in a minor (the student's own by default) that need statistics these classes don't cover, or None."""
    minor, mine = minor or state.profile().get("minor"), [c for c in codes if c in minors.STATS]
    found = minor and mine and engine.minor_statistics(minor, mine)
    if not found:
        return None
    needs, takes = found
    shown = needs if len(needs) <= 6 else needs[:5]
    more = f" and {len(needs) - len(shown)} more" if len(needs) > len(shown) else ""
    one = len(needs) == 1
    return (f"{'One class' if one else 'Some classes'} on the {minors.name(minor)}'s list {'needs' if one else 'need'} statistics first: "
            f"{words.codes(shown)}{more}. {'It takes' if one else 'They take'} "
            f"{words.join_or(takes)}. {words.join_and(mine)} {'isn' if len(mine) == 1 else 'aren'}'t on the catalog's list for "
            f"{'it' if len(needs) == 1 else 'them'}, so don't count on {'it' if len(mine) == 1 else 'them'} unless the department says so.")


def _facts(row, also=None):
    """What to know before dropping one class: when it's planned, what it was for, and what happens without it."""
    lines = [row["term"] + (f" · Was for {row['was'][0]}" if row["was"] else "")]
    if row.get("counts"):
        lines.append(f"Only counts for a GE now ({words.join_and(row['counts'])}). Skip it and the plan picks another GE.")
    if row.get("option"):
        lines.append(f"It could also fill {row['option']}, but your other classes already do.")
    if row["retake"]:
        lines.append(f":orange[:material/warning:] It's a retake. If you skip it, the {row['retake']} stays in your GPA.")
    lines += _minor_facts(row["course"])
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
    first = not any(state.plan()["quarters"].values())
    for label, codes in (("Taken out", found["removed"]), ("Classes in this plan" if first else "Added", found["added"]),
                         ("Moved to another quarter", found["moved"])):
        if codes:
            lines.append(f"**{label}** ({len(codes)} · {_units(codes)}): " + words.codes(codes))
    if stay:
        lines.append(f"**{why}, so they stay:** " + words.codes(stay))
    st.markdown("\n\n".join(lines))
    ui.over_note(route)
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
                    f"- {c} {words.course_title(c)}" + (" :blue-badge[New]" if c in added and not first else "") for c in codes))


def _preview(found, info, target, track):
    first = not any(state.plan()["quarters"].values())
    title = "Your first plan" if first and found["route"] else "Switch my plan"
    st.dialog(title, width="large")(_preview_body)(found, info, target, track, first)


def _preview_body(found, info, target, track, first):
    """What the new plan changes, before it's saved. first: there's no plan yet, so this makes one."""
    profile = state.profile()
    route = found["route"]
    again = profile["major"] == target
    if first and route:
        now = words.major_name(engine.major_now(profile))
        st.markdown(f"This plan is for **{words.end(info['name'])}** It doesn't file anything with UC Davis. You're in {now} until your "
                    "switch is approved, so we plan classes you can take now.")
    else:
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
        if route and st.button("Use this plan" if first else "Update my plan" if again else "Switch my plan", type="primary",
                               icon=":material/check:" if first else ":material/swap_horiz:"):
            switch(route)
        if first and route:
            if st.button("Compare plan styles", help="Opens Graduation plan, where you pick from three plans for this major."):
                switch()
            return
        if not again and st.button("Only change my major", type="secondary" if route else "primary",
                     help="Keeps every class where it is now. You can fix the plan yourself."):
            switch()
        if not first:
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


def _one(target, row, chosen, late=None):
    code = row["course"]
    with st.container(gap=None, key=f"skipbox_{code}"):
        _box(target, f"Skip {_name(code)}", [row], chosen, f"w_skip_{code}")
        st.caption("  \n".join([_facts(row, chosen["also"].get(code)), *([late] if late else [])]))


def _group(target, name, rows, chosen, late=None):
    if len(rows) == 1:
        _one(target, rows[0], chosen, late)
        return
    with st.container(gap=None, key=f"skipbox_{name}"):
        out = _box(target, f"Skip the **{name} series** ({len(rows)} classes)", rows, chosen, f"w_skip_{name}")
        lines = [", ".join(f"{r['course']} in {r['term']}" for r in rows) +
                 (f". {out} of {len(rows)} skipped." if 0 < out < len(rows) else ".")]
        lines += [f":orange[:material/warning:] {r['course']} is a retake. If you skip it, the {r['retake']} stays in your GPA."
                  for r in rows if r["retake"]]
        lines += [late] if late else []
        st.caption("  \n".join(lines))
    with st.expander(f"Choose {name} class by class"):
        for row in rows:
            _one(target, row, chosen)


def _gap(first, last):
    """How many quarters later the second one is, or 0."""
    return max(0, engine.quarters_between(first, last)) if first and last else 0


def _later(target, track, groups, chosen, picked, best, base, back):
    """{group: how much later keeping it makes the switch}, for the groups with an empty box."""
    if not chosen["route"] or not _gap(best["apply"], chosen["apply"]):
        return {}
    found = {}
    for name, rows in groups:
        codes = {r["course"] for r in rows}
        if codes & set(chosen["skipped"]):
            continue
        other = engine.switch_choice(*base, target, track, state.locks(), sorted(picked | codes), _prefer(), sorted(back))
        if not other["route"] or other["missing"]:
            continue
        late = _gap(other["apply"], chosen["apply"])
        if late:
            found[name] = (f":orange[:material/schedule:] Keeping {'it' if len(rows) == 1 else 'them'} makes the switch "
                           f"{words.plural(late, 'quarter')} later.")
    return found


BACK = "w_unskipping"  # Skipped classes whose box the student cleared. Nothing changes until they update the plan.


def _bring_back(codes, key):
    back = set(st.session_state.get(BACK) or ())
    st.session_state[BACK] = sorted(back | set(codes) if not st.session_state[key] else back - set(codes))


def _skipped_before(codes, back):
    """The classes the student already skipped, still with a box, so they can change their mind."""
    st.markdown("**You skipped these.** Clear a box to put the class back.")
    groups = _groups([dict(course=c) for c in sorted(codes)])
    half = (len(groups) + 1) // 2
    for column, part in zip(st.columns(2, gap="large"), (groups[:half], groups[half:])):
        with column:
            for name, rows in part:
                mine = [r["course"] for r in rows]
                for label, some in [(f"Skip the **{name} series** ({len(mine)} classes)", mine)] * (len(mine) > 1) + [
                        (f"Skip {_name(c)}", [c]) for c in mine]:
                    key = "w_still_skip_" + (some[0] if len(some) == 1 else name)
                    state.bind(key, not set(some) & back)
                    st.checkbox(label, key=key, on_change=_bring_back, args=(some, key))
    wanted = set(st.session_state.get(BACK) or ())
    if back - wanted:
        st.caption(f"{words.codes(sorted(back - wanted))} {'comes' if len(back - wanted) == 1 else 'come'} back too, because a class "
                   "you're putting back needs it first.")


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
                f", {words.plural(late, 'quarter')} later than the soonest we found" if late > 0 else ", the same as if you skipped them all"
                if chosen.get("kept") and found["apply"] == chosen["apply"] else ""))
        lines.append(f"- **Graduation:** {finish_words(chosen, goal)}")
    st.markdown("\n".join(lines))
    if not route:
        st.warning("We can't fit every class you're keeping into your quarters. Skip some more, or allow more units a "
                   "quarter.", icon=":material/warning:")
    elif found["finish"] and engine.TERMS.index(found["finish"]) < engine.TERMS.index(chosen["finish"]):
        st.caption(f":material/lightbulb: The classes you're keeping make your graduation "
                   f"{words.plural(_gap(found['finish'], chosen['finish']), 'quarter')} later. Skip more and you could finish in "
                   f"**{found['finish']}**.")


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


def _choose(found, info, current, target, track, soonest, base, back):
    """The list with a box for each class. Returns the plan that fits the student's choices.

    base: the plan and profile to check, with the classes in `back` in them again.
    """
    rows, name = [r for r in found["unneeded"] + found["only_ge"] if r["course"] not in back], info["name"]
    needs = f"{name}, a GE or your minor" if state.profile().get("minor") else f"{name} or a GE"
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
        chosen = engine.switch_choice(*base, target, track, state.locks(), sorted(picked), _prefer(), sorted(back))
        groups = _groups(sorted(boxes, key=lambda r: engine.TERMS.index(r["term"])))
        late = _later(target, track, groups, chosen, picked, found, base, back)
    half = (len(groups) + 1) // 2
    for column, part in zip(st.columns(2, gap="large"), (groups[:half], groups[half:])):
        with column:
            for label, members in part:
                _group(target, label, members, chosen, late.get(label))
    _stays(found, info)
    if not found["known"]:
        st.caption(f"We don't have every rule for {current}, so this list can include classes you picked just for units.")
    _pick_way(chosen)
    _summary(found, chosen, info, soonest)
    return chosen


def first(info, target, track):
    """With no plan yet there's nothing to skip: one button that makes the first plan for this major."""
    profile = state.profile()
    with st.spinner("Checking when you'd finish..."):
        found = engine.switch_plan(state.plan(), profile, target, track, state.locks(), prefer=_prefer())
    with st.container(border=True, key="card_first_plan"):
        st.subheader(f"Your plan for {words.major_name(target)}", anchor=False)
        st.markdown("You don't have a plan yet, so we'll make your first one for this major." + (
            f" You'd graduate in {finish_words(found, profile['graduation'])}." if found["route"] else ""))
        if st.button("Make a plan for this major", type="primary", icon=":material/route:", help="Shows the plan first."):
            _preview(found, info, target, track)
        st.caption("You can change your mind later. Your plan would change too, so it's easier to decide now.")


def card(info, target, track):
    """The list, the boxes and the switch button, for majors whose rules the app has."""
    profile = state.profile()
    now, again = engine.major_now(profile), profile["major"] == target
    current = words.major_name(now if again else profile["major"])
    base, back = (state.plan(), profile), []
    skipped = list(profile.get("skipped") or ()) if again else []
    if again and (wanted := [c for c in st.session_state.get(BACK) or () if c in skipped]):
        *base, back = engine.restore(*base, wanted)
    found = engine.switch_plan(*base, target, track, state.locks(), back, prefer=_prefer())
    soonest = ((info["milestones"] or {}).get("apply") or {}).get("term")
    with st.container(border=True, key="card_unneeded"):
        st.subheader("You won't need these if you switch", anchor=False)
        chosen = _choose(found, info, current, target, track, soonest, base, set(back))
        if skipped:
            _skipped_before(skipped, set(back))
            chosen = dict(chosen, kept=[*dict.fromkeys([*chosen.get("kept", ()), *back])], moved=[c for c in chosen["moved"] if c not in back],
                          added=[*back, *chosen["added"]])
            if back:
                st.markdown(f"**Put back:** {words.codes(back)}. " + (
                    f"You'd graduate in {finish_words(chosen, profile['graduation'])}." if chosen["route"] else ""))
        note = statistics_note([*(r["course"] for r in found["unneeded"] + found["only_ge"]), *skipped])
        if note:
            st.caption(f":material/info: {note}")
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
