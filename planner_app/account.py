"""The bell at the top right: sign in with just an email, keep your plan in your account, and get reminder emails.

Accounts turn on when the app has a database (RATINGS_DATABASE_URL, the same one shared ratings use). Emails turn on
when it also has RESEND_API_KEY and REMINDERS_FROM. Without them everything else works the same. docs/self-hosting.md
has the steps.

A plan belongs to one email. Signing in opens that email's plan, and every change is saved back to it. When the browser
and the account hold different plans, the student picks: nothing is ever replaced without asking.
"""
from __future__ import annotations

import json
import logging
import threading
import time

import streamlit as st

from backend import accounts, mail, minors, reminders, shared_ratings, watch

from . import sharing, state, words

APP_URL = "https://aggie-course-planner.streamlit.app"
WAIT = 20  # Seconds without a change before Resend hears about it, so moving ten classes is one update.
TRIES, WINDOW = 10, 600  # The most times one tab can sign in, and in how many seconds.
WIDE = 380  # pixels. On a phone it's as wide as the screen allows.
DOWN = "We couldn't reach your account just now. Your changes are safe in this browser, and we'll keep trying."
FULL = "Today's email limit is used up, so some reminders aren't set yet. Open the app tomorrow and we'll finish."
SAMPLE = "This is the sample student, so it isn't saved to your account."
log = logging.getLogger(__name__)


class _Box:
    """Reminder updates waiting to run, for everyone using the app."""

    def __init__(self):
        self.lock, self.sending = threading.Lock(), threading.Lock()
        self.timers, self.trouble = {}, {}


BOX = _Box()


def ready():
    return sharing.ready()


def me():
    """The signed-in account, or None: dict(email, version, content, share, reminders, note).

    content and share are what the account holds, as far as we know. None means it needs saving.
    """
    return st.session_state.setdefault("account", None)


# ---- Comparing plans

def _content():
    """Everything on the screen, without the date it was saved, so two copies can be compared."""
    snap = state.snapshot()
    del snap["saved"]
    return json.dumps(snap, ensure_ascii=False, sort_keys=True)


def is_shown(text):
    """Is this saved plan the one on the screen?"""
    try:
        saved = json.loads(text)
        saved.pop("saved", None)
        if not (saved.get("due") or {}).get("items"):
            saved.pop("due", None)  # Plans saved before Due dates was removed hold an empty list.
    except (ValueError, AttributeError):
        return False
    return json.dumps(saved, ensure_ascii=False, sort_keys=True) == _content()


def _blank(text):
    """True when a saved plan holds nothing a student would miss."""
    try:
        saved = json.loads(text or "{}")
        plan = saved.get("plan") or {}
        return not (plan.get("history") or plan.get("exams") or any((plan.get("quarters") or {}).values())
                    or (saved.get("profile") or {}).get("ready"))
    except (ValueError, AttributeError):
        return False


def _own_plan():
    """Is there a plan of the student's own on the screen?"""
    return (state.has_data() or bool(state.profile().get("ready"))) and not state.is_sample()


# ---- Signing in and out

def _hold(row, content=None):
    st.session_state.account = dict(email=row["email"], version=row["version"], content=content, share=row.get("share", ""),
                                    reminders=row["reminders"], note=None)


def _adopt_share(row):
    """Shared ratings go with the account, so one student isn't counted twice on two devices."""
    try:
        theirs = shared_ratings.read(json.loads(row["share"] or "null"))
    except ValueError:
        theirs = None
    here = sharing.mine()
    if theirs and theirs["id"] != here["id"]:
        if here["id"] and here["sent"]:
            sharing.take_back(here["id"])
        st.session_state.share = theirs


def _open(row):
    """Show the account's own plan in place of what's on the screen."""
    error = None if _blank(row["plan"]) else state.import_text(row["plan"])
    if error or _blank(row["plan"]):
        state.reset()
    st.session_state.unopened = row["plan"] if error else None
    _adopt_share(row)
    _hold(row, _content())
    soon(row["email"])
    return error


