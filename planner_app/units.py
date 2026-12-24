"""The unit bar on the Graduation plan page: major, minor, GE and all together, always on screen (theme.css pins it).

The bar is short. Everything else about the counters opens when it's pressed.
"""
from __future__ import annotations

from html import escape

import streamlit as st

from backend import units

from . import engine, words


def _bar(row):
    """The picture: solid is done, striped is planned, empty is still needed."""
    target, done = row["target"], row["done"]
    first = 100 * min(done, target) / target
    second = 100 * min(row["planned"], max(0, target - done)) / target
    parts = "".join(f'<i class="{kind}" style="width:{share:.2f}%"></i>' for kind, share in (("done", first), ("planned", second)) if share)
    return f'<div class="unit-bar" aria-hidden="true">{parts}</div>'


def numbers(row):
    """Units done of the target, the bar, and what's done, planned and still needed.

    The words carry every number, so the bar is only a picture.
    """
    target, done = row["target"], row["done"]
    key = "".join(f'<li class="key-{kind}"><i class="{kind}" aria-hidden="true"></i><b>{value:g}</b> {text}</li>'
                  for kind, value, text in (("done", done, "done"), ("planned", row["planned"], "planned"),
                                            ("need", row["need"], "still needed")))
    return (f'<p class="unit-big"><b>{done:g}</b> of {target:g} units done</p>'
            f'{_bar(row)}<ul class="unit-key">{key}</ul>')


def _short(row):
    """One counter in the bar: "GE 13 done + 43 planned of 52"."""
    name, still = f'<b class="ub-name">{escape(row["name"])}</b>', row["open"]
    if not row["target"]:
        said = "Covered" if row["target"] == 0 else row["short"]
        return f'<li class="ub unit-{row["id"]} ub-blank">{name}<span class="ub-said">{escape(said)}</span></li>'
    left = f'<span class="ub-open">{len(still)} still open</span>' if still else ""
    return (f'<li class="ub unit-{row["id"]}">{name}{left}<span class="ub-said"><b>{row["done"]:g}</b> done + <b>{row["planned"]:g}</b> planned '
            f'of {row["target"]:g}</span>{_bar(row)}</li>')


def _meter(row):
    """One counter with its name and how many requirements are still open."""
    target, still = row["target"], row["open"]
    head = f'<p class="unit-name">{escape(row["name"])}</p>'
    if not target:
        said = "Covered" if target == 0 else row["short"]
        return f'<div class="unit unit-{row["id"]} unit-blank">{head}<p class="unit-big">{said}</p></div>'
    left = ""
    if still:
        what = ("area or skill", "areas or skills") if row["id"] == "ge" else ("requirement", "requirements")
        left = (f'<p class="unit-open">{"Enough units, but " if not row["need"] else ""}'
                f'{words.plural(len(still), *what)} still open</p>')
    return f'<div class="unit unit-{row["id"]}">{head}{numbers(row)}{left}</div>'


def _details(evaluation, rows, major_id):
    """Where each total comes from, what's still open, and which classes count twice."""
    name, by = words.major_name(major_id), {r["id"]: r for r in rows}
    source = {"major": f"{name} minimum in the [catalog ↗]({by['major']['source']}).",
              "minor": f"{(evaluation.get('minor') or {}).get('name')} total in the [catalog ↗]({by['minor']['source']}).",
              "ge": f"From the three big areas, per the [GE rules ↗]({by['ge']['source']}).",
              "all": "Every class that gives credit, counted once."}
    lines = []
    for row in rows:
        said = ([source[row["id"]]] if row["target"] else []) + row["notes"]
        if row["id"] == "major" and row["target"] is None:
            said = [f"We don't have the unit total for {name} yet. "
                    f"[See the major in the catalog ↗]({engine.CATALOG['majors'][major_id]['source']})"]
        lines.append(f"- **{row['name']}:** " + " ".join(said))
    both = units.shared(evaluation) if by["major"]["target"] else []
    if both:
        some = both[:3] + ([f"{len(both) - 3} more"] if len(both) > 3 else [])
        lines.append(f"- {words.join_and(some)} {'counts' if len(both) == 1 else 'count'} for both your major and GE. "
                     "They show in both, but only once in All together.")
    twice = (evaluation.get("minor") or {}).get("shared")
    if twice:
        lines.append(f"- {words.join_and(twice)} {'counts' if len(twice) == 1 else 'count'} for both your major and minor.")
    if evaluation["ledger"]["inProgress"]:
        lines.append("- Classes you're taking now are in planned.")
    st.markdown("\n".join(lines))


def place():
    """Where the bar goes. Make it before anything can stop the page, and fill it once the plan on screen is known."""
    return st.container(key="units_bar", horizontal=True, vertical_alignment="center", gap="small")


def bar(spot, evaluation, major_id, trial=False):
    """Fill the bar. trial: these numbers are for a plan the student is looking at but hasn't saved."""
    rows, said = units.counters(evaluation), "With this plan" if trial else "Your units"
    with spot:
        st.html(f'<div class="ubar{" ubar-trial" if trial else ""}"><p class="ub-lead">{said}</p><ul>{"".join(map(_short, rows))}</ul></div>',
                width="stretch")
        with st.popover("Details", key="units_details"), st.container(key="units_all", gap="small"):
            _all(evaluation, rows, major_id, said)


def _all(evaluation, rows, major_id, said):
    """The whole story: units still needed, open requirements, where the totals come from, and the two links."""
    st.header(said, anchor=False)
    for row, column in zip(rows, st.columns(len(rows), gap="medium")):
        with column:
            st.html(_meter(row))
            if row["id"] == "minor" and row["target"] is None:
                if st.button("Pick a minor", icon=":material/add:", key="units_pick_minor"):
                    st.session_state.switch_to_minor = True
                    st.switch_page("app_pages/switch.py")
            if row["id"] == "ge":
                st.page_link("app_pages/ge.py", label="See every type of GE", icon=":material/interests:")
    with st.expander("How these are counted", icon=":material/info:"):
        _details(evaluation, rows, major_id)
    st.caption("Units are this app's estimate, and you need the right classes too. Confirm with an advisor.")
