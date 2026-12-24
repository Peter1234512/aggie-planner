"""The top of Pick GEs: where the student stands, and their GE classes with what can go in each one's place."""
from __future__ import annotations

from html import escape

import streamlit as st

from . import engine, ge_change, ge_counts, ge_replace, likes, state, ui, words

LOOKS = {ge_change.ANYTHING: "any", ge_change.SIMILAR: "similar", ge_change.YOURS: "yours", ge_change.LOCKED: "locked"}


# ---- 1. Where you stand

def answer(counts, to_go, rows):
    """The page's first line."""
    if to_go:
        said = f"You still need about **{words.plural(to_go, 'GE class', 'GE classes')}**."
    else:
        said = f"**{counts['cert']} covers your lower-division GE.**" if counts["cert"] else "**Every GE is covered.**"
    free = sum(not r["locked"] for r in rows)
    if not free:
        return said
    if free < len(rows):
        return f"{said} You can swap {free} of these {len(rows)} classes."
    return f"{said} You can swap {f'any of these {free} classes' if free > 1 else 'this class'}."


def _check(row):
    if row["confirm"]:
        return f'<li class="ge-ask"><i aria-hidden="true">?</i>{escape(row["name"])}<span>confirm with an advisor</span></li>'
    if row["need"]:
        return (f'<li class="ge-short"><i aria-hidden="true">○</i>{escape(row["name"])}'
                f'<span>{words.unit_count(row["need"])} to go</span></li>')
    return f'<li><i aria-hidden="true">✓</i>{escape(row["name"])}</li>'


def stand(plan, profile, counts, to_go, button):
    """The 12 types of GE as a short check list. The full counters open on a press."""
    with st.container(border=True, key="card_stand", gap="small"):
        st.header("Where you stand", anchor=False)
        if counts["cert"]:
            ge_counts.cert(counts)
            return
        button()
        rows = [*counts["areas"], *counts["skills"]]
        left = sum(bool(r["need"] or r["confirm"]) for r in rows)
        st.html(f'<ul class="ge-checks" aria-label="{"All 12 types of GE are covered" if not left else f"{12 - left} of 12 types of GE are covered"}">'
                f'{"".join(map(_check, rows))}</ul>')
        history = next((r for r in engine.evaluate(plan, profile)["requirements"] if r["id"] == "ahi"), None)
        if history and history["status"] == "remaining" and any(plan["quarters"].values()):
            st.caption("**American History & Institutions** is still open. It isn't a GE, but some GE classes cover it.")
        more = st.expander("Units and classes for each type", icon=":material/bar_chart:", key="w_ge_counts_open", on_change="rerun")
        if more.open:
            with more:
                ge_counts.body(counts, to_go, ge_counts.late(plan))


# ---- 2. Your GE classes

MOST = 9  # A longer list shows one fewer than this, then a button, so the page stays short.


def _text(row, tag, rule, now=""):
    """A class in a list: its name, when and how big, its tag and what can go in its place."""
    when = f"{row['term']} · {words.unit_count(row['units'])}"
    return (f'<div class="ge-row"><div><p class="ge-row-name"><b>{escape(row["course"])}</b> {escape(words.course_title(row["course"]))}</p>'
            f'<p class="ge-row-when">{escape(when)}</p></div><div>{tag}<p>{escape(rule)}<span class="ge-row-now">{escape(now)}</span></p></div></div>')


def _tagged(row):
    now = f" It fills {words.join_and(row['fills'])} now." if row["fills"] and not row["needs"] else ""
    return _text(row, f'<p class="ge-tag ge-tag-{LOOKS[row["tag"]]}">{row["tag"]}</p>',
                 "Unlock it first to swap it." if row["locked"] else ge_change.rule(row), now)


def _row(row):
    code = row["course"]
    with st.container(key=f"gerow_{code}", horizontal=True, vertical_alignment="center", gap="small"):
        st.html(_tagged(row), width="stretch")
        with st.container(key=f"gebuttons_{code}", horizontal=True, width="content", gap="small"):
            if st.button("Swap", key=f"ge_swap_{code}", icon=":material/swap_horiz:", help=f"Pick another class instead of {code}"):
                swap(code)
            if st.button("Remove", key=f"ge_remove_{code}", type="tertiary", help=f"Take {code} out of your plan"):
                if ge_change.can_remove(row):
                    ui.show_message(ge_change.save(code), f"Removed {code}.")
                    st.rerun()
                swap(code, removing=True)


def card(plan, lists, to_go):
    """Every planned GE with one tag and a Swap button, then two closed lists."""
    ge, free, fixed = lists
    with st.container(border=True, key="card_ge_mine", gap="small"):
        st.header("Your GE classes", anchor=False)
        if ge:
            st.caption("Swap one for a class you'd like more. We never save a swap that leaves a gap. "
                       "Swapping one can change the tags on the others.")
        else:
            st.caption("None to swap yet. " + ("**Add my GEs to my plan** or find one below." if to_go and engine.modeled(state.profile()["major"])
                                               else "Find one below."))
        homes = st.session_state.ge_homes  # Starts over with a new major or minor.
        homes["all"] = homes.get("all") or 0 < len(ge) <= MOST  # Once every class was on screen, none gets hidden again.
        shown = len(ge) if homes["all"] else MOST - 1
        for row in ge[:shown]:
            _row(row)
        if shown < len(ge):
            st.button(f"Show {len(ge) - shown} more you can swap", icon=":material/expand_more:", key="ge_mine_more",
                      on_click=lambda: homes.update(all=True))
        if free:
            with st.expander(f"Free choice: {words.plural(len(free), 'class', 'classes')} you can swap too", icon=":material/interests:"):
                st.caption("These only fill units, so almost any class can take their place.")
                for row in free:
                    _row(row)
        if fixed:
            with st.expander(f"Can't be swapped: {words.plural(len(fixed), 'class', 'classes')}", icon=":material/lock:"):
                st.caption("These fill a GE too, but your plan needs them for something else.")
                for row in fixed:
                    st.html(_text(row, "", row["why"]))
        if (ge or free) and ge_counts.late(plan):
            st.caption(ge_replace.GUESS)


def _why_stays(row):
    """Why Remove can't take this class out."""
    names = list(dict.fromkeys(name for _, name in row["needs"]))
    names = [n for n in names if n != likes.NAMES["ge-topical"]] or names
    parts = [f"it would open {words.join_and(names)}"] if names else []
    if row["least"]:
        parts.append(f"you'd be {words.unit_count(row['least'])} short of 180")
    return words.join_and(parts)


@st.dialog("Swap a class", width="medium", on_dismiss="rerun")
def swap(code, removing=False):
    plan, profile = state.plan(), state.profile()
    row = next((r for rows in ge_change.classes(plan, profile)[:2] for r in rows if r["course"] == code), None)
    if not row:
        st.write(f"{code} isn't in your plan anymore.")
        return
    st.markdown(f"**{code}** {words.course_title(code)}  \n:gray[{row['term']} · {words.unit_count(row['units'])}]")
    if row["locked"]:
        st.write("You locked this class, so nothing changes it until you unlock it.")
        if st.button("Unlock it", icon=":material/lock_open:", type="primary"):
            state.set_lock(code, False)
            st.rerun(scope="fragment")
        return
    if removing:
        st.info(f"You can't just remove {code}: {_why_stays(row)}. Swap it for something else instead.", icon=":material/info:")
    ge_replace.body(code, row["term"], save=ge_change.save, rule=ge_change.rule(row))
