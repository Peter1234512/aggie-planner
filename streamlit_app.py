"""Aggie Course Planner: plan your UC Davis classes, grades and graduation."""
import sys
import threading
from pathlib import Path

import streamlit as st


@st.cache_resource(show_spinner=False)
def reloading():
    """One lock for everyone using the app, so two people can't reload the code at the same moment."""
    return threading.RLock()


# Streamlit Cloud pulls each push into the running app. This script and the pages are read again
# on every run, but planner_app and backend stay loaded from before, so a new page could call a
# function the old copy doesn't have. When the files on disk are newer than the loaded copy, drop
# it, so the imports below load the new code.
with reloading():
    import planner_app

    if getattr(planner_app, "LOADED", None) is None or planner_app.LOADED != planner_app.code_stamp():
        for name in [n for n in sys.modules if n.split(".")[0] in ("planner_app", "backend")]:
            del sys.modules[name]

    from planner_app import account, gate, menu, sharing, state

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
    st.Page("app_pages/switch.py", title="Switch major", icon=":material/swap_horiz:",
            help="What it takes to change to another major"),
    st.Page("app_pages/plan.py", title="Graduation plan", icon=":material/route:",
            help="A quarter-by-quarter plan that finishes on time"),
    st.Page("app_pages/ge.py", title="Pick GEs", icon=":material/interests:",
            help="Choose general education classes you like"),
    st.Page("app_pages/ratings.py", title="Course ratings", icon=":material/speed:",
            help="Rate how hard your classes were"),
    # Only when the owner set up shared ratings. Without them it would always be empty.
    *([st.Page("app_pages/everyone.py", title="Everyone's ratings", icon=":material/groups:", url_path="everyones-ratings",
               help="How hard other students found their classes")] if sharing.ready() else []),
    st.Page("app_pages/schedule.py", title="Weekly schedule", icon=":material/calendar_month:",
            help="Class times for every quarter of the school year"),
]
# One item in the top row that opens these. A laptop's row has no room for all ten.
more = [
    st.Page("app_pages/advisor.py", title="Advisor", icon=":material/support_agent:",
            help="One sheet of questions to bring to an advising meeting"),
    st.Page("app_pages/lookup.py", title="Look up", icon=":material/search:",
            help="Any UC Davis class or professor"),
    st.Page("app_pages/video.py", title="Watch the video", url_path="video", visibility="hidden"),  # The README links to it.
]
if not gate.unlocked():
    st.navigation(pages + more, position="hidden")  # Keeps the link they opened, without showing pages.
    st.stop()

state.init()
page = st.navigation({"": pages, "More": more}, position="top")

# Save, open, sample and start over live in the "Your plan" menu in each page's header
# (ui.page_head), which also keeps the plan in this browser (device.remember).

sharing.sync()
account.sync()

note = st.session_state.pop("device_note", None)
if note:
    st.toast(note, icon=":material/devices:", duration="long")

account.bar()
menu.close_on(page.url_path or "home")
if not account.page():
    page.run()
