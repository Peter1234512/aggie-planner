"""Switch major, the minor part: what a minor takes, adding it with a preview, and what a new major does to it."""
from __future__ import annotations

import streamlit as st

from backend import minors, prereqs

from . import engine, state, switching, ui, words

ICONS = {"completed": (":green[:material/check_circle:]", "done"), "planned": (":blue[:material/event:]", "planned"),
         "remaining": (":orange[:material/radio_button_unchecked:]", "still needed"),
         "review": (":gray[:material/help:]", "ask an advisor")}


CLOSEST = 8  # How many minors "How close are you?" lists.


def _rule(text, status, source):
    """One rule, with a plain label when this app couldn't check it."""
    mark = " :orange-badge[needs review]" if status == minors.REVIEW else ""
    return f"- {text}{mark} [Source ↗]({source})"


def _signup(info, codes):
    """Which of these classes let some students sign up first."""
    first = [c for c in codes if c in prereqs.first()]
    if not first:
        return ""
    return (f"{words.codes(first)} {'lets' if len(first) == 1 else 'let'} some students sign up first, often majors, so "
            "have a backup in mind. ")


def _look(minor):
    """(facts, rows) for a minor with the plan as it is now."""
    evaluation = engine.evaluate(state.plan(), dict(state.profile(), minor=minor))
    return evaluation["minor"], [r for r in evaluation["requirements"] if r["area"] == "minor"]


def _covered(info):
    if not info["slots"]:
        return "The app can't count classes for this minor"
    return f"**{info['done'] + info['planned']} of {info['slots']}** classes covered"


def _planned_rows(found, plan, profile, minor):
    """{row: the classes the new plan would fill it with}, or None when there's no new plan."""
    if not found or not found["route"]:
        return None
    new = dict(plan, quarters={**plan["quarters"], **{t: found["route"]["quarters"].get(t, []) for t in engine.TERMS
                                                      if engine.TERMS.index(t) >= engine.TERMS.index(found["start"])}})
    rows = engine.evaluate(new, dict(profile, minor=minor))["requirements"]
    return {r["id"]: [c for c in r["counted"] if c in found["added"]] for r in rows if r["area"] == "minor"} | {
        "left": {r["id"] for r in rows if r["area"] == "minor" and r["status"] == "remaining"}}


def _line(row, new=None):
    """One requirement: what covers it, or what the app would add."""
    icon, status = ICONS[row["status"]]
    label = words.first_upper(row["label"].split(": ", 1)[1])
    text = f"{icon} **{label}**"
    if row["kind"] == "manual":
        return text + f" · ask the department  \n:gray[{row['detail'].removesuffix(' Ask the department.')}]"
    if row.get("inUnits"):
        text += f" · {row['completed'] + row['planned']:g} of {row['target']:g} units"
    elif row["kind"] == "pick" and row["target"] > 1:
        text += f" · {row['completed'] + row['planned']} of {row['target']}"
    else:
        text += f" · {status}"
    if row["counted"]:
        some = row["status"] == "remaining" and row["kind"] == "prep"  # Then it would read as still needed.
        text += (". You have " if some else ": ") + words.codes(row["counted"])
    if row["status"] == "review":
        text += f"  \n:gray[{row['detail']}]"
    elif row["status"] == "remaining":
        ours, some = (new or {}).get(row["id"], []), [c for c in row["remaining"] if c != label][:4]
        if len(row["remaining"]) == 1 and row["remaining"][0].replace(" 0", " ").replace(" 0", " ") == label:
            some = []  # The label already names the only class.
            text += "  \n:gray[We would add it]" if ours else ""
        elif new and not ours and row["id"] in new["left"]:
            pass
        elif new and not ours:
            text += "  \n:gray[The classes we would add for the other parts cover this too]"
        elif ours or some:
            text += f"  \n:gray[{'We would add' if ours else 'Like'} {words.codes(ours or some)}]"
        if new and row["id"] in new["left"] and ours and row.get("rest"):
            text += "  \n:gray[The units stay short because of the classes above that we couldn't plan]"
        elif new and row["id"] in new["left"]:
            text += ("  \n:orange[:material/warning:] :gray[We couldn't plan all of this. A class here has a prerequisite that "
                     "has ended or doesn't fit with your other classes, so ask the department.]")
    return text


def not_offered(major):
    """The minors this major can't have, in one line each, with the reason and its source."""
    lines = {}
    for minor in minors.ids():
        why = minors.blocked(engine.CATALOG, minor, major)
        if why:  # Tracks of one minor share a line.
            name = minors.name(minor).split(" (")[0].removesuffix(" minor") + " minor"
            lines[name] = _rule(f"**{name}:** not for {words.major_name(major)} majors. {why['text']}", why["status"], why["source"])
    return "\n".join(lines.values())


