"""The bell at the top right: sign in with just an email, keep your plan in your account, and get your schedule by email.

Accounts turn on when the app has a database (RATINGS_DATABASE_URL, the same one shared ratings use). Emails turn on
when it also has RESEND_API_KEY and REMINDERS_FROM. Without them everything else works the same. docs/self-hosting.md
has the steps.

A plan belongs to one email. Signing in opens that email's plan, and every change is saved back to it. When the browser
and the account hold different plans, the student picks: nothing is ever replaced without asking.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time

import streamlit as st

from backend import accounts, mail, minors, shared_ratings

from . import schedule_email, sharing, state, words

APP_URL = "https://aggie-course-planner.streamlit.app"
WAIT = 20  # Seconds without a change before a new student's schedule is sent, so it isn't sent after the first class they add.
MOST, DAY = 10, 86400  # The most emails one address gets, and in how many seconds. The free plan sends 100 a day to everyone.
TRIES, WINDOW = 10, 600  # The most times one tab can sign in, and in how many seconds.
WIDE = 380  # pixels. On a phone it's as wide as the screen allows.
DOWN = "We couldn't reach your account just now. Your changes are safe in this browser, and we'll keep trying."
FULL = "Today's email limit is used up, so your schedule wasn't sent. Try again tomorrow."
UNSENT = "We couldn't email your schedule just now. Try again in a minute."
ENOUGH = f"That's {MOST} emails in a day. Try again tomorrow."
OFF = "Emails to this address are off. The link at the bottom of the last one turns them back on."
NOTHING = "There are no classes to send yet. Add some on your graduation plan first."
SAMPLE = "This is the sample student, so it isn't saved to your account."
log = logging.getLogger(__name__)


class _Box:
    """Emails about to be sent, for everyone using the app."""

    def __init__(self):
        self.lock, self.sending = threading.Lock(), threading.Lock()
        self.timers, self.trouble, self.times = {}, {}, {}
        self.done = set()  # Students whose first email was sent, or who don't want any.


BOX = _Box()


def ready():
    return sharing.ready()


def me():
    """The signed-in account, or None: dict(email, version, content, share, reminders, note). reminders: may we email them?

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
    soon(row["email"], 0)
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
        ss.device_note = (f"We're emailing your schedule to {_plain(email)}. Is that spelled right?" if made and sender() and _planned() else
                          f"You're signed in as {_plain(email)}." + (" This is a new account, so check the spelling." if made else ""))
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
    st.write(f"This deletes the plan saved to **{_plain(email)}**. The plan stays in this browser until you start over.")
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
    BOX.done.discard(email)
    return sharing.run(sharing.url(), lambda con: accounts.delete(con, email) or True, again=True)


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
    first = a["content"] is None
    if row and not is_shown(row["plan"]):
        ss.choose = dict(row=row, why="changed")
    elif row or version:
        a.update(version=version or row["version"], content=content, share=share if version else row["share"], note=None)
        soon(a["email"], 0 if first else None)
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
        soon(email, 0)
    elif clean or not _own_plan():
        ss.device_note = "We couldn't open the plan in your account. Get a copy of it under Your plan." if _open(row) else \
            "Welcome back! We opened your saved plan."
    elif row["version"] == version:
        _adopt_share(row)
        _hold(row)  # The last changes here never reached the account. They're saved next.
    else:
        ss.choose = dict(row=row, why="changed")


# ---- The schedule email

def sender():
    """(key, from), or None while the owner hasn't set up email."""
    key, address = sharing.setting("RESEND_API_KEY"), sharing.setting("REMINDERS_FROM")
    return (key, address) if key and address else None


def app_url():
    return (sharing.setting("APP_URL") or APP_URL).rstrip("/")


def _planned():
    """Is there a class to email about?"""
    return any(state.plan()["quarters"].values())


def soon(email, wait=None):
    """Email a new student their schedule, on the side, once their plan has classes and they stop changing it."""
    who, where, app = sender(), sharing.url(), app_url()
    if not who or not where or email in BOX.done:
        return
    timer = threading.Timer(WAIT if wait is None else wait, _send, (email, who, where, app))
    timer.daemon = True
    with BOX.lock:
        if old := BOX.timers.pop(email, None):
            old.cancel()
        BOX.timers[email] = timer
        timer.start()


