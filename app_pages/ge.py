import streamlit as st

from backend import ge_picker
from planner_app import engine, ge_add, ge_change, ge_counts, ge_find, ge_mine, ge_replace, likes, state, ui

ui.flash()
profile = state.profile()
plan = state.plan()
if not profile.get("ready"):
    ui.page_head("Pick GEs", "General education (GE) classes are the ones every Aggie takes outside their major.")
    ui.need_setup()
    st.stop()

counts = ge_picker.counters(engine.evaluate(plan, profile))
to_go = engine.ge_left(plan, profile)
lists = ge_change.classes(plan, profile)
ui.page_head("Pick GEs", ge_mine.answer(counts, to_go, lists[0]))
with st.container():  # Always here, so nothing below jumps when the bar comes or goes.
    ui.undo_bar()

if st.session_state.get(ge_add.OPEN) and engine.modeled(profile["major"]):
    ge_add.view(plan, profile)
    st.stop()
own = state.own_picks()
picks = likes.app_picks(plan, profile, st.session_state.meta.get("reasons") or {}, own)
if st.session_state.get(ge_replace.OPEN) and picks:
    ge_replace.view(plan, profile, picks, own)
    st.stop()

ge_mine.stand(plan, profile, counts, to_go, button=lambda: ge_add.button(plan, profile, to_go))
ge_mine.card(plan, lists, to_go)
ge_replace.card(plan, profile, picks)
ge_find.card(plan, profile, engine.ge_needs(plan, profile), lists, to_go)
