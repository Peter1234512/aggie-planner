"""Everyone's ratings: every rating students shared, one by one, without names. A new one shows by itself."""
from collections import Counter
from html import escape

import streamlit as st

from backend import course_ratings, find
from backend import shared_ratings as shared
from planner_app import sharing, ui, words
from planner_app.engine import CATALOG

EVERY = 5  # Seconds between looks for something new. It asks this app, not the database.
PAGE = 20  # Classes on screen before Show more.
SHORT = 5  # A list this short needs no search.
FEW = 12  # Ratings under a class before the rest fold.
QUERY, ORDER = "w_all_query", "w_all_order"
ORDERS = {
    "Most rated": lambda c: (-c["count"], c["course"]),
    "Easiest": lambda c: (c["average"], -c["count"], c["course"]),
    "Hardest": lambda c: (-c["average"], -c["count"], c["course"]),
    "A to Z": lambda c: c["course"],
}


@st.fragment(run_every=EVERY)
def watch(drawn):
    """Draws nothing. When someone shares, changes or takes back a rating, the whole page is drawn again."""
    if sharing.stamp() != drawn:
        st.rerun()


def arrived(rows):
    """[(class, quarter, rating)] that came in since this student first opened the page, newest first."""
    ss, now = st.session_state, Counter({(course, term, score): many for course, term, score, listed, many in rows if listed})
    before = ss.get("everyone_seen")
    ss.everyone_seen = now
    if before is None:
        return ss.setdefault("everyone_new", [])
    came = list((now - before).elements())
    if came:
        course, _, score = came[0]
        st.toast(f"New: **{course}** is {course_ratings.label(score)}." if len(came) == 1 else f"{len(came)} new ratings.",
                 icon=":material/groups:")
    new = [*came, *ss.get("everyone_new", [])]
    for item in (before - now).elements():  # One that was changed or taken back goes away here too.
        if item in new:
            new.remove(item)
    ss.everyone_new = new
    return new


def chip(term, score, many):
    times = f" <b>× {many}</b>" if many > 1 else ""
    return f"<li><b>{course_ratings.label(score)}</b> {escape(term)}{times}</li>"


def said(item):
    count = words.plural(item["count"], "rating")
    return count if item["count"] == 1 else f"Average <b>{shared.label(item['average'])}</b> · {count}"


def row(item):
    """A class, its average and each rating under it."""
    chips = [chip(*r) for r in item["ratings"]]
    more = (f'<details><summary>Show {len(chips) - FEW} more</summary><ul class="rated-each">{"".join(chips[FEW:])}</ul></details>'
            if len(chips) > FEW else "")
    return (f'<li><p class="rated-name"><b>{escape(item["course"])}</b> {escape(words.course_title(item["course"]))}</p>'
            f'<p class="rated-said">{said(item)}</p><ul class="rated-each">{"".join(chips[:FEW])}</ul>{more}</li>')


ui.begin()
drawn, rows = sharing.latest()
classes = shared.by_class(rows or [])
total, older = sum(c["count"] for c in classes), sum(many for *_, listed, many in rows or [] if not listed)
ui.page_head("Everyone's ratings", (
    f"**{words.plural(total, 'rating')}** of {words.plural(len(classes), 'class', 'classes')}, from students who use this app."
    if total else "How hard students found their classes."))
watch(drawn)

if rows is None:
    if drawn[1]:
        st.warning("We couldn't reach the shared ratings just now. This page tries again by itself.", icon=":material/cloud_off:")
    else:
        st.info("Getting everyone's ratings. They'll show here in a moment.", icon=":material/hourglass_top:")
    st.stop()

new = arrived(rows)
with st.container():  # Always here, so nothing below jumps into the wrong place when something comes in.
    if new:
        with st.container(border=True, key="card_all_new", gap="small"):
            st.header("Just in", anchor=False)
            st.html('<ul class="rated">' + "".join(
                f'<li class="rated-new"><p class="rated-name"><b>{escape(course)}</b> {escape(words.course_title(course))}</p>'
                f'<ul class="rated-each">{chip(term, score, 1)}</ul></li>' for course, term, score in new[:5]) + "</ul>")
            if len(new) > 5:
                st.caption(f"And {len(new) - 5} more since you opened this page.")

if not classes:
    st.info("No ratings here yet. When a student shares one, it shows up by itself.", icon=":material/speed:")
else:
    with st.container(border=True, key="card_all", gap="small"):
        st.header("Every class", anchor=False)
        st.caption("1 is very easy, 5 is very hard. The quarter is when they took it. New ratings show up by themselves.")
        if asked := st.query_params.get("class"):  # From Look up.
            st.session_state[QUERY] = asked
            del st.query_params["class"]
        query = ""
        if len(classes) > SHORT or st.session_state.get(QUERY):
            left, right = st.columns([3, 2])
            query = left.text_input("Find a class", placeholder="Like ECS 32A or calculus", type="search", key=QUERY)
            classes = sorted(classes, key=ORDERS[right.selectbox("Order", list(ORDERS), key=ORDER)])
        if query.strip():
            known = {c["course"]: CATALOG["courses"].get(c["course"]) or {"title": ""} for c in classes}
            hits = set(find.Index(known).search(query))
            classes = [c for c in classes if c["course"] in hits]
        shown = st.session_state.get("everyone_shown", PAGE)
        if classes:
            st.html('<ul class="rated">' + "".join(map(row, classes[:shown])) + "</ul>")
        else:
            st.caption("Nobody has rated a class like that yet. Try its subject and number, like ECS 32A.")
        if len(classes) > shown:
            st.button(f"Show {min(PAGE, len(classes) - shown)} more", icon=":material/expand_more:",
                      on_click=lambda: st.session_state.update(everyone_shown=shown + PAGE))

if older:
    st.caption(f"{words.plural(older, 'older rating')} {'is' if older == 1 else 'are'}n't listed, because {'it was' if older == 1 else 'they were'} "
               "shared when students could see only averages. If yours is one, you can list it on **Course ratings**.")
st.caption(f"{sharing.FROM} We don't know who sent a rating, so there are no names.")
st.page_link("app_pages/ratings.py", label="Rate your classes", icon=":material/speed:")
