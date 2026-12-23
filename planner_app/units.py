"""The unit counter card on the Graduation plan page."""
from __future__ import annotations

from html import escape

import streamlit as st

from backend import units

from . import engine, words


def _meter(row, detail):
    """One counter: its words carry every number, so the bar is only a picture."""
    target, done = row["target"], row["done"]
    head = f'<p class="unit-name">{escape(row["name"])}</p>'
    notes = "".join(f'<p class="unit-note">{escape(n)}</p>' for n in row["notes"])
    if not target:
        return f'<div class="unit unit-{row["id"]}">{head}<p class="unit-big"><b>Covered</b></p>{notes}</div>'
    first = 100 * min(done, target) / target
    second = 100 * min(row["planned"], max(0, target - done)) / target
    bar = "".join(f'<i class="{kind}" style="width:{share:.2f}%"></i>'
                  for kind, share in (("done", first), ("planned", second)) if share)
    key = "".join(f'<li><i class="{kind}" aria-hidden="true"></i><b>{value:g}</b> {text}</li>' for kind, value, text in (
        ("done", done, "done"), ("planned", row["planned"], "planned"), ("need", row["need"], "still needed")))
    return (f'<div class="unit unit-{row["id"]}">{head}'
            f'<p class="unit-big"><b>{done:g}</b> of {target:g} units done</p>'
            f'<div class="unit-bar" aria-hidden="true">{bar}</div><ul class="unit-key">{key}</ul>'
            f'<p class="unit-note">{detail}</p>{notes}</div>')


def _link(url, text):
    return f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener">{escape(text)} ↗</a>'


def card(evaluation, major_id):
    rows = units.counters(evaluation)
    name = words.major_name(major_id)
    detail = {"major": lambda r: f"{escape(name)} minimum in the {_link(r['source'], 'catalog')}.",
              "minor": lambda r: f"{escape(evaluation['minor']['name'])} total in the {_link(r['source'], 'catalog')}.",
              "ge": lambda r: f"From the three big areas, per the {_link(r['source'], 'GE rules')}.",
              "all": lambda r: "Every class that gives credit, counted once."}
    with st.container(border=True, key="card_units", gap="small"):
        st.header("Your units", anchor=False)
        st.html('<div class="units">' + "".join(_meter(r, detail[r["id"]](r)) for r in rows) + "</div>")
        if rows[0]["id"] != "major":
            st.markdown(f":material/info: We don't have the unit total for {name} yet, so there's no major counter. "
                        f"[See the major in the catalog ↗]({engine.CATALOG['majors'][major_id]['source']})")
        lines = []
        both = units.shared(evaluation) if rows[0]["id"] == "major" else []
        if both:
            some = both[:3] + ([f"{len(both) - 3} more"] if len(both) > 3 else [])
            lines.append(f"{words.join_and(some)} {'counts' if len(both) == 1 else 'count'} for both your major and GE. "
                         "They show in both, but only once in All together.")
        twice = (evaluation.get("minor") or {}).get("shared")
        if twice:
            lines.append(f"{words.join_and(twice)} {'counts' if len(twice) == 1 else 'count'} for both your major and minor.")
        if evaluation["ledger"]["inProgress"]:
            lines.append("Classes you're taking now are in planned.")
        lines.append("Units are this app's estimate, and you need the right classes too. Confirm with an advisor.")
        st.caption(" ".join(lines))
