"""Reminder emails: what each day's email says, and keeping the ones waiting at Resend in step with the plan.

The app can't send on a schedule itself, because Streamlit Community Cloud puts it to sleep. So each time a plan
changes, Resend gets the next four weeks of emails ahead of time (it takes them up to 30 days early), and any that
no longer match are canceled. One email a day at most, and none on a day with nothing to say.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
from html import escape
from zoneinfo import ZoneInfo

from . import accounts, deadlines, ics, watch

DAYS = 28  # how far ahead emails are handed to Resend
HOUR = 8  # in Davis, when an email goes out
CALENDAR = "https://registrar.ucdavis.edu/calendar/master"
log = logging.getLogger(__name__)


# ---- What there is to say

def _day(day):
    return f"{day:%a}, {day:%b} {day.day}"


def coming(plan, today, within=DAYS):
    """What to remind the student of, by day: [{date, what, more}], from a saved plan. Today is included."""
    rows = []
    due = plan.get("due") or {}
    items = due.get("items") or []
    for item in items:
        if item.get("done"):
            continue
        when = deadlines.schedule(item, items, per_day=due.get("per_day") or 2.0, today=today)
        name = " ".join(x for x in [item.get("course", ""), item["title"]] if x)
        eve = when["due"] - dt.timedelta(days=1)
        is_due, on = ("is", "It's on") if item.get("kind") == "exam" else ("is due", "It's due")
        if when["start"] < eve and not item.get("steps_done"):
            rows.append(dict(date=when["start"], what=f"Start {name}",
                             more=f"{on} {_day(when['due'])}. Plan for about {when['hours']:g} hours."))
        rows.append(dict(date=eve, what=f"{name} {is_due} tomorrow", more=f"{on} {_day(when['due'])}."))
    seats = (plan.get("week") or {}).get("watch", {}).get("items") or []
    planned = {term for term, codes in ((plan.get("plan") or {}).get("quarters") or {}).items() if codes}
    for term in ics.terms():
        if term not in planned and not any(i["term"] == term for i in seats):
            continue
        last = watch.last_add_day(term)
        wanted = [i["course"] for i in seats if i["term"] == term]
        rows.append(dict(date=last - dt.timedelta(days=1), what=f"Tomorrow is the last day to add a {term} class",
                         more=f"That's {_day(last)}, by our copy of the calendar. Confirm it with the registrar."
                              + (f" You're still watching {', '.join(wanted)}." if wanted else ""), link=CALENDAR))
    end = today + dt.timedelta(days=within)
    return sorted((r for r in rows if today <= r["date"] <= end), key=lambda r: (r["date"], r["what"]))


# ---- The emails

def emails(row, today, app):
    """{day: (a short code for what it says, the message)} for an account, starting tomorrow."""
    plan = json.loads(row["plan"] or "{}")
    if not row["reminders"] or (plan.get("profile") or {}).get("sample"):
        return {}
    days = {}
    for item in coming(plan, today):
        if item["date"] > today:
            days.setdefault(item["date"], []).append(item)
    found = {}
    for day, items in days.items():
        message = write(items, app, f"{app}/?stop={row['stop_code']}")
        found[day.isoformat()] = (hashlib.sha256(json.dumps(message, sort_keys=True).encode()).hexdigest()[:16], message)
    return found


def write(items, app, stop):
    first, more = items[0]["what"], len(items) - 1
    subject = " ".join(first.split()) + (f" (+{more} more)" if more else "")
    why = "You get these because this email is signed in to Aggie Course Planner, a student project that isn't run by UC Davis."
    text = "\n\n".join([*(f"{i['what']}\n{i['more']}" + (f"\n{i['link']}" if i.get("link") else "") for i in items),
                        f"Open your due dates: {app}/due", f"--\n{why}\nStop these emails: {stop}"])
    cards = "".join(
        f'<tr><td style="padding:14px 0;border-bottom:1px solid #dce5ef"><strong style="font-size:17px">{escape(i["what"])}</strong><br>'
        f'<span style="color:#586a81">{escape(i["more"])}</span>'
        + (f'<br><a href="{escape(i["link"])}" style="color:#215b9c">See the calendar</a>' if i.get("link") else "") + "</td></tr>" for i in items)
    html = (f'<!doctype html><html lang="en"><body style="margin:0;background:#f6f8fb"><div style="max-width:560px;margin:0 auto;padding:24px 16px;'
            f'font:16px/1.5 Arial,sans-serif;color:#142b49"><div style="background:#fff;border:1px solid #dce5ef;border-radius:12px;padding:20px 24px">'
            f'<h1 style="margin:0 0 6px;font-size:20px">Your reminders for today</h1><table role="presentation" width="100%" cellspacing="0">{cards}</table>'
            f'<p style="margin:20px 0 4px"><a href="{escape(app)}/due" style="display:inline-block;background:#123664;color:#fff;padding:11px 18px;'
            f'border-radius:9px;text-decoration:none;font-weight:bold">Open your due dates</a></p></div>'
            f'<p style="font-size:13px;color:#586a81">{escape(why)} <a href="{escape(stop)}" style="color:#215b9c">Stop these emails</a></p></div></body></html>')
    return dict(subject=subject[:200], text=text, html=html, headers={"List-Unsubscribe": f"<{stop}>"})


def _at(day):
    """8 in the morning in Davis on that day."""
    return dt.datetime.combine(dt.date.fromisoformat(day), dt.time(HOUR), ZoneInfo(ics.TZID))


# ---- Keeping Resend in step

def refresh(con, email, mail, app, today=None):
    """Cancel waiting emails that no longer match the plan and schedule the missing ones, soonest first.

    Each step is written down before the next, so stopping halfway (a full quota, a lost connection) loses nothing:
    the next refresh carries on from there.
    """
    today = today or watch.now().date()
    row = accounts.get(con, email)
    have = accounts.waiting(con, email)
    con.commit()  # Don't hold a transaction open while Resend answers.
    want = emails(row, today, app) if row else {}
    for day, (said, resend_id) in sorted(have.items()):
        if day <= today.isoformat():
            accounts.forget_waiting(con, email, day)  # It went out.
        elif said and (day not in want or want[day][0] != said):
            mail.cancel(resend_id)
            accounts.note_waiting(con, email, day, "", resend_id)
            have[day] = ("", resend_id)
    for day in sorted(want):
        said, message = want[day]
        was, old = have.get(day, ("", "new"))
        if was != said:
            # For a day, Resend answers a repeated key with the first email it made, even a canceled one. So the key
            # names the email this one replaces: a retry can't send twice, and turning reminders back on works.
            once = f"reminder/{row['stop_code']}/{day}/{said}/{old}"
            accounts.note_waiting(con, email, day, said, mail.schedule(email, message, _at(day), once))
