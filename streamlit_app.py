"""Aggie Course Planner: plan your UC Davis classes, grades and graduation."""
from pathlib import Path

import streamlit as st

from planner_app import gate, state

st.set_page_config(page_title="Aggie course planner", page_icon=":material/school:", layout="wide",
                   initial_sidebar_state="collapsed")
# The original look: serif titles, the UC Davis banner and white cards (theme.css), and the brand.
st.html(Path(__file__).parent / "planner_app" / "theme.css")
st.logo("static/art/logo.svg", size="large")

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
    st.Page("app_pages/due.py", title="Due dates", icon=":material/event_upcoming:",
            help="When to start each assignment and exam, in small steps"),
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

# Save, open, sample and start over live in the "Your plan" menu in each page's header
# (ui.page_head), which also keeps the plan in this browser (device.remember).

note = st.session_state.pop("device_note", None)
if note:
    st.toast(note, icon=":material/devices:")

page.run()