@st.dialog("Add this minor", width="large")
def _preview(found, minor, keep):
    profile = state.profile()
    st.markdown(f"This adds the **{minors.name(minor)}** in this planner only. It doesn't file anything with UC Davis.")
    route = found and found["route"]
    if route:
        st.caption("We put its classes next to major classes and GEs, with no more than 2 minor classes in a quarter when "
                   "that fits. That's why some of your classes can move.")
        switching.changes(found, profile, keep, "Locked or picked by you")
    else:
        st.warning("We couldn't fit this minor with your goals. Try unlocking classes, more units a quarter or a later "
                   "graduation quarter. You can still save the minor and add its classes yourself.",
                   icon=":material/warning:")

    def add(route=None):
        error = state.change_minor(minor, route, found and found["start"])
        if error:
            st.error(error, icon=":material/error:")
            return
        state.forget_widgets()
        st.switch_page("app_pages/plan.py")

    with st.container(horizontal=True, gap="small"):
        if route and st.button("Add it to my plan", type="primary", icon=":material/add:"):
            add(route)
        if st.button("Only save the minor", type="secondary" if route else "primary",
                     help="Keeps every class where it is. The Graduation plan page then shows what's missing."):
            add()
        st.download_button("Save my old plan first", state.export_text(), file_name="my-aggie-plan.json",
                           mime="application/json", icon=":material/download:", on_click="ignore", key="save_before_minor")
    st.caption("You can undo this on the Graduation plan page. Confirm with an advisor before you drop a class "
               "you're signed up for.")


def _finish(found, profile):
    """The graduation date with the minor, next to today's plan."""
    before = engine.four_year(state.plan(), profile)["outlook"]
    text = f"**Graduation with this minor:** {switching.finish_words(found, profile['graduation'])}"
    if before["onTime"] and found["finish"] == before["finish"]:
        text += ", the same as your plan now"
    if found["missing"]:
        text += ". That's without the parts below that we couldn't plan"
    return text + "."


def page():
    """The whole minor side of Switch major."""
    profile, plan = state.profile(), state.plan()
    major, mine = profile["major"], profile.get("minor")
    options = engine.minor_ids(major)
    pick = st.selectbox("Which minor are you thinking about?", options, format_func=minors.name, key="w_minor_pick",
                        index=options.index(mine) if mine in options else None, placeholder="Pick a minor", width=520)
    if not pick:
        with st.container(border=True, key="card_minors"):
            st.header("How close are you?", anchor=False)
            lines, close = [], [m for m in engine.closest_minors(plan, profile) if m["slots"]]
            for m in close[:CLOSEST]:
                extra = f", plus {words.plural(m['prep'], 'prep class', 'prep classes')} to add" if m["prep"] else ""
                extra += ", plus a part to ask the department about" if m["manual"] else ""
                lines.append(f"- **{m['name']}:** **{m['have']} of {m['slots']}** classes covered{extra}")
            st.markdown("\n".join(lines))
            more = f"These {CLOSEST} need the fewest new classes. " if len(close) > CLOSEST else ""
            st.caption(f"{more}Counts classes you've finished, are taking or have planned. Pick any minor above to see the "
                       f"details. The app has {len({minors.name(m).split(' (')[0].removesuffix(' minor') for m in minors.ids()})} "
                       "minors so far.")
        blocked = not_offered(major)
        if blocked:
            st.markdown(blocked)
        return

    info, rows = _look(pick)
    keep = list(dict.fromkeys(st.session_state.kept + state.locks()))
    planned = any(plan["quarters"].values())
    found = None
    if engine.modeled(major) and planned:
        with st.spinner("Fitting it into your plan..."):
            found = engine.minor_plan(plan, profile, pick, keep)
    complete = not any(r["status"] == "remaining" for r in rows)
    with st.container(border=True, key="card_minor"):
        st.header(info["name"], anchor=False)
        summary = _covered(info)
        if info["shared"]:
            summary += f". {words.codes(info['shared'])} would count for both your major and this minor"
        st.markdown(summary + ".")
        if found and found["route"] and not complete:
            st.markdown(_finish(found, profile))
        elif complete and pick != mine and not any(r["kind"] in ("pick", "manual", "units") and r["status"] == "review" for r in rows):
            st.markdown("The classes already in your plan cover this minor.")
        added = found["added"] if found and found["route"] else ()
        new = _planned_rows(found, plan, profile, pick) if not complete else None
        st.markdown("\n\n".join(_line(r, new) for r in rows if r["kind"] in ("pick", "prep", "manual")
                                or r["kind"] == "units" and r["status"] == "review"))
        first = engine.first_for({c for key, codes in new.items() if key != "left" for c in codes}, added) if new else ()
        if first:
            st.caption(f":material/info: We would also add {words.codes(first)}, because those classes need "
                       f"{'it' if len(first) == 1 else 'them'} first.")
        if info["low"]:
            st.caption(f"{words.codes(info['low'])} {'isn' if len(info['low']) == 1 else 'aren'}'t counted, because of the grade. "
                       "See the rules below.")
        for code in info["ask"]:
            st.caption(f"{code} isn't counted. {info['askText']}")
        have = [h["course"] for h in plan["history"]] + [c for q in plan["quarters"].values() for c in q]
        note = switching.statistics_note(list(dict.fromkeys(have)), pick)
        if note:
            st.caption(f":material/info: {note}")
        for item in info["conflicts"]:
            st.caption(f":material/warning: {item['why']} [Source ↗]({item['source']})")
        ask = [r for r in rows if r["status"] == "review" and r["kind"] in ("pick", "manual", "units")]
        if pick == mine and complete and ask:
            st.markdown(":blue[:material/event:] This minor is in your plan, but the app can't check all of it. "
                        "Ask the department about the parts marked above.")
        elif pick == mine and complete:
            st.markdown(":green[:material/check_circle:] This minor is in your plan.")
        elif not planned:
            if st.button("Add this minor", type="primary", icon=":material/add:"):
                error = state.set_profile(minor=pick)
                if error:
                    st.session_state.flash = error
                    st.rerun()
                state.forget_widgets()
                st.switch_page("app_pages/plan.py")
            st.caption("You don't have a plan yet. We'll make one with this minor in it.")
        elif engine.modeled(major):
            if st.button("Fit it into my plan" if pick == mine else "Add this minor to my plan", type="primary",
                         icon=":material/add:", help="Shows what would change first."):
                _preview(found, pick, keep)
        elif pick != mine:
            if st.button("Save this minor", type="primary", icon=":material/add:"):
                ui.show_message(state.change_minor(pick), f"Saved. Your plan now checks the {info['name']} too.")
                st.rerun()
            st.caption(f"We don't have every rule for {words.major_name(major)}, so we can't fit the classes in for you. "
                       "You can add them yourself.")
        if pick == mine and st.button("Drop this minor", icon=":material/close:",
                                      help="Its classes stay in your plan until you remove them or remake the plan."):
            ui.show_message(state.change_minor(None), "You dropped the minor.")
            state.forget_widgets()
            st.rerun()
    st.markdown("**Rules to know**\n" + "\n".join(
        [_rule(r["text"], r["status"], r["source"]) for r in info["rules"]]
        + [f"- {note} [Source ↗]({info['source']})" for note in info["notes"]]))
    st.caption(f"[Read the official minor page]({info['source']}). {_signup(info, [*info['counted'], *added])}Confirm with an advisor.")


