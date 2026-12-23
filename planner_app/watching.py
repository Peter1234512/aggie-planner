"""The seat watch list on Weekly schedule: classes you want a seat in, and calendar reminders to look.

The app can't see seats (docs/seat-alerts.md), so the card says so and links to the places that can.
Backups come from Plan B (backend/planb.py and planner_app/planb.py); the rules for reminder days
and their sources are in backend/watch.py.
"""
import datetime as dt

import streamlit as st

from backend import ics, watch
from backend.planb import backups, offered

from . import state, ui, words
from .engine import CATALOG
from .planb import _meeting

OTHER = "Another class"
LINKS = f"[Class Search ↗]({watch.CLASS_SEARCH}) · [Schedule Builder ↗]({watch.SCHEDULE_BUILDER})"


def _clock(minutes):
    return "noon" if minutes == 12 * 60 else words.minutes_text(minutes)


def _name(bundle):
    return f"{bundle['id']} (CRN {bundle['crn']})" if bundle.get("crn") else bundle["id"]


def _times(bundle):
    return ", ".join(_meeting(m) for m in bundle.get("meetings", []))


def _sections(item, sections):
    """[(crn, posted section or None)] for the sections you're watching."""
    known = {b.get("crn"): b for b in sections.get(item["course"], [])}
    return [(number, known.get(number)) for number in item["crns"]]


def _about(item, sections):
    """MAT 021B: A02 (CRN 39637). One line for the calendar."""
    if not item["crns"]:
        return f"{item['course']}: any section"
    return f"{item['course']}: " + ", ".join(_name(b) if b else f"CRN {n}" for n, b in _sections(item, sections))


def _lines(item, planned, chosen, sections, blocked, plan_b):
    """What to say about one watched class."""
    code, lines = item["course"], []
    mine = next((b for b in chosen if b["course"] == code), None)
    for number, bundle in _sections(item, sections):
        if not bundle:
            lines.append(f"**CRN {number}.** We don't have its times. Check that it fits your week.")
            continue
        clash = watch.clashes(code, bundle, chosen, blocked)
        fits = ("It's the section in your schedule." if mine and mine.get("crn") == number else
                f":orange[:material/warning:] It overlaps {words.join_and(clash)}." if clash else
                "It fits your week.")
        lines.append(f"**{_name(bundle)}:** {_times(bundle)}. {fits}")
    top = [b for b in backups(code, chosen, sections.get(code, []), blocked, limit=None)[0]
           if b["crn"] not in item["crns"]]
    if item["crns"]:
        if top:
            lines.append("**If it stays full, try:** " + "; ".join(_name(b) for b in top[:3]) + ".")
    else:
        fits = ([mine] if mine else []) + top
        lines.append("**Any section.**" + (" These fit your week: " + "; ".join(_name(b) for b in fits[:3])
                                           + (f" and {len(fits) - 3} more" if len(fits) > 3 else "") + "." if fits else ""))
    if plan_b:
        if plan_b["stand_ins"]:
            lines.append(f"**Or take instead:** {words.codes(plan_b['stand_ins'])}.")
        if plan_b["urgent"]:
            lines.append("**Get this one first.** Plan B says why waiting costs you.")
        elif plan_b["later"]:
            lines.append(f"**No seat at all?** Take it in {plan_b['later']}. Your plan still works.")
    elif code not in planned:
        lines.append(f"It isn't in your {item['term']} plan. If you get a seat, add it on **Graduation plan**.")
    return lines


def _add(term, planned, sections):
    """The form: a class, then the sections (or any)."""
    items = state.watching()["items"]
    with st.popover("Watch a class", icon=":material/visibility:"):
        code = st.selectbox("Which class?", [*planned, OTHER], key=f"w_watch_class_{term}") if planned else OTHER
        if code == OTHER:
            code = ui.course_picker("Find a class", f"w_watch_find_{term}")
        if not code:
            return
        if offered(CATALOG.get("available", {}), code, term) == "missing":
            st.caption(f"{code.split()[0]}'s posted {term} schedule doesn't list {code}. Check before you count on it.")
        posted = {b["crn"]: b for b in sections.get(code, []) if b.get("crn")}
        now = next((i["crns"] for i in items if (i["term"], i["course"]) == (term, code)), [])
        picked = []
        if posted:
            picked = st.multiselect("Which sections?", list(posted), default=[n for n in now if n in posted],
                                    format_func=lambda n: f"{posted[n]['id']} · {_times(posted[n])}",
                                    placeholder="Any section", max_selections=watch.MOST_SECTIONS,
                                    key=f"w_watch_sections_{term}_{code}")
        typed = st.text_input("CRN (optional)" if not posted else "Not listed? Type its CRN",
                              value=next((n for n in now if n not in posted), ""), max_chars=12,
                              placeholder="5 digits, like 12345", key=f"w_watch_crn_{term}_{code}",
                              help="Each section has its own CRN. Find it in Class Search or Schedule Builder.")
        if st.button("Watch it", type="primary", icon=":material/visibility:", key=f"w_watch_add_{term}"):
            number = watch.crn(typed)
            if typed.strip() and not number:
                st.error("A CRN has 5 digits, like 12345.", icon=":material/edit:")
                return
            error = state.watch_class(term, code, [*picked, *([number] if number else [])])
            ui.show_message(error, f"Watching {code}.")
            st.rerun()


