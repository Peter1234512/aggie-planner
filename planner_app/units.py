"""The four unit counters at the top of the Graduation plan page."""
from __future__ import annotations

from html import escape

import streamlit as st

from backend import units

from . import engine, words


def numbers(row):
    """Units done of the target, the bar, and what's done, planned and still needed.

    The words carry every number, so the bar is only a picture.
    """
    target, done = row["target"], row["done"]
    first = 100 * min(done, target) / target
    second = 100 * min(row["planned"], max(0, target - done)) / target
    bar = "".join(f'<i class="{kind}" style="width:{share:.2f}%"></i>'
                  for kind, share in (("done", first), ("planned", second)) if share)
    key = "".join(f'<li class="key-{kind}"><i class="{kind}" aria-hidden="true"></i><b>{value:g}</b> {text}</li>'
                  for kind, value, text in (("done", done, "done"), ("planned", row["planned"], "planned"),
                                            ("need", row["need"], "still needed")))
    return (f'<p class="unit-big"><b>{done:g}</b> of {target:g} units done</p>'
            f'<div class="unit-bar" aria-hidden="true">{bar}</div><ul class="unit-key">{key}</ul>')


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


def card(evaluation, major_id):
    rows = units.counters(evaluation)
    with st.container(border=True, key="card_units", gap="small"):
        st.header("Your units", anchor=False)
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
