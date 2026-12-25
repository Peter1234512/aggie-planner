"""Remember the plan in this browser (localStorage), so a refresh loses nothing.

Without an account the plan never leaves the student's device: the browser keeps it,
not the server. On the first run of a session the component reads what the
browser saved and hands it back once; after that it writes every change.
When the plan changes in one tab, every other open tab of this browser shows the new
one too (_follow), so an old copy is never read from, or saved over the new plan.
A signed-in student's plan is in their account too (account.py). The browser then
keeps which account it is, and a copy for when the account can't be reached.
A saved plan the app can't open stays in the browser until the student has a new
one, and they can download it from the "Your plan" menu.
The random ID for shared ratings (sharing.py) is kept beside the plan, not in it,
so a saved plan file never carries it.
"""
from __future__ import annotations

import json

import streamlit as st

from backend import shared_ratings

from . import account, sharing, state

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
const SHARE_KEY = "aggie-course-planner/share"
const ACCOUNT_KEY = "aggie-course-planner/account"

// What the browser held when this tab last looked, and what this tab last sent. Both are kept while the page is open.
let seen = null
let mine = null
let stop = null

// Two copies are the same when the plan and the signed-in email match, whatever day they were saved.
function sign(plan, account) {
  const sorted = (key, v) => v && typeof v === "object" && !Array.isArray(v) ? Object.fromEntries(Object.keys(v).sort().map(k => [k, v[k]])) : v
  let what = plan || ""
  let who = ""
  try {
    const { saved, ...rest } = JSON.parse(plan)
    what = JSON.stringify(rest, sorted)
  } catch (error) { /* Compared as it is. */ }
  try {
    who = JSON.parse(account).email || ""
  } catch (error) { /* Not signed in. */ }
  return what + "|" + who
}
const held = store => sign(store.getItem(STORE_KEY), store.getItem(ACCOUNT_KEY))

function put(store, key, value) {
  if (!value) store.removeItem(key)
  else if (store.getItem(key) !== value) store.setItem(key, value)
}

export default function (component) {
  const { data, parentElement, setTriggerValue } = component
  if (stop) stop()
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
      setTriggerValue("found", { plan: "", share: "", account: "", kept: false })
    }
    return
  }
  if (mode === "read") {
    if (!asked.has(parentElement)) {
      asked.add(parentElement)
      seen = held(store)
      setTriggerValue("found", {
        plan: store.getItem(STORE_KEY) || "",
        share: store.getItem(SHARE_KEY) || "",
        account: store.getItem(ACCOUNT_KEY) || "",
        kept: true,
      })
    }
    if (note) note.textContent = "Checking this device for a saved plan..."
    return
  }
  if (mode === "keep") {
    if (note) note.textContent = "This browser still has the plan we couldn't open."
    return
  }
  if (mode === "write" && typeof data.value === "string") {
    const value = data.empty ? "" : data.value
    const account = typeof data.account === "string" ? data.account : store.getItem(ACCOUNT_KEY)
    const now = sign(value, account)
    // Write what changed here. When this tab still shows an older plan than the browser holds, leave the newer one alone.
    if (now === held(store) || (now !== mine && now !== seen)) {
      if (typeof data.share === "string") put(store, SHARE_KEY, data.share)
      if (typeof data.account === "string") put(store, ACCOUNT_KEY, data.account)
      put(store, STORE_KEY, value)
      seen = now
    }
    mine = now
    if (note) note.textContent = value ? "Remembered on this device." : "Your plan will be remembered on this device."

    // Another tab changed the plan: show it here too. A sleeping tab can miss the event, so it also looks when it's opened again.
    let timer = null
    const look = () => {
      if (held(store) === seen) return
      seen = held(store)
      setTriggerValue("changed", {
        plan: store.getItem(STORE_KEY) || "",
        share: store.getItem(SHARE_KEY) || "",
        account: store.getItem(ACCOUNT_KEY) || "",
      })
    }
    const soon = () => {  // One change writes up to three keys. Read them together.
      clearTimeout(timer)
      timer = setTimeout(look, 100)
    }
    window.addEventListener("storage", soon)
    document.addEventListener("visibilitychange", soon)
    soon()
    stop = () => {
      clearTimeout(timer)
      window.removeEventListener("storage", soon)
      document.removeEventListener("visibilitychange", soon)
      stop = null
    }
    return stop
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
    found = (st.session_state.get(KEY) or {}).get("found") or {}
    found = found if isinstance(found, dict) else dict(plan=found, kept=True)
    st.session_state.share_kept = bool(found.get("kept"))
    _restore_share(found.get("share"))
    text = found.get("plan") or ""
    if text and not state.has_data():
        error = state.import_text(text)
        st.session_state.unopened = text if error else None
        st.session_state.device_note = (
            "Welcome back! We opened the plan this device remembered." if not error else
            "This device had a plan we couldn't open. It's still here: get a copy under Your plan.")
    account.restore(found.get("account"))


def _follow():
    """The plan changed in another tab of this browser. Show it here too, the way a refresh would."""
    ss = st.session_state
    found = (ss.get(KEY) or {}).get("changed")
    if not isinstance(found, dict) or not ss.restored or ss.get("choose") or ss.get("unopened"):
        return
    text, here, there = found.get("plan") or "", account.me(), account.read_kept(found.get("account"))
    same = (here or {}).get("email") == (there or {}).get("email")
    if same and here and there["version"] < here["version"]:
        return  # That tab hasn't seen the account's newest plan yet. It asks the student there.
    changed = not account.is_shown(text) if text else state.has_data()
    if changed and text:
        if state.import_text(text, keep=("w_week_",)):  # Stay on the quarter they're looking at.
            return
    elif changed:
        state.reset()
    _restore_share(found.get("share"))
    if not same:
        ss.account = None
        account.restore(found.get("account"))
    if changed:
        ss.device_note = "Your plan changed in another tab, so we updated this one."


def _restore_share(text):
    try:
        share = shared_ratings.read(json.loads(text or "null"))
    except ValueError:
        share = None
    if share:
        st.session_state.share = share


def status():
    """A short line for the plan menu: where the plan is kept."""
    if not st.session_state.restored:
        return "Checking this browser for a saved plan..."
    if st.session_state.get("unopened") and not state.has_data():
        return "This browser still has the plan we couldn't open. Adding classes replaces it, so get a copy first."
    if not state.has_data() and not state.profile().get("ready"):
        return "Your plan will be saved to your account." if account.me() else "Your plan will be kept in this browser."
    if account.me():
        return account.me()["note"] or "Saved to your account, with a copy in this browser."
    if sharing.mine()["sent"]:
        return "Kept in this browser. Only the ratings you share are stored in our database."
    return "Kept in this browser. Nothing is stored on our server."


def remember():
    if not st.session_state.restored:
        _STORE(key=KEY, data={"mode": "read"}, on_found_change=_restore)
        return
    if st.session_state.get("unopened") and not state.has_data():
        # Writing now would erase a plan the next version of the app may open. Keep it until there's a new one.
        _STORE(key=KEY, data={"mode": "keep"}, on_found_change=_restore)
        return
    share = sharing.mine()
    _STORE(key=KEY, data={"mode": "write", "share": json.dumps(share) if share["id"] else "", "value": state.export_text(), "empty": not state.has_data()
                          and not state.profile().get("ready"),
                          "account": account.kept() if account.ready() else None},  # None: leave what's there alone.
           on_found_change=_restore, on_changed_change=_follow)