def _remind(term, items, sections):
    """Days and times for the reminders, then the calendar file."""
    st.markdown("**Remind me to look**")
    today, last = watch.now().date(), watch.last_add_day(term)
    if last and last < today:
        st.caption(f"The last day to add a {term} class was {last:%a %b} {last.day}, so there's nothing left to "
                   f"remind you about. After that, ask the department about a late add ([catalog]({watch.ADD_SOURCE})).")
        return
    state.bind("w_watch_times", state.watching()["times"])
    st.pills("What time?", list(watch.TIMES), selection_mode="multi", format_func=lambda m: words.first_upper(_clock(m)),
             key="w_watch_times", on_change=lambda: state.set_watch_times(st.session_state.w_watch_times))
    a, b = st.columns(2)
    first_day = a.date_input("First day", value=today, min_value=today, max_value=today + dt.timedelta(days=400),
                             format="MM/DD/YYYY", key=f"w_watch_first_{term}",
                             help="Can't sign up yet? Pick the day of your pass time. Schedule Builder shows it one "
                                  f"week before Pass One starts ([catalog]({watch.HOURS_SOURCE})).")
    last_day = b.date_input("Last day", value=last or today + dt.timedelta(days=14), min_value=today,
                            max_value=today + dt.timedelta(days=400), format="MM/DD/YYYY", key=f"w_watch_last_{term}")
    rows = watch.reminders(first_day, last_day, state.watching()["times"]) if first_day and last_day else []
    if not state.watching()["times"]:
        st.caption("Pick at least one time.")
    elif not rows:
        st.caption("No reminders fit between those days. Pick a later last day.")
    else:
        each = [f"{_clock(r['minutes'])} {'on weekdays' if r['weekdays'] else 'every day'}" for r in rows]
        begins, ends = min(r["first"] for r in rows), max(r["last"] for r in rows)
        st.download_button("Add reminders to my calendar",
                           watch.calendar(term, items, rows, about=lambda i: _about(i, sections)).encode("utf-8"),
                           file_name=ics.file_name(term).replace("classes", "seat-checks"), mime="text/calendar",
                           icon=":material/notification_add:", on_click="ignore",
                           help="Saves a calendar file. Open it to add the reminders to Google, Apple or Outlook.")
        st.caption(f"{words.first_upper(words.join_and(each))}, from {begins:%a %b} {begins.day} to {ends:%a %b} "
                   f"{ends.day}: {words.plural(sum(r['count'] for r in rows), 'reminder')}. Some calendars use your "
                   "own alert setting instead of ours. Changed your list? Delete the old reminders, then add the new ones.")
    st.caption(f"You can add a class until the 10th day of instruction ([catalog]({watch.ADD_SOURCE})). "
               + (f"That's {last:%a %b} {last.day} by the [registrar's calendar]({ics.SOURCE}), which needs review. "
                  if last else f"We don't have {term}'s dates yet. ")
               + f"Weekend sign-up is 10am to 6pm ([catalog]({watch.HOURS_SOURCE})), so other times ring on weekdays only.")


def card(term, planned, chosen, sections, blocked, plan_b=()):
    """The watch list for one quarter. plan_b: what planb.card found for each planned class."""
    everything = state.watching()["items"]
    items = [i for i in everything if i["term"] == term]
    others = [i for i in everything if i["term"] != term]
    found = {f["code"]: f for f in plan_b}
    with st.container(border=True, key="card_watch"):
        st.subheader("Watch list: classes you want a seat in", anchor=False)
        st.caption("This app can't see open seats, so it won't message you. It keeps your list, and your calendar "
                   "reminds you to look.")
        for item in items:
            code = item["course"]
            left, right = st.columns([5, 1.4], vertical_alignment="top", gap="small")
            left.markdown(f"**{code}** {words.course_title(code)} · {LINKS}  \n"
                          + "\n".join(f"- {line}" for line in
                                      _lines(item, planned, chosen, sections, blocked, found.get(code))))
            if right.button("Stop watching", key=f"w_watch_stop_{term}_{code}", icon=":material/visibility_off:",
                            help=f"Take {code} off your watch list"):
                ui.show_message(state.stop_watching(term, code), f"Stopped watching {code}.")
                st.rerun()
        if not items:
            st.markdown(f"You aren't watching any {term} classes. Is one full? Add it here.")
        _add(term, planned, sections)
        if others:
            st.caption("Also watching: " + ", ".join(f"{i['course']} ({i['term']})" for i in others) + ".")
        if items:
            _remind(term, items, sections)
        st.caption(":material/info: **Join the waitlist if the class has one.** When a seat opens, UC Davis signs up "
                   "the first student in line and sends an email. This needs review: check "
                   f"[Waitlists ↗]({watch.WAITLISTS}).")
        st.caption(f":material/notifications: **Want a real alert?** [Coursicle ↗]({watch.COURSICLE}) is another company "
                   "that says it tells you when a UC Davis class opens. We haven't tested it, and it may cost money. "
                   "Never give another app your UC Davis password.")
