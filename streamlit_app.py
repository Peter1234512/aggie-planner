"""Streamlit launcher for the planner dashboard and remote MCP server."""

from pathlib import Path

import streamlit as st
from starlette.middleware import Middleware

from planner_oauth import OAuthGate, OAuthSettings

app = st.App(
    Path(__file__).with_name("planner_dashboard.py"),
    middleware=[Middleware(OAuthGate, settings=OAuthSettings.load())],
)