def _send(email, who, where, app, again=False):
    """Email the plan in the account: once after signing up, and `again` each time the student asks. None, or what went wrong."""
    trouble = None
    try:
        with BOX.sending, mail.Mail(*who) as post:  # One at a time, so two tabs can't both send the first one.
            con = shared_ratings.connect(where)
            try:
                accounts.set_up(con)
                row, last = accounts.get(con, email), accounts.last_sent(con, email)
                con.commit()  # Don't hold a transaction open while Resend answers.
                if last or row and not row["reminders"]:
                    BOX.done.add(email)
                message = row and row["reminders"] and (again or not last) and schedule_email.write(
                    row["plan"], app, f"{app}/?stop={row['stop_code']}")
                times = [t for t in BOX.times.get(email, ()) if t > time.monotonic() - DAY]
                if message and len(times) >= MOST:
                    trouble = ENOUGH
                elif message:
                    # Resend answers a repeated key with the email it already sent. So the key names what this one says and the
                    # email before it: a retry can't send twice, and asking again does.
                    said = hashlib.sha256(json.dumps(message, sort_keys=True).encode()).hexdigest()[:16]
                    accounts.note_sent(con, email, said, post.send(email, message, f"schedule/{row['stop_code']}/{said}/{last or 'first'}"))
                    BOX.done.add(email)
                    BOX.times[email] = [*times, time.monotonic()]
                elif again:
                    trouble = NOTHING if row and row["reminders"] else OFF
            finally:
                con.close()
    except mail.Full:
        trouble = FULL
    except Exception as error:  # Nothing here may stop the app. The next visit tries again.
        trouble = UNSENT
        log.warning("Schedule email: %s: %s", type(error).__name__, str(error).split("\n")[0].replace(email, "someone"))
    BOX.trouble[email] = trouble
    return trouble


def _send_again():
    """The button. It sends what's on the screen, so the plan is saved first."""
    ss, a = st.session_state, me()
    sync(again=True)
    if not me() or ss.get("choose"):
        return
    trouble = a["note"] or _send(a["email"], sender(), sharing.url(), app_url(), again=True)
    ss.sent = dict(email=a["email"], revision=ss.revision, trouble=trouble)


def _set_emails(email, on):
    """True when that worked."""
    done = sharing.run(sharing.url(), lambda con: accounts.set_emails(con, email, on) or True, again=True)
    if done:
        BOX.done.discard(email)
        if me() and me()["email"] == email:
            me()["reminders"] = on
    return bool(done)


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
        with st.popover("My account", icon=":material/notifications:", key="bell_in"), st.container(key="bell_panel", width=WIDE, gap="small"):
            _panel(a)


def _form():
    st.header("Get your schedule by email" if sender() else "Save your plan", anchor=False)
    st.write("Type your email. That's the whole sign-up.")
    with st.form("sign_in", border=False):
        st.text_input("Email", key="w_account_email", type="email", autocomplete="email", placeholder="you@ucdavis.edu")
        st.form_submit_button("Continue", type="primary", width="stretch", on_click=_sign_in, disabled=not st.session_state.restored,
                              key="account_go")
    if error := st.session_state.get("sign_in_error"):
        st.error(error, icon=":material/error:")
    st.caption(("We'll email you your course schedule and save your plan, so you can open it on any device." if sender() else
                "We'll save your plan to this email, so you can open it on any device.")
               + " There's no password, so anyone who types your email can open your plan.")


def _panel(a):
    email, sent = _plain(a["email"]), st.session_state.get("sent") or {}
    if not sender():
        st.header("Your account", anchor=False)
    else:
        st.header("Your schedule by email", anchor=False)
        if not a["reminders"]:
            st.write(f"Emails to {email} are off.")
            st.button("Turn emails on", icon=":material/mail:", key="emails_on", on_click=_set_emails, args=(a["email"], True), width="stretch")
        elif not _planned():
            st.write(f"Add classes to your graduation plan and we'll email your schedule to {email}.")
        else:
            st.write(f"We send your schedule to {email} once, when you sign up. Changed your plan since then? Send yourself the new one.")
            st.button("Email me my schedule", icon=":material/mail:", type="primary", key="email_me", on_click=_send_again, width="stretch")
            fresh = (sent.get("email"), sent.get("revision")) == (a["email"], st.session_state.revision)
            if trouble := sent["trouble"] if fresh else BOX.trouble.get(a["email"]):
                st.warning(trouble, icon=":material/unsubscribe:")
            elif fresh:
                st.success("Sent! It can take a minute. If you don't see it, check your spam folder.", icon=":material/check:")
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
    st.title("Emails from the planner", anchor=False)
    if not found:
        st.warning("We couldn't reach the accounts just now. Try this link again in a minute.")
    elif not row:
        st.write("That account was deleted, so it doesn't get any emails.")
    else:
        on, who = row["reminders"], _plain(accounts.hint(row["email"]))
        if on:
            st.write(f"Stop sending emails to **{who}**?")
        else:
            st.success(f"Emails to {who} are off.", icon=":material/check:")
        if st.button("Stop the emails" if on else "Turn them back on", type="primary" if on else "secondary", key="stop_emails" if on else "start_emails"):
            if _set_emails(row["email"], not on):
                st.rerun()
            st.error("We couldn't change that just now. Try again in a minute.")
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