def _sign_in():
    ss = st.session_state
    ss.sign_in_error = None
    email = accounts.tidy(ss.get("w_account_email"))
    if not email:
        ss.sign_in_error = "Type your full email, like you@ucdavis.edu."
        return
    now = time.monotonic()
    ss.sign_ins = [t for t in ss.get("sign_ins", ()) if t > now - WINDOW] + [now]
    if len(ss.sign_ins) > TRIES:
        ss.sign_in_error = "That's a lot of sign-ins at once. Try again in a few minutes."
        return
    found = sharing.run(sharing.url(), lambda con: accounts.sign_in(con, email), again=True)
    if not found:
        ss.sign_in_error = "We couldn't reach the accounts just now. Try again in a minute. Your plan is safe in this browser."
        return
    row, made = found
    if made or _blank(row["plan"]):
        if state.is_sample():
            state.reset()  # The made-up student never becomes someone's plan.
        _hold(row)
        ss.device_note = (f"You're signed in as {_plain(email)}. This is a new account, so check the spelling." if made else
                          f"You're signed in as {_plain(email)}.")
    elif _own_plan() and not is_shown(row["plan"]):
        ss.choose = dict(row=row, why="sign in")
    else:
        ss.device_note = "We couldn't open the plan in your account. Get a copy of it under Your plan." if _open(row) else \
            "Welcome back! We opened your saved plan."


def _sign_out(anyway=False):
    """Save, then clear this browser, so the next person here starts with their own plan."""
    ss, email = st.session_state, me()["email"]
    sync(again=True)
    if not anyway and me() and (me()["note"] == DOWN or ss.get("choose")):
        ss.stuck = True
        return
    ss.account = ss.unopened = ss.choose = None
    ss.stuck = False
    ss.share = dict(id=None)  # What they shared stays shared. It's in their account.
    state.reset()
    ss.device_note = f"You're signed out. Your plan is saved to {_plain(email)}."


def reopen():
    """Back from the sample student to the account's own plan. None, or a plain message."""
    row = sharing.run(sharing.url(), lambda con: (accounts.get(con, me()["email"]),), again=True)
    if not row or not row[0]:
        return "We couldn't reach your account just now. Try again in a minute."
    return _open(row[0])


@st.dialog("Delete your account?")
def _delete_dialog():
    email = me()["email"]
    st.write(f"This deletes the plan saved to **{_plain(email)}** and stops your reminder emails. "
             "The plan stays in this browser until you start over.")
    with st.container(horizontal=True):
        if st.button("Yes, delete it", type="primary", icon=":material/delete:", key="account_delete_yes"):
            if _delete(email):
                st.session_state.account = None
                st.session_state.device_note = "Your account is deleted."
                st.rerun()
            st.error("We couldn't delete it just now. Try again in a minute.")
        if st.button("Keep my account", key="account_delete_no"):
            st.rerun()


def _delete(email):
    """Waiting emails go first: once the row is gone, nothing here knows about them."""
    return _stop(email) and sharing.run(sharing.url(), lambda con: accounts.delete(con, email) or True, again=True)


# ---- Keeping the account up to date

def sync(again=False):
    """Save what changed. Runs before each page, and does nothing when nothing changed."""
    ss, a = st.session_state, me()
    if not a or not ready() or not ss.restored or ss.get("choose"):
        return
    if state.is_sample():
        a["note"] = SAMPLE
        return
    if ss.get("unopened") and not state.has_data():
        return  # The account has a plan we couldn't open. Don't write over it with an empty one.
    content, share = _content(), json.dumps(sharing.mine()) if sharing.mine()["id"] else ""
    if (content, share) == (a["content"], a["share"]):
        a["note"] = None
        return
    text = state.export_text()
    if len(text.encode()) > accounts.MOST_BYTES:
        a["note"] = "This plan is too big for your account. It's still kept in this browser."
        return

    def work(con):
        version = accounts.save(con, a["email"], a["version"], text, share)
        return version, None if version else accounts.get(con, a["email"])

    done = sharing.run(sharing.url(), work, again=again)
    if done is None:
        a["note"] = DOWN
        return
    version, row = done
    if row and not is_shown(row["plan"]):
        ss.choose = dict(row=row, why="changed")
    elif row or version:
        a.update(version=version or row["version"], content=content, share=share if version else row["share"], note=None)
        soon(a["email"])
    else:
        ss.account = None
        ss.device_note = "That account was deleted, so you're signed out. Your plan is still in this browser."


