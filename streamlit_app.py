"""Aggie Course Planner: plan your UC Davis classes, grades and graduation."""
import streamlit as st

from planner_app import device, gate, state, ui

st.set_page_config(page_title="Aggie course planner", page_icon=":material/school:", layout="wide")

pages = [
    st.Page("app_pages/home.py", title="Home", icon=":material/home:", default=True,
            help="Where you stand and what to do next"),
    st.Page("app_pages/grades.py", title="My grades", icon=":material/grade:",
            help="Classes you took, failed classes and your GPA"),
    st.Page("app_pages/plan.py", title="Graduation plan", icon=":material/route:",
            help="A quarter-by-quarter plan that finishes on time"),
    st.Page("app_pages/ge.py", title="Pick GEs", icon=":material/interests:",
            help="Choose general education classes you like"),
    st.Page("app_pages/schedule.py", title="Weekly schedule", icon=":material/calendar_month:",
            help="Class times for every quarter of the school year"),
    st.Page("app_pages/switch.py", title="Switch major", icon=":material/swap_horiz:",
            help="What it takes to change to another major"),
    st.Page("app_pages/lookup.py", title="Look up", icon=":material/search:",
            help="Any UC Davis class or professor"),
]
if not gate.unlocked():
    st.navigation(pages, position="hidden")  # Keeps the link they opened, without showing pages.
    st.stop()

state.init()
page = st.navigation(pages, position="top")

with st.sidebar:
    st.subheader("Your plan", anchor=False)
    st.caption("Your plan stays in your browser. Nothing is stored on our server.")
    ui.save_controls("sidebar")
    ui.try_sample("sidebar")
    if st.button("Start over", icon=":material/restart_alt:", width="stretch"):
        ui.start_over()
    device.remember()

note = st.session_state.pop("device_note", None)
if note:
    st.toast(note, icon=":material/devices:")

page.run()
