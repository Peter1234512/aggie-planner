"""Get back on time: buttons that change the plan so it ends by the student's goal. engine.on_time finds them."""
from __future__ import annotations

import hashlib
import json

import streamlit as st

from backend import ontime

from . import engine, likes, state, ui, words

SECONDS = 4  # Once there is an option to show, stop looking for others after this long. "Look for more ways" goes on.
MORE = "on_time_more_for"
HOW = {"units": "Take up to {load} units every quarter", "summers": "Take summer classes",
       "both": "Take up to {load} units a quarter and summer classes"}


def _heavy(quarters):
    """"Take 17 units in Winter 2028 and 20 in Spring 2030"."""
    units = [n for _, n in quarters]
    if len(quarters) > 2:
        return f"Take {'' if min(units) == max(units) else 'up to '}{max(units):g} units in {len(quarters)} quarters"
    return "Take " + words.join_and([f"{n:g} units in {t}" if not i else f"{n:g} in {t}" for i, (t, n) in enumerate(quarters)])


def label(option, profile):
    """What the button says: the change itself."""
    if option["kind"] == "goal":
        return f"Change my goal to {option['change']['graduation']}"
    if option["kind"] == "move":
        moved = option["moved"]
        if option["summers"]:
            where = {t for _, _, t in moved}
            return f"Take {moved[0][0] if len(moved) == 1 else words.plural(len(moved), 'class', 'classes')} in {where.pop() if len(where) == 1 else 'summer'}"
        heavy = [(t, after) for t, (_, after) in option["units"].items() if after > engine.limit(profile, t)]
        if not heavy:
            return f"Move {moved[0][0]} to {moved[0][2]}" if len(moved) == 1 else f"Move {len(moved)} classes to earlier quarters"
        return _heavy(heavy)
    if option["how"] == "same":
        return "Add what's missing" if option["added"] and not option["out"] else "Rearrange my classes"
    if option["how"] == "heavy":
        return _heavy(list(option["change"]["heavier"].items())) + (", plus summer classes" if option["change"].get("summers") else "")
    return HOW[option["how"]].format(load=option["change"].get("load"))


def detail(option, profile):
    """What it does to the plan, in one or two short lines."""
    if option["kind"] == "goal":
        return (f"Nothing else we tried ends by {profile['graduation']}, even {ontime.HEAVY} units a quarter with summer classes. "
                "Ask an advisor what else could work.")
    if option["kind"] == "move":
        rows = []
        for term, (was, now) in option["units"].items():
            into = words.join_and([c for c, _, t in option["moved"] if t == term])
            rows.append(f"**{term}** gets {into} (" + (f"{was:g} → {now:g} units)" if now != was else f"still {now:g} units)"))
        run = "it runs" if len(option["moved"]) == 1 else "they run"
        return " · ".join(rows) + (f". Check that {run} in summer." if option["summers"] else ".")
    said = []
    if option["how"] == "heavy":
        said.append(", ".join(f"{t}: {n:g} units" for t, n in option["change"]["heavier"].items()) + ".")
    if option["how"] == "same":
        said.append(f"Still at most {profile['load']} units a quarter.")
    for codes, what in ((option["moves"], None), (option["added"], "in"), (option["out"], "out")):
        if codes and not what:
            said.append(f"{words.plural(len(codes), 'class changes', 'classes change')} quarters.")
        elif codes:
            said.append((words.join_and(codes) if len(codes) < 4 else words.plural(len(codes), "class", "classes"))
                        + f" {'comes' if len(codes) == 1 else 'come'} {what}.")
    return " ".join(said)


def different(options, profile):
    """Without a button that says the same as one before it. The first is the smaller change."""
    seen = {}
    for option in options:
        seen.setdefault(label(option, profile), option)
    return list(seen.values())


def _use(option, plan, profile, mine, base):
    route = base if option["kind"] == "move" else option["route"]
    if option["kind"] != "move" and route:  # New GE picks come from what the student likes.
        route = likes.on_route(route, plan, {**profile, **option["change"]}, state.ge_likes(), mine, state.week())
    error = state.finish_on_time(option, route)
    if error:
        ui.show_message(error)
        return
    st.session_state.pop("choosing", None)
    look = engine.four_year(state.plan(), state.profile())["outlook"]
    st.session_state.flash_ok = f"Your plan is updated. You'd graduate in {look['finish']}" + (", on time." if look["onTime"] else ".")


def _key(option):
    """The same for the same change, so a press can't pick another one after the list changes."""
    return "on_time_" + hashlib.sha1(json.dumps([option["kind"], option["change"], option.get("quarters")], sort_keys=True).encode()).hexdigest()[:10]


def card(plan, profile, mine, locked, base=None):
    """The buttons. True when there's at least one. base: the new plan these would change, when it isn't saved yet."""
    goal = profile["graduation"]
    everything = st.session_state.get(MORE) == goal
    with st.spinner(f"Finding ways to graduate by {goal}..."):
        found = engine.on_time(plan, profile, mine, locked, None if everything else SECONDS)
    options, stuck = different(found["options"], profile), found["stuck"]
    if not options and not stuck:
        return False
    real = [o for o in options if o["kind"] != "goal"]
    with st.container(border=True, key="card_on_time", gap="small"):
        st.subheader(f"Graduate by {goal}" if real or stuck else "Pick a later goal", anchor=False)
        if real:
            st.markdown("Pick one and your plan changes right away. We tried each one, and it gets you there on time. You can undo it.")
        if stuck:
            it, they, its = ("it", "it stays", "is") if len(stuck) == 1 else ("them", "they stay", "are")
            st.markdown(f"**{words.join_and(stuck)}** {its} locked after your goal, so {they} there. Unlock {it} to see what works.")
            if st.button(f"Unlock {words.join_and(stuck)}", icon=":material/lock_open:", key="on_time_unlock", type="primary"):
                for code in stuck:
                    state.set_lock(code, False)
                st.rerun()
        for index, option in enumerate(options):
            with st.container(gap="xsmall"):
                if st.button(label(option, profile), key=_key(option), type="primary" if real and not index else "secondary",
                             icon=":material/flag:" if option["kind"] == "goal" else ":material/bolt:"):
                    _use(option, plan, profile, mine, base)
                    st.rerun()
                st.caption(detail(option, profile))
        if found["more"] and st.button("Look for more ways", icon=":material/search:", type="tertiary", key="on_time_more"):
            st.session_state[MORE] = goal
            st.rerun()
        most = max((n for o in real for n in _totals(o).values()), default=0)
        if most > ontime.PASS_ONE:
            st.caption(f"UC Davis lets you sign up for {ontime.PASS_ONE} units in Pass One and {ontime.PASS_TWO} in Pass Two"
                       + (f". To go over {ontime.PASS_TWO}, add the last class in Schedule Adjustment, if it still has room" if most > ontime.PASS_TWO else "")
                       + f" ([catalog ↗]({ontime.SOURCE})). Ask an advisor before a heavy quarter.")
    return True


def _totals(option):
    return {t: after for t, (_, after) in option["units"].items()} if option["kind"] == "move" else option["units"]