def kept():
    """What this browser remembers about the account, beside the plan."""
    a = me()
    if not a:
        return ""
    return json.dumps(dict(email=a["email"], version=a["version"], clean=state.is_sample() or a["content"] == _content()))


def read_kept(raw):
    """What kept() saved: dict(email, version, clean), or None."""
    try:
        old = json.loads(raw or "null")
        old = dict(email=accounts.tidy(old["email"]), version=int(old["version"]), clean=bool(old["clean"]))
    except (ValueError, TypeError, KeyError):
        return None
    return old if old["email"] else None


def restore(raw):
    """After a refresh: open the account this browser was signed in to. The browser's own copy is already on the screen."""
    old = read_kept(raw)
    if not old or not ready():
        return
    email, version, clean = old["email"], old["version"], old["clean"]
    ss = st.session_state
    found = sharing.run(sharing.url(), lambda con: (accounts.get(con, email),))
    if not found:
        _hold(dict(email=email, version=version, reminders=True), _content() if clean else None)
        me()["note"] = DOWN
        return
    row = found[0]
    if not row:
        ss.device_note = "The account this browser used was deleted. Your plan is still here."
    elif _own_plan() and is_shown(row["plan"]):
        _adopt_share(row)
        _hold(row, _content())
        soon(email)
    elif clean or not _own_plan():
        ss.device_note = "We couldn't open the plan in your account. Get a copy of it under Your plan." if _open(row) else \
            "Welcome back! We opened your saved plan."
    elif row["version"] == version:
        _adopt_share(row)
        _hold(row)  # The last changes here never reached the account. They're saved next.
    else:
        ss.choose = dict(row=row, why="changed")


# ---- Reminder emails

def sender():
    """(key, from), or None while the owner hasn't set up email."""
    key, address = sharing.setting("RESEND_API_KEY"), sharing.setting("REMINDERS_FROM")
    return (key, address) if key and address else None


def app_url():
    return (sharing.setting("APP_URL") or APP_URL).rstrip("/")


def soon(email, wait=None):
    """Update this student's waiting emails, on the side, once they stop changing things."""
    who, where, app = sender(), sharing.url(), app_url()
    if not who or not where:
        return
    timer = threading.Timer(WAIT if wait is None else wait, _refresh, (email, who, where, app))
    timer.daemon = True
    with BOX.lock:
        if old := BOX.timers.pop(email, None):
            old.cancel()
        BOX.timers[email] = timer
        timer.start()


def _refresh(email, who, where, app):
    """True when the emails waiting at Resend match the plan."""
    trouble = None
    try:
        with BOX.sending, mail.Mail(*who) as post:  # One at a time: two updates of the same plan would send twice.
            con = shared_ratings.connect(where)
            try:
                accounts.set_up(con)
                reminders.refresh(con, email, post, app)
            finally:
                con.close()
    except mail.Full:
        trouble = FULL
    except Exception as error:  # Nothing here may stop the app. The next visit tries again.
        trouble = "We couldn't set some of your reminder emails. We'll try again the next time you open the app."
        log.warning("Reminders: %s: %s", type(error).__name__, str(error).split("\n")[0].replace(email, "someone"))
    BOX.trouble[email] = trouble
    return trouble is None


def _stop(email):
    """Turn reminders off and cancel the ones waiting. True when that worked."""
    if not sharing.run(sharing.url(), lambda con: accounts.set_reminders(con, email, False) or True, again=True):
        return False
    who = sender()
    return _refresh(email, who, sharing.url(), app_url()) if who else True


