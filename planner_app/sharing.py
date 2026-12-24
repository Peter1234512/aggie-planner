"""Sharing course ratings with other students. Off until the student turns it on.

Every rating goes on Everyone's ratings (app_pages/everyone.py) as soon as it's sent. Averages show in other places,
once enough students rated a class.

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

from backend import accounts, shared_ratings as shared

from . import state
from .engine import CATALOG

NAME = "RATINGS_DATABASE_URL"
FRESH = 3600  # Seconds between reads. A rating sent from this app shows right away. The free database sleeps in between.
RETRY = 60  # Seconds to leave the database alone after it couldn't be reached.
PATIENCE = 2  # Seconds a page waits for the averages the first time. Then it goes on without them.
LIMIT, WINDOW = 60, 600  # The most times one browser can send changes, and in how many seconds.
DOWN = "We couldn't reach the shared ratings just now. Your own ratings are safe here, and we'll try again."
SLOW = "That's a lot of changes at once. We'll share the rest in a few minutes."
log = logging.getLogger(__name__)


class _Box:
    """What everyone using the app has in common: all the ratings, and when to leave the database alone."""

    def __init__(self):
        self.lock, self.making = threading.Lock(), threading.Lock()
        self.clear()

    def clear(self):
        self.rows, self.averages, self.version = [], {}, 0
        self.read_at, self.down_until, self.table, self.sends, self.reading = None, 0.0, False, {}, None

    def keep(self, rows, version=None):
        """The ratings as they are now. version: what this was read after. A slow read never replaces something newer."""
        with self.lock:
            if version in (None, self.version):
                if rows != self.rows or self.read_at is None:
                    self.rows, self.averages, self.version = rows, shared.averages(rows), self.version + 1
                self.read_at = time.monotonic()


BOX = _Box()


# ---- The database

def setting(name):
    """Something the owner set as an environment variable or a Streamlit secret, or ""."""
    value = os.environ.get(name, "")
    if not value:
        try:
            value = str(st.secrets.get(name, "") or "")
        except Exception:  # No secrets file at all is normal.
            value = ""
    return value.strip()


def url():
    """The database's address, or "" when the owner hasn't set one."""
    return shared.address(setting(NAME))


def ready():
    return bool(url())


def run(where, work, again=False):
    """work(connection)'s answer, or None when the database can't be reached. Never raises.

    Right after a failure it answers None without trying, so a database that's down doesn't slow every page.
    `again` tries anyway, for when someone pressed a button.
    """
    if time.monotonic() < BOX.down_until and not again:
        return None
    try:
        con = shared.connect(where)
        try:
            with BOX.making:  # Two visitors can't make the table at the same moment.
                if not BOX.table:
                    shared.set_up(con)
                    accounts.set_up(con)
                    BOX.table = True
            answer = work(con)
            BOX.down_until = 0.0
            return answer
        finally:
            con.close()
    except Exception as error:  # Whatever is wrong with the database, the rest of the app keeps working.
        BOX.down_until = time.monotonic() + RETRY
        log.warning("Database: %s: %s", type(error).__name__, str(error).split("\n")[0])
        return None


def _read(where, version, done):
    try:
        found = run(where, shared.everyone)
        if found is not None:
            BOX.keep(found, version)
    finally:
        with BOX.lock:
            BOX.reading = None
        done.set()


def _freshen(patience=PATIENCE):
    """Read the ratings again when they're an hour old. It happens on the side, so a slow database never holds up a page for long."""
    where = url()
    if not where:
        return
    with BOX.lock:
        now = time.monotonic()
        old = BOX.read_at is None or now - BOX.read_at > FRESH
        if old and BOX.reading is None and now >= BOX.down_until:
            BOX.reading = threading.Event()
            threading.Thread(target=_read, args=(where, BOX.version, BOX.reading), daemon=True).start()
        waiting = BOX.reading
    if waiting and BOX.read_at is None:
        waiting.wait(patience)


def averages():
    """{class: (average, how many)} for classes at least 5 students rated."""
    _freshen()
    return BOX.averages if ready() else {}


