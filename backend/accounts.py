"""Accounts: one row for each email, holding that student's own plan. Kept in the same Postgres as shared ratings.

The email is the whole sign-in, with no password or code. So it keeps students' plans apart, but it doesn't keep
someone out who types another student's email. The app says so where you sign in.
Every read and write names one email, so one student's plan never lands in another's.
"""
from __future__ import annotations

import re
import secrets

LONGEST = 254  # characters in an email address
MOST_BYTES = 500_000  # the largest plan an account keeps. A full four-year plan is about 10,000.
TABLES = (
    """CREATE TABLE IF NOT EXISTS accounts (
    email TEXT PRIMARY KEY,
    plan TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL DEFAULT 0,
    share TEXT NOT NULL DEFAULT '',
    reminders BOOLEAN NOT NULL DEFAULT TRUE,
    stop_code TEXT NOT NULL UNIQUE
)""",
    # The reminder emails waiting at Resend, so a change to a due date can cancel the old one.
    """CREATE TABLE IF NOT EXISTS reminder_emails (
    email TEXT NOT NULL,
    day TEXT NOT NULL,
    said TEXT NOT NULL,
    resend_id TEXT NOT NULL,
    PRIMARY KEY (email, day)
)""")
_EMAIL = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")
_FIELDS = ("email", "plan", "version", "share", "reminders", "stop_code")


def tidy(text):
    """The email someone typed in lower case, or "" when it isn't one."""
    email = str(text or "").replace("\u2060", "").strip().lower()  # Our pages put that invisible mark after the @.
    name = email.partition("@")[0]
    dots = ".." in name or name.startswith(".") or name.endswith(".")
    return email if len(email) <= LONGEST and not dots and _EMAIL.fullmatch(email) else ""


def hint(email):
    """p•••@ucdavis.edu: enough to know your own email, for a page anyone with the link can open."""
    name, _, place = email.partition("@")
    return f"{name[:1]}•••@{place}"


def set_up(con):
    for table in TABLES:
        con.execute(table)
    con.commit()


# ---- One student's row

def get(con, email):
    return _row(con.execute(f"SELECT {', '.join(_FIELDS)} FROM accounts WHERE email = %s", (email,)).fetchone())


def by_stop_code(con, code):
    return _row(con.execute(f"SELECT {', '.join(_FIELDS)} FROM accounts WHERE stop_code = %s", (code,)).fetchone())


def _row(found):
    return dict(zip(_FIELDS, found), reminders=bool(found[4])) if found else None


def sign_in(con, email):
    """(the account, whether it's new)."""
    made = con.execute("INSERT INTO accounts (email, stop_code) VALUES (%s, %s) ON CONFLICT (email) DO NOTHING",
                       (email, secrets.token_urlsafe(16))).rowcount == 1
    con.commit()
    return get(con, email), made


def save(con, email, version, plan, share):
    """The new version, or None when the plan was changed somewhere else since `version` (or the account is gone)."""
    done = con.execute("UPDATE accounts SET plan = %s, share = %s, version = version + 1 WHERE email = %s AND version = %s",
                       (plan, share, email, version)).rowcount == 1
    con.commit()
    return version + 1 if done else None


def set_reminders(con, email, on):
    con.execute("UPDATE accounts SET reminders = %s WHERE email = %s", (bool(on), email))
    con.commit()


def delete(con, email):
    con.execute("DELETE FROM reminder_emails WHERE email = %s", (email,))
    con.execute("DELETE FROM accounts WHERE email = %s", (email,))
    con.commit()


# ---- The reminder emails already waiting at Resend

def waiting(con, email):
    """{day: (what it says, Resend's ID)}. What it says is "" once that email is canceled."""
    rows = con.execute("SELECT day, said, resend_id FROM reminder_emails WHERE email = %s", (email,)).fetchall()
    return {day: (said, sent) for day, said, sent in rows}


def note_waiting(con, email, day, said, resend_id):
    con.execute("INSERT INTO reminder_emails (email, day, said, resend_id) VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (email, day) DO UPDATE SET said = excluded.said, resend_id = excluded.resend_id", (email, day, said, resend_id))
    con.commit()


def forget_waiting(con, email, day):
    con.execute("DELETE FROM reminder_emails WHERE email = %s AND day = %s", (email, day))
    con.commit()