def _turn_reminders():
    a, on = me(), st.session_state.w_reminders
    if on:
        done = sharing.run(sharing.url(), lambda con: accounts.set_reminders(con, a["email"], True) or True, again=True)
        soon(a["email"], 0)
    else:
        done = _stop(a["email"])
    if done:
        a["reminders"] = on
    else:
        st.session_state.device_note = "We couldn't change that just now. Try again in a minute."


# ---- The bell

def bar():
    """At the top right of every page, except while the student picks between two plans."""
    if not ready() or st.session_state.get("choose"):
        return
    a = me()
    with st.container(key="top_right", width="content"):
        if not a:
            with st.popover("Sign in", icon=":material/notifications:", key="bell"), st.container(key="bell_panel", width=WIDE, gap="small"):
                _form()
            return
        rows = reminders.coming(state.snapshot(), watch.now().date())
        week = sum(1 for r in rows if (r["date"] - watch.now().date()).days < 7)
        with (st.popover(f"Reminders ({week})" if week else "Reminders", icon=":material/notifications:", key="bell_in"),
              st.container(key="bell_panel", width=WIDE, gap="small")):
            _panel(a, rows)


def _form():
    st.header("Save your plan and get reminders", anchor=False)
    st.write("Type your email. That's the whole sign-up.")
    with st.form("sign_in", border=False):
        st.text_input("Email", key="w_account_email", type="email", autocomplete="email", placeholder="you@ucdavis.edu")
        st.form_submit_button("Continue", type="primary", width="stretch", on_click=_sign_in, disabled=not st.session_state.restored,
                              key="account_go")
    if error := st.session_state.get("sign_in_error"):
        st.error(error, icon=":material/error:")
    st.caption(("We'll save your plan to this email and remind you before the last day to add a class." if sender() else
                "We'll save your plan to this email, so you can open it on any device.")
               + " There's no password, so anyone who types your email can open your plan.")


def _panel(a, rows):
    today = watch.now().date()
    st.header("Coming up", anchor=False)
    if rows:
        st.markdown("\n".join(f"- **{words.date_text(r['date'], today)}:** {_plain(r['what'] + '. ' + r['more'])}" for r in rows))
        st.page_link(reminders.CALENDAR, label="See the registrar's calendar", icon=":material/open_in_new:")
    else:
        st.write("Nothing in the next four weeks. We'll remind you the day before the last day to add a class.")
    if sender():
        state.bind("w_reminders", a["reminders"])
        st.toggle("Email me these", key="w_reminders", on_change=_turn_reminders)
        st.caption(f"One email, the morning before the last day to add a class. We send it to {_plain(a['email'])}." if a["reminders"] else
                   "Reminder emails are off.")
        if a["reminders"] and (trouble := BOX.trouble.get(a["email"])):
            st.warning(trouble, icon=":material/schedule_send:")
    else:
        st.caption("Reminder emails aren't switched on yet, so check here for now.")
    st.divider()
    st.markdown(f"Signed in as **{_plain(a['email'])}**")
    if a["note"]:
        st.warning(a["note"], icon=":material/cloud_off:" if a["note"] == DOWN else ":material/info:")
    else:
        st.caption("Your plan is saved to your account.")
    if st.session_state.get("stuck"):
        st.warning("Your last changes aren't saved to your account yet. If you sign out now, you lose them.", icon=":material/warning:")
        st.button("Sign out anyway", key="account_out_anyway", on_click=_sign_out, args=(True,), width="stretch")
    st.button("Sign out", icon=":material/logout:", key="account_out", on_click=_sign_out, width="stretch")
    if st.button("Delete my account", type="tertiary", key="account_delete"):
        _delete_dialog()


def _plain(text):
    """Typed words and emails, shown as they are and never as Markdown. The invisible mark after @ keeps an email from
    turning into a link."""
    return "".join("\\" + c if c in "\\`*_{}[]()#+-.!|~<>$:" else c for c in text).replace("@", "@\u2060")


