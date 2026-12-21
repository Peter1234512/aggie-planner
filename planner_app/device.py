"""Remember the plan in this browser (localStorage), so a refresh loses nothing.

The plan never leaves the student's device this way: the browser keeps it,
not the server. On the first run of a session the component reads what the
browser saved and hands it back once; after that it writes every change.
"""
from __future__ import annotations

import streamlit as st

from . import state

_HTML = """<p class="note" role="status" aria-live="polite"></p>"""

_CSS = """
/* The component has no visible size: it sits in the page header. The note is for screen readers. */
:host, .note {
  display: block;
  width: 1px;
  height: 1px;
  margin: 0;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
"""

_JS = """
const asked = new WeakSet()
const STORE_KEY = "aggie-course-planner/v1"

export default function (component) {
  const { data, parentElement, setTriggerValue } = component
  const note = parentElement.querySelector(".note")
  let store = null
  try {
    store = window.localStorage
    store.getItem(STORE_KEY)
  } catch (error) {
    store = null
  }
  const mode = data && data.mode
  if (!store) {
    if (note) note.textContent = "This browser can't remember your plan. Use Save my plan."
    if (mode === "read" && !asked.has(parentElement)) {
      asked.add(parentElement)
      setTriggerValue("found", "")
    }
    return
  }
  if (mode === "read") {
    if (!asked.has(parentElement)) {
      asked.add(parentElement)
      setTriggerValue("found", store.getItem(STORE_KEY) || "")
    }
    if (note) note.textContent = "Checking this device for a saved plan..."
    return
  }
  if (mode === "write" && typeof data.value === "string") {
    if (data.empty) {
      store.removeItem(STORE_KEY)
      if (note) note.textContent = "Your plan will be remembered on this device."
      return
    }
    if (store.getItem(STORE_KEY) !== data.value) store.setItem(STORE_KEY, data.value)
    if (note) note.textContent = "Remembered on this device."
  }
}
"""

_STORE = st.components.v2.component("aggie_device_memory", html=_HTML, css=_CSS, js=_JS)
KEY = "device_memory"


def _restore():
    """Runs once, when the browser reports what it had saved."""
    if st.session_state.restored:
        return
    st.session_state.restored = True
    text = (st.session_state.get(KEY) or {}).get("found") or ""
    if text and not state.has_data():
        error = state.import_text(text)
        st.session_state.device_note = (
            "Welcome back! We opened the plan this device remembered." if not error else
            "This device had a plan we couldn't open, so we started fresh.")


def status():
    """A short line for the plan menu: where the plan is kept."""
    if not st.session_state.restored:
        return "Checking this browser for a saved plan..."
    if not state.has_data() and not state.profile().get("ready"):
        return "Your plan will be kept in this browser."
    return "Kept in this browser. Nothing is stored on our server."


def remember():
    if not st.session_state.restored:
        _STORE(key=KEY, data={"mode": "read"}, on_found_change=_restore)
        return
    _STORE(key=KEY, data={"mode": "write", "value": state.export_text(), "empty": not state.has_data()
                          and not state.profile().get("ready")},
           on_found_change=_restore)