def latest(patience=PATIENCE):
    """(stamp, ratings), read together. The stamp is (version, whether the database can't be reached). It changes when
    there's something new to show. The ratings are as shared.everyone gives them, or None until they've been read."""
    _freshen(patience)
    with BOX.lock:
        unread = BOX.read_at is None
        return (BOX.version, unread and time.monotonic() < BOX.down_until), None if unread else BOX.rows


def stamp():
    """Quick enough to ask every few seconds: it never waits for the database."""
    return latest(patience=0)[0]


def everyone():
    return latest()[1] or []


# ---- This student's ratings

NOTHING = dict(on=False, sent={}, open=False, listed=False)


def mine():
    """dict(id, on, sent, open, listed): kept by this browser, never in the saved plan file. See shared.read."""
    share = st.session_state.setdefault("share", dict(id=None))
    for key, value in NOTHING.items():  # A tab that was open during an update can miss a newer one.
        share.setdefault(key, value)
    return share


def can():
    """False when this browser can't remember an ID. Then ratings couldn't be changed or deleted later."""
    return bool(st.session_state.get("share_kept", True))


def turn(on):
    """Start or stop sharing. Stopping deletes this student's ratings from the shared list.

    The switch says that everyone sees each rating, so turning it on agrees to that.
    """
    share = mine()
    st.session_state.share = dict(share, on=bool(on), open=bool(on), id=share["id"] or (secrets.token_urlsafe(16) if on else None))


def show_mine():
    """For a student who started sharing when others saw only averages: list their ratings too."""
    st.session_state.share = dict(mine(), open=True)


def take_back(ident):
    """Delete what another browser of the same student shared, once both are signed in to one account."""
    def work(con):
        shared.save(con, ident, {})
        return shared.everyone(con)

    rows = run(url(), work)
    if rows is not None:
        BOX.keep(rows)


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
    if want is None or (want == share["sent"] and (not want or share["listed"] == share["open"])):
        if not share["on"] and not share["sent"]:
            share.update(id=None, open=False, listed=False)  # Nothing is shared, so there's nothing to remember.
        return
    # Taking ratings back is never held up.
    adds = any(share["sent"].get(c) != item for c, item in want.items())
    if adds and not _allowed(share["id"]):
        ss.share_note = SLOW
        return

    def work(con):
        shared.save(con, share["id"], want, share["open"])
        return shared.everyone(con)  # The database is awake anyway, so everyone sees the change right away.

    rows = run(where, work)
    if rows is not None:
        BOX.keep(rows)
        share.update(sent=want, listed=share["open"] and bool(want))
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
                       "Turn this off to delete what you shared." + ("" if st.session_state.get("account") else
                       " Do that before you clear this browser's data, because after that we can't tell which ratings are yours."))
            if not share["open"]:
                st.info("**There's a new page with everyone's ratings.** Yours aren't on it, because you started sharing when other students "
                        "could see only averages. Want each one listed there too, with its class and quarter, but no name?",
                        icon=":material/groups:")
                st.button("List my ratings too", icon=":material/check:", on_click=show_mine, key="share_open")
        else:
            st.caption("It's off until you turn it on. Then everyone can see each rating on **Everyone's ratings**, with the class and "
                       "the quarter you took it, but not your name. We'd store those and a random ID from this browser. "
                       "The shared list never has your name, email, grades, major or plan.")
        if note := st.session_state.get("share_note"):
            st.warning(note, icon=":material/cloud_off:" if note == DOWN else ":material/hourglass_top:")
        st.page_link("app_pages/everyone.py", label="See everyone's ratings", icon=":material/groups:")


# ---- Showing what students said

FROM = "From students who use this app, not from UC Davis. We can't check that they took the class."


def words_for(code, found=None):
    """"3.4 Medium (12 ratings)", or "Not enough ratings yet"."""
    item = (averages() if found is None else found).get(code)
    return f"{shared.label(item[0])} ({item[1]} ratings)" if item else "Not enough ratings yet"