# ---- Whole pages shown in place of the one that was asked for

def page():
    """True when this took over the page: a link from an email, or two plans to pick from."""
    code = st.query_params.get("stop")
    if code and ready():
        _stop_page(code)
        return True
    if st.session_state.get("choose"):
        _choose_page(**st.session_state.choose)
        return True
    return False


def _stop_page(code):
    found = sharing.run(sharing.url(), lambda con: (accounts.by_stop_code(con, code),), again=True)
    row = found and found[0]
    st.title("Reminder emails", anchor=False)
    if not found:
        st.warning("We couldn't reach the accounts just now. Try this link again in a minute.")
    elif not row:
        st.write("That account was deleted, so it doesn't get any emails.")
    elif not row["reminders"]:
        st.success(f"Reminder emails to {_plain(accounts.hint(row['email']))} are off.", icon=":material/check:")
        st.caption("Change your mind? Sign in, press the bell and turn on Email me these.")
    else:
        st.write(f"Stop sending reminders to **{_plain(accounts.hint(row['email']))}**?")
        if st.button("Stop the emails", type="primary", key="stop_emails"):
            if _stop(row["email"]):
                if me() and me()["email"] == row["email"]:
                    me()["reminders"] = False
                st.rerun()
            st.error("We couldn't stop all of them just now. Try again in a minute.")
    if st.button("Go to the planner", type="tertiary", key="stop_done"):
        st.query_params.clear()
        st.rerun()


def _about(text):
    """What's in a plan, in one line each."""
    try:
        saved = json.loads(text)
        profile, plan = {**state.DEFAULT_PROFILE, **(saved.get("profile") or {})}, saved.get("plan") or {}
        planned = sum(len(codes) for codes in (plan.get("quarters") or {}).values())
        lines = [f"**{words.plan_major(profile)}**" + (f" + {minors.name(profile['minor'])}" if profile.get("minor") else ""),
                 f"{words.plural(len(plan.get('history') or []), 'class', 'classes')} taken, {planned} planned"]
        return lines + ([f"Last saved {words.day_year(saved['saved'])}"] if saved.get("saved") else [])
    except (ValueError, TypeError, KeyError, AttributeError):
        return ["We can't read what's in this one."]


def _choose_page(row, why):
    ss, here = st.session_state, state.export_text()
    st.title("Which plan do you want to keep?", anchor=False)
    st.write(f"**{_plain(row['email'])}** already has a saved plan, and it isn't the one in this browser." if why == "sign in" else
             "Your plan was changed on another device or in another tab, and you have changes here too.")
    st.write("The one you don't pick is replaced. Download a copy first if you might want it.")
    left, right = st.columns(2, gap="medium")
    for place, name, text, key, button in ((left, "Saved to your account", row["plan"], "theirs", "Open my saved plan"),
                                           (right, "In this browser", here, "here", "Keep this one")):
        with place, st.container(border=True, key=f"card_choose_{key}"):
            st.header(name, anchor=False)
            st.markdown("  \n".join(line if key == "theirs" or not line.startswith("Last saved") else "Not saved to your account yet"
                                    for line in _about(text)))
            picked = st.button(button, type="primary", key=f"choose_{key}", width="stretch")
            st.download_button("Download a copy", text, file_name=f"my-aggie-plan-{key}.json", mime="application/json", on_click="ignore",
                               icon=":material/download:", key=f"copy_{key}", width="stretch")
        if picked:
            ss.choose, ss.stuck = None, False
            if key == "theirs":
                ss.device_note = "We couldn't open that plan. Get a copy of it under Your plan." if _open(row) else "We opened your saved plan."
            else:
                _adopt_share(row)
                _hold(row)  # Saved on the next run.
                ss.device_note = "We kept this plan and saved it to your account."
            st.rerun()
    if why == "sign in" and st.button("Don't sign in", type="tertiary", key="choose_neither"):
        ss.choose = None
        st.rerun()
