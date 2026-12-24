"""Sharing course ratings with other students. Off until the student turns it on.

The owner turns the feature on by adding RATINGS_DATABASE_URL (docs/self-hosting.md). Without it, or while the
database can't be reached, everything else works the same: ratings stay with the student's plan.
"""
from __future__ import annotations

import logging
import os
import secrets
import threading
import time

import streamlit as st

from backend import shared_ratings as shared

from . import state
from .engine import CATALOG

NAME = "RATINGS_DATABASE_URL"
FRESH = 3600  # Seconds between reads of the averages. The free database sleeps in between.
RETRY = 60  # Seconds to leave the database alone after it couldn't be reached.
PATIENCE = 2  # Seconds a page waits for the averages the first time. Then it goes on without them.
LIMIT, WINDOW = 60, 600  # The most times one browser can send changes, and in how many seconds.
DOWN = "We couldn't reach the shared ratings just now. Your own ratings are safe here, and we'll try again."
SLOW = "That's a lot of changes at once. We'll share the rest in a few minutes."
log = logging.getLogger(__name__)


class _Box:
    """What everyone using the app has in common: the averages, and when to leave the database alone."""

    def __init__(self):
        self.lock, self.making = threading.Lock(), threading.Lock()
        self.clear()

    def clear(self):
        self.averages, self.read_at, self.down_until, self.table, self.sends, self.reading = {}, None, 0.0, False, {}, None


BOX = _Box()


# ---- The database

def url():
    """The database's address, or "" when the owner hasn't set one."""
    value = os.environ.get(NAME, "")
    if not value:
        try:
            value = str(st.secrets.get(NAME, "") or "")
        except Exception:  # No secrets file at all is normal.
            value = ""
    return shared.address(value)


def ready():
    return bool(url())


def _run(where, work):
    """work(connection)'s answer, or None when the database can't be reached. Never raises."""
    if time.monotonic() < BOX.down_until:
        return None
    try:
        con = shared.connect(where)
        try:
            with BOX.making:  # Two visitors can't make the table at the same moment.
                if not BOX.table:
                    shared.set_up(con)
                    BOX.table = True
            return work(con)
        finally:
            con.close()
    except Exception as error:  # Whatever is wrong with the database, the rest of the app keeps working.
        BOX.down_until = time.monotonic() + RETRY
        log.warning("Shared ratings: %s: %s", type(error).__name__, str(error).split("\n")[0])
        return None


def _read(where, done):
    try:
        found = _run(where, shared.averages)
        if found is not None:
            BOX.averages, BOX.read_at = found, time.monotonic()
    finally:
        with BOX.lock:
            BOX.reading = None
        done.set()


def averages():
    """{class: (average, how many)} for classes at least 5 students rated. Read again about once an hour.

    The reading happens on the side, so a slow database never holds up a page for long.
    """
    where = url()
    if not where:
        return {}
    with BOX.lock:
        now = time.monotonic()
        old = BOX.read_at is None or now - BOX.read_at > FRESH
        if old and BOX.reading is None and now >= BOX.down_until:
            BOX.reading = threading.Event()
            threading.Thread(target=_read, args=(where, BOX.reading), daemon=True).start()
        waiting = BOX.reading
    if waiting and BOX.read_at is None:
        waiting.wait(PATIENCE)
    return BOX.averages


# ---- This student's ratings

def mine():
    """dict(id, on, sent): kept by this browser, never in the saved plan file."""
    return st.session_state.setdefault("share", dict(id=None, on=False, sent={}))


def can():
    """False when this browser can't remember an ID. Then ratings couldn't be changed or deleted later."""
    return bool(st.session_state.get("share_kept", True))


def turn(on):
    """Start or stop sharing. Stopping deletes this student's ratings from the shared list."""
    share = mine()
    st.session_state.share = dict(share, on=bool(on), id=share["id"] or (secrets.token_urlsafe(16) if on else None))


def _wanted():
    """What the shared list should hold for this browser, or None to leave it as it is.

    A plan with no classes may be one the browser lost or we couldn't open. That's no reason to delete what the
    student shared: turning the switch off or starting over does that.
    """
    history = state.plan()["history"]
    if not mine()["on"]:
        return {}
    return None if not history or state.is_sample() else shared.to_share(history, state.course_ratings(), CATALOG["courses"])


def _allowed(browser):
    now = time.monotonic()
    with BOX.lock:
        if len(BOX.sends) > 5000:
            BOX.sends = {b: times for b, times in BOX.sends.items() if times[-1] > now - WINDOW}
        times = [t for t in BOX.sends.get(browser, ()) if t > now - WINDOW]
        if len(times) >= LIMIT:
            return False
        BOX.sends[browser] = times + [now]
        return True


def sync():
    """Send what changed. Runs before each page, and does nothing when nothing changed."""
    ss, share, where = st.session_state, mine(), url()
    ss.share_note = None
    if not where or not ss.restored or not can():
        return
    want = _wanted()
    if want is None or want == share["sent"]:
        if not share["on"] and not share["sent"]:
            share["id"] = None  # Nothing is shared, so there's nothing to remember.
        return
    # Taking ratings back is never held up.
    adds = any(share["sent"].get(c) != item for c, item in want.items())
    if adds and not _allowed(share["id"]):
        ss.share_note = SLOW
        return

    def work(con):
        shared.save(con, share["id"], want)
        return True

    if _run(where, work):
        share["sent"] = want
        if not share["on"]:
            share["id"] = None
    else:
        ss.share_note = DOWN


def card():
    """The switch on Course ratings, with exactly what is stored."""
    share, sample = mine(), state.is_sample()
    with st.container(border=True, key="card_share", gap="small"):
        st.header("Share with other students", anchor=False)
        state.bind("w_share", share["on"])
        st.toggle("Share my ratings", key="w_share", disabled=not share["on"] and (sample or not can()),
                  on_change=lambda: turn(st.session_state.w_share))
        if sample:
            st.caption("This is the sample student, so these ratings are never shared. Start over to make your own plan.")
        elif not can():
            st.caption("This browser can't remember anything for us, so you couldn't take a rating back later. Sharing is off here.")
        elif share["on"]:
            many = len(share["sent"])
            st.caption((f"You're sharing {many} rating{'' if many == 1 else 's'}, without your name. " if many else
                        "Rate a class and it's shared, without your name. ") +
                       "Turn this off to delete what you shared. Do that before you clear this browser's data, because after that we can't tell "
                       "which ratings are yours.")
        else:
            st.caption("It's off until you turn it on. Then we'd store the class, your rating, the quarter you took it and a random ID "
                       "from this browser. We never store your name, email, grades, major or plan.")
        if note := st.session_state.get("share_note"):
            st.warning(note, icon=":material/cloud_off:" if note == DOWN else ":material/hourglass_top:")


# ---- Showing what students said

FROM = "From students who use this app, not from UC Davis. We can't check that they took the class."


def words_for(code, found=None):
    """"3.4 Medium (12 ratings)", or "Not enough ratings yet"."""
    item = (averages() if found is None else found).get(code)
    return f"{shared.label(item[0])} ({item[1]} ratings)" if item else "Not enough ratings yet"