def with_major(target, name):
    """On a major you're comparing: how much of your minor still counts there, and whether its rules change."""
    profile = state.profile()
    mine = profile.get("minor")
    if not mine:
        return
    now, new = compare(target)
    with st.container(border=True, key="card_minor_switch"):
        st.subheader(f"Your {minors.name(mine)}", anchor=False)
        if new["blocked"]:
            st.markdown(f":red[:material/cancel:] **You couldn't keep it as {words.an(name)} {name} major.** "
                        "Switching your plan takes it off.")
            st.markdown(_rule(new["blocked"]["text"], new["blocked"]["status"], new["blocked"]["source"]))
            return
        count, before = new["done"] + new["planned"], now["done"] + now["planned"]
        change = "the same as now" if count == before else f"{'up' if count > before else 'down'} from {before} now"
        st.markdown(f"{_covered(new)} by the classes in your plan, {change}. A new plan for {name} includes this minor.")
        lines = []
        if new["shared"] != now["shared"]:
            lines.append(f"- Counts for both your major and minor: now {words.codes(now['shared']) or 'none'}, "
                         f"then {words.codes(new['shared']) or 'none'}.")
        if new["over"]:
            lines.append(f"- {words.codes(new['over'])} would fit the minor too, but your new major would need "
                         f"{'it' if len(new['over']) == 1 else 'them'} and only {new['rule']['max']} class can count for both.")
        same = (now["rule"]["max"], now["rule"]["source"]) == (new["rule"]["max"], new["rule"]["source"])
        lines.append(_rule(("The sharing rule stays the same. " if same else "This major is in another college, so check its rule. ")
                           + new["rule"]["text"], new["rule"]["status"], new["rule"]["source"]))
        if not new["known"]:
            lines.append("- We don't have every rule for this major, so we can't tell which classes it would share.")
        st.markdown("\n".join(lines))


def compare(target):
    """The minor's facts under the major now and under another one, for the same planned classes."""
    profile, plan = state.profile(), state.plan()
    return engine.evaluate(plan, profile)["minor"], engine.evaluate(plan, dict(profile, major=target))["minor"]


def cell(target):
    """The minor in the table that compares majors."""
    new = compare(target)[1]
    return "Can't keep it" if new["blocked"] else f"{new['done'] + new['planned']} of {new['slots']} classes count"
