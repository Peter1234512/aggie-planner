"""The email with a student's schedule: every quarter they've planned, with the days and times we know.

It's the schedule and nothing else: no deadlines, no calendar dates and nothing that goes out later (account.py sends it).
"""
from __future__ import annotations

import json
from html import escape

from backend import watch, year
from backend.sections import NO_ROOM, REAL_OFFERINGS
from backend.seed import TERMS

from . import engine, words

SUBJECT = "Your course schedule"
WHY = "You got this because this email signed up for Aggie Course Planner, a student project that isn't run by UC Davis."
CHECK = ("Days and times are here for the classes we have them for. This is your plan, not your registration, so check times in "
         "Schedule Builder and confirm your plan with an advisor.")


def quarters(saved, today=None):
    """[{term, units, note, classes: [{code, title, times}]}] from a saved plan, leaving out quarters that are over."""
    planned, week = (saved.get("plan") or {}).get("quarters") or {}, saved.get("week") or {}
    today, found = today or watch.now().date(), []
    for term in TERMS:
        codes = planned.get(term)
        if not codes or engine.quarter_over(term, today):
            continue
        row = year.quarter(term, codes, REAL_OFFERINGS, week.get("custom") or {}, week.get("blocked") or [],
                           engine.preferences(week.get("likes") or []), (week.get("pins") or {}).get(term))
        options = row["options"]
        # The same option Weekly schedule shows.
        picked = options[min((week.get("picks") or {}).get(term, 0), len(options) - 1)]["bundles"] if options else []
        times = {b["course"]: _times(b) for b in picked}
        found.append(dict(term=term, units=sum(words.units(c) for c in codes),
                          note="These classes overlap, so we left out the times. Open your weekly schedule to fix it." if row["status"] == "infeasible" else "",
                          classes=[dict(code=c, title=words.course_title(c), times=times.get(c, ["No times yet"] if times else [])) for c in codes]))
    return found


def _times(bundle):
    """Lecture Mon, Wed, Fri 3:10pm–4pm, YOUNG 198."""
    lines = []
    for m in bundle["meetings"]:
        room = m.get("location")
        lines.append(f"{m.get('kind') or 'Class'} {words.days_text(m['days'])} {words.minutes_text(m['start'])}–{words.minutes_text(m['end'])}"
                     + (f", {room}" if room and room not in (NO_ROOM, "TBA") else ""))
    return lines


def write(plan, app, stop, today=None):
    """The message for a saved plan (its text), or None when there's nothing planned or it's the sample student's."""
    saved = json.loads(plan or "{}")
    rows = [] if (saved.get("profile") or {}).get("sample") else quarters(saved, today)
    if not rows:
        return None
    text, cards = [], []
    for row in rows:
        head = f"{row['term']} ({row['units']:g} units)"
        text.append("\n".join([head, *([row["note"]] if row["note"] else []),
                               *("\n".join([f"- {c['code']} {c['title']}".rstrip(), *(f"    {t}" for t in c["times"])]) for c in row["classes"])]))
        lines = "".join(
            f'<tr><td style="padding:9px 0;border-top:1px solid #dce5ef"><strong>{escape(c["code"])}</strong> {escape(c["title"])}'
            + "".join(f'<br><span style="font-size:14px;color:#586a81">{escape(t)}</span>' for t in c["times"]) + "</td></tr>" for c in row["classes"])
        cards.append(f'<h2 style="margin:24px 0 6px;font-size:17px">{escape(row["term"])} <span style="font-weight:normal;color:#586a81">{row["units"]:g} units</span></h2>'
                     + (f'<p style="margin:0 0 8px;font-size:14px;color:#586a81">{escape(row["note"])}</p>' if row["note"] else "")
                     + f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0">{lines}</table>')
    page = f"{app}/schedule"
    html = (f'<!doctype html><html lang="en"><body style="margin:0;background:#f6f8fb"><div style="max-width:560px;margin:0 auto;padding:24px 16px;'
            f'font:16px/1.5 Arial,sans-serif;color:#142b49"><div style="background:#fff;border:1px solid #dce5ef;border-radius:12px;padding:20px 24px">'
            f'<h1 style="margin:0;font-size:21px">{SUBJECT}</h1>{"".join(cards)}'
            f'<p style="margin:24px 0 16px"><a href="{escape(page)}" style="display:inline-block;background:#123664;color:#fff;padding:11px 18px;'
            f'border-radius:9px;text-decoration:none;font-weight:bold">Open your weekly schedule</a></p>'
            f'<p style="margin:0;font-size:14px;color:#586a81">{CHECK}</p></div>'
            f'<p style="font-size:13px;color:#586a81">{WHY} <a href="{escape(stop)}" style="color:#215b9c">Stop these emails</a></p></div></body></html>')
    return dict(subject=SUBJECT, html=html, headers={"List-Unsubscribe": f"<{stop}>"},
                text="\n\n".join([SUBJECT, *text, f"Open your weekly schedule: {page}", CHECK, f"--\n{WHY}\nStop these emails: {stop}"]))
