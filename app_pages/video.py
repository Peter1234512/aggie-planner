"""The promo video, on a page of its own so the README has a link that works for everyone.

A link straight to the file fails in a browser that hasn't opened the app yet. A page loads like any other, and wakes the app too.
"""
from pathlib import Path

import streamlit as st

from planner_app import ui

ui.begin()
ui.page_head("Watch the video", "43 seconds, with sound. The student in it is made up.")
st.video(Path(__file__).resolve().parents[1] / "static" / "promo" / "video.mp4", width=960,
         alt="One failed class knocks over seven later classes, up to graduation. Remake my plan puts them all back.")
st.page_link("app_pages/home.py", label="Start planning", icon=":material/arrow_forward:")
