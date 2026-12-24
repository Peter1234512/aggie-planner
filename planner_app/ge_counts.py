"""The counters at the top of Pick GEs: one for every type of GE, plus the total (backend/ge_picker.py `counters`)."""
from __future__ import annotations

from html import escape

import streamlit as st

from backend import ge_picker
from backend.degree import term_rank

from . import units, words

AREA = "w_ge_area"  # The picker in the search below the counters.
QUERY = "w_ge_query"

_JUMP_HTML = """<p class="jump" role="status" tabindex="-1"></p>"""
_JUMP_CSS = """
/* Nothing to see: it marks where the search starts and tells screen readers what it shows now. */
:host, .jump { display: block; width: 1px; height: 1px; margin: 0; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
"""
_JUMP_JS = """
const last = new WeakMap()

export default function (component) {
  const { data, parentElement } = component
  const note = parentElement.querySelector(".jump")
  if (!note || !data || !data.count || last.get(parentElement) === data.count) return
  last.set(parentElement, data.count)
  note.textContent = data.text
  const place = parentElement.host || parentElement
  place.style.scrollMarginTop = "88px" // Clear of the top bar.
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches
  requestAnimationFrame(() => {
    note.focus({ preventScroll: true })
    place.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" })
  })
}
"""
_JUMP = st.components.v2.component("aggie_ge_jump", html=_JUMP_HTML, css=_JUMP_CSS, js=_JUMP_JS)


def _show(code):
    """Show this type in the search below, and go there."""
    st.session_state[AREA] = code
    st.session_state[QUERY] = ""
    st.session_state.ge_jump = st.session_state.get("ge_jump", 0) + 1


def landing(name):
    """Where a pressed counter goes. Put it right above the search."""
    _JUMP(data=dict(count=st.session_state.get("ge_jump", 0), text=f"Showing {name} classes."), key="ge_jump_to")


def _said(row):
    if row["confirm"]:
        return "open", "Enough units. Confirm with an advisor"
    if row["need"]:
        return "open", f"About {words.plural(row['classes'], 'more class', 'more classes')}"
    return "ok", "Done" if row["done"] >= row["target"] else "Covered by your plan"


def _left(row):
    look, said = _said(row)
    return f'<p class="ge-left ge-{look}">{said}</p>'


def _facts(row):
    have = escape(words.codes(row["counted"]))
    filled = f'{"So far:" if row["need"] else "Filled by"} {have}' if have else "No classes yet"
    return f'<div class="unit unit-ge">{units.numbers(row)}{_left(row)}<p class="ge-by">{filled}</p></div>'


def _counter(row):
    covered = not row["need"] and not row["confirm"]
    with st.container(key=f"gecount_{row['code']}", gap="xsmall", height="stretch"):
        if row["code"] == ge_picker.ENGLISH:  # Every college has its own list, so this one opens the college's page.
            st.link_button(row["name"], row["source"], type="tertiary",
                           icon=":material/check_circle:" if covered else ":material/open_in_new:",
                           help="Opens your college's list in the catalog.")
        else:
            st.button(row["name"], key=f"ge_type_{row['code']}", type="tertiary", on_click=_show, args=(row["code"],),
                      icon=":material/check_circle:" if covered else ":material/search:",
                      help=f"{row['hint']} Shows these classes in the search below.")
        st.html(_facts(row))


def _grid(rows):
    grid = st.grid(3, gap="small", min_column_width=230)
    for row in rows:
        with grid.container(height="stretch"):
            _counter(row)


def card(counts, left, planned_late, button):
    """All the counters. left: about how many GE classes to go. planned_late: some count only by a guess.

    button: draws what goes under the heading.
    """
    with st.container(border=True, key="card_ge", gap="small"):
        st.header("Every type of GE", anchor=False)
        if counts["cert"]:
            st.write(f"**{counts['cert']} covers your lower-division GE,** so there's nothing to count here. Writing and "
                     "American history rules are checked separately on your Graduation plan.")
            st.caption(f"See the [GE rules ↗]({counts['source']}), and confirm with an advisor.")
            return
        button()
        st.caption("Press a type to see classes for it." + (
            " One class can fill a big area and a skill at once, and major classes fill some too. So you need fewer "
            "classes than these add up to." if left else ""))
        st.subheader("Big areas", anchor=False)
        total = counts["total"]
        with st.container(key="ge_total", gap="xsmall"):
            st.html('<div class="unit unit-ge"><p class="unit-name">All three together</p>' + units.numbers(total) + _left(total) + "</div>")
        _grid(counts["areas"])
        st.caption("Each area needs at least 12 units. Up to 20 in each count toward the 52.")
        st.subheader("Skills", anchor=False)
        _grid(counts["skills"])
        notes = ["UC Davis counts GE in units, not classes. We guess 4 units for each class still needed.",
                 "A class can have many GE labels, but it fills only one big area and one skill. We show the ones it really fills.",
                 "For Oral Skills, extra Writing Experience units count too.",
                 "Classes you're taking now are in planned."]
        if planned_late:
            notes.append("GE labels after Summer 2027 are a guess from this year's catalog. Check each new catalog.")
        with st.expander("How these are counted", icon=":material/info:"):
            st.markdown("\n".join(f"- {n}" for n in [*notes, f"See the [GE rules in the catalog ↗]({counts['source']})."]))
        st.caption("This is the app's estimate. Confirm with an advisor.")


def late(plan):
    """True when a planned class is after the last quarter with published GE labels."""
    return any(codes and term_rank(t) > term_rank("Summer 2027") for t, codes in plan["quarters"].items())
