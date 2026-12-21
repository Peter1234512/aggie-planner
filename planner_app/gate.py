"""An optional password for a copy you host yourself.

Set APP_PASSWORD as an environment variable or a Streamlit secret to turn it on. With no
password set the app is open, which is how it runs on Streamlit Community Cloud by default.
"""
import hmac
import os
import time

import streamlit as st

WAIT_AFTER_WRONG = 1.0  # Seconds. Makes guessing many passwords slow.


def password():
    """The password to ask for, or "" when there is none."""
    value = os.environ.get("APP_PASSWORD", "")
    if value:
        return value
    try:
        return str(st.secrets.get("APP_PASSWORD", "") or "")
    except Exception:  # No secrets file at all is normal.
        return ""


def unlocked():
    """True when there's no password or this browser tab already typed it in."""
    expected = password()
    if not expected or st.session_state.get("unlocked"):
        return True

    st.title("Aggie course planner", anchor=False)
    st.caption("This copy has a password. Ask the person who set it up.")
    with st.form("unlock", border=True, width=420):
        typed = st.text_input("Password", type="password", max_chars=200)
        opened = st.form_submit_button("Open", type="primary", icon=":material/lock_open:")
    if opened:
        if hmac.compare_digest(typed.encode(), expected.encode()):
            st.session_state.unlocked = True
            st.rerun()
        time.sleep(WAIT_AFTER_WRONG)
        st.error("That's not the password. Try again.", icon=":material/lock:")
    return False
