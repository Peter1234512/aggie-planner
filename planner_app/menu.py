"""On a phone, closes the page menu after a page is picked. Otherwise it stays open and covers the new page."""
from __future__ import annotations

import streamlit as st

_JS = """
export default function ({ data }) {
  const seen = document.body.dataset
  if (seen.plannerPage === data.page) return
  seen.plannerPage = data.page
  if (!window.matchMedia("(max-width: 768px)").matches) return
  document.querySelector('[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button')?.click()
}
"""
_CLOSE = st.components.v2.component("aggie_close_menu", html="<span></span>", js=_JS)
KEY = "close_menu"  # theme.css keeps it from taking up space.


def close_on(page):
    """Call on every run with the page being shown. The menu closes only when the page changes."""
    _CLOSE(key=KEY, data=dict(page=page))
