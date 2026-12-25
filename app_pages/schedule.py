import copy
import datetime as dt

import pandas as pd
import streamlit as st

from backend import ics, review
from backend.sections import NO_ROOM, REAL_OFFERINGS
from backend.year import merged, year_of
from planner_app import calendar, engine, experts, paste, planb, professors, state, ui, watching, words
from planner_app.engine import TERMS

LIKES = {"later": "Later mornings", "gaps": "Fewer gaps between classes", "days": "Fewer days on campus"}
STATUS = {
    "empty": ("No classes planned", "gray", ":material/event_busy:"),
    "no_times": ("No class times yet", "orange", ":material/schedule:"),
    "complete": ("Fits!", "green", ":material/check_circle:"),
    "partial": ("Some times missing", "orange", ":material/schedule:"),
    "infeasible": ("Classes overlap", "red", ":material/error:"),
    "missing_data": ("Some times missing", "orange", ":material/schedule:"),
    "error": ("Something went wrong", "red", ":material/error:"),
    "done": ("Already done", "gray", ":material/history:"),
}

ui.begin()
top = st.container()
if not state.profile().get("ready"):
    with top:
        ui.page_head("Weekly schedule", "See when your classes meet, for every quarter of the school year.")
    ui.need_setup()
    st.stop()

profile = state.profile()
plan = state.plan()
week = state.week()
start = engine.start_term(plan, profile["summers"])


def save_week(new, success=None):
    error = engine.check_week(new)
    if not error:
        st.session_state.week = new
        state.bump()
    ui.show_message(error, success)


# ---- Which year, and what the student likes
first, last = year_of(start), year_of(profile["graduation"])
years = [t for t in TERMS if t.startswith("Fall")
         and TERMS.index(first) <= TERMS.index(t) <= max(TERMS.index(first), TERMS.index(last))]

state.bind("w_week_likes", list(week["likes"]))


def save_likes():
    new = copy.deepcopy(week)
    new["likes"] = list(st.session_state.w_week_likes)
    save_week(new)


with st.container(horizontal=True, vertical_alignment="bottom", gap="medium"):
    fall = st.selectbox("School year", years, index=years.index(first) if first in years else 0,
                        key="w_week_year", format_func=words.short_year, width=160)
    with st.popover("Busy times", icon=":material/work:", help="Work, practice or anything else you can't miss"):
        st.caption("We'll keep classes out of these times.")
        with st.form(f"busy_form_{st.session_state.revision}", border=False):  # Empty again once one is saved.
            label = st.text_input("What is it?", placeholder="Like work or soccer practice", max_chars=48)
            days = st.pills("Which days?", range(5), selection_mode="multi", format_func=lambda d: words.DAYS[d])
            a, b = st.columns(2)
            begin = a.time_input("From", value=dt.time(12, 0), step=900, format="12h")
            end = b.time_input("To", value=dt.time(13, 0), step=900, format="12h")
            wrong = st.container()  # Above the button: below it is off the bottom of a phone's screen.
            if st.form_submit_button("Add busy time", icon=":material/add:"):
                new = copy.deepcopy(week)
                start_min, end_min = begin.hour * 60 + begin.minute, end.hour * 60 + end.minute
                problem = "Give it a name, pick days, and make sure it ends after it starts." \
                    if not label.strip() or not days or end_min <= start_min else None
                if not problem:
                    new["blocked"].append(dict(label=label.strip(), days=sorted(days), start=start_min, end=end_min))
                    problem = engine.check_week(new)
                if problem:
                    wrong.error(problem, icon=":material/error:")
                else:
                    save_week(new, "Added a busy time.")
                    st.rerun()
        for index, block in enumerate(week["blocked"]):
            with st.container(horizontal=True, vertical_alignment="center"):
                st.markdown(f"**{block['label']}**  \n{words.days_text(block['days'])} · "
                            f"{words.minutes_text(block['start'])}–{words.minutes_text(block['end'])}",
                            width="stretch")
                if st.button("Remove", key=f"busy_remove_{index}", type="tertiary", icon=":material/delete:"):
                    new = copy.deepcopy(week)
                    new["blocked"].pop(index)
                    save_week(new, "Removed.")
                    st.rerun()
st.pills("I like", list(LIKES), selection_mode="multi", format_func=LIKES.get, key="w_week_likes",
         on_change=save_likes, help="We'll show schedules with these first.")
summer = profile["summers"] or bool(plan["quarters"].get(f"Summer {int(fall.split()[1]) + 1}"))

with st.spinner("Finding schedules that fit..."):
    result = engine.year_schedule(plan["quarters"], week, fall, summer)

# ---- Pick a quarter. Each one says how it went in its label.
rows = {row["term"]: row for row in result["terms"]}
taken = {}
for item in plan["history"]:
    if item.get("term"):
        taken.setdefault(item["term"], []).append(item["course"])


def is_done(term):
    """A quarter before the first one we plan has already happened."""
    return TERMS.index(term) < TERMS.index(start)


def status_of(term):
    row = rows[term]
    if is_done(term):
        return "done"
    if row["status"] == "complete" and row["untimed"]:
        return "partial"  # The classes we know fit, but some have no times yet.
    return row["status"] if row["status"] in STATUS else "error"


terms = list(rows)
default = next((t for t in terms if rows[t]["courses"] and TERMS.index(t) >= TERMS.index(start)),
               next((t for t in terms if rows[t]["courses"]), start if start in terms else terms[0]))
term = st.segmented_control(
    "Quarter", terms, default=default, required=True, key=f"w_week_term_{fall}",
    format_func=lambda t: f"{STATUS[status_of(t)][2]} {t}",
    help="The icon says how each quarter looks: fits, times missing, overlaps or already done.")
row = rows[term]
label, _, _ = STATUS[status_of(term)]


def head(line):
    with top:
        ui.page_head("Weekly schedule", line)


if is_done(term):
    names = taken.get(term, [])
    head(f"**{term}** is over. " + (f"You took {', '.join(names)}." if names else
                                     "You didn't list any classes for it."))
    st.page_link("app_pages/grades.py", label="See your grades", icon=":material/arrow_forward:")
    st.stop()

if not row["courses"]:
    head(f"Nothing is planned for **{term}**.")
    st.page_link("app_pages/plan.py", label="Add classes on your graduation plan", icon=":material/arrow_forward:")
    watching.card(term, [], [], merged(term, REAL_OFFERINGS, week["custom"]), week["blocked"])
    st.stop()

for message in row["messages"]:
    st.caption(message)

def rmp_text(name, code):
    """Markdown for an instructor's one RateMyProfessors link: a checked profile or a UC Davis search."""
    link = engine.rmp_link(name, code)
    return f"[{link['label']} ↗]({link['url']})" if link["url"] else ""


def review_card(reviews, unplaced, untimed):
    """Review blocks: on or off, how long, and where for each class (backend/review.py)."""
    settings = state.review_settings()
    with st.container(border=True, key="card_review"):
        state.bind("w_review_on", settings["on"])
        st.toggle("**Review blocks**: a short recall session the day after each lecture", key="w_review_on",
                  on_change=lambda: state.set_review(on=st.session_state.w_review_on))
        why = ("Recalling what you learned, then checking, and spreading it over days were the two study methods "
               f"rated most useful in a review of ten ([Dunlosky et al., 2013]({review.DUNLOSKY})). Spaced sessions "
               f"beat one long one ([Cepeda et al., 2006]({review.CEPEDA})).")
        if not settings["on"]:
            st.caption(why)
            return
        st.markdown(f"**In each block:** {review.WHAT}")
        state.bind("w_review_minutes", settings["minutes"])
        st.segmented_control("Minutes each", list(review.LENGTHS), key="w_review_minutes", required=True,
                             format_func=lambda m: f"{m} min",
                             on_change=lambda: state.set_review(minutes=st.session_state.w_review_minutes))
        by_class = {}
        for r in reviews:
            by_class.setdefault(r["course"], []).append(r)
        for code, rows in by_class.items():
            left, right = st.columns([3, 2], vertical_alignment="center", gap="small")
            left.markdown(f"**{code}** · " + ", ".join(f"{words.DAYS[r['day']]} {words.minutes_text(r['start'])}"
                                                       for r in rows))
            key = f"w_review_where_{code}"
            state.bind(key, settings["where"].get(code, ""))
            right.text_input(f"Where for {code}?", key=key, label_visibility="collapsed", max_chars=40,
                             placeholder="Where? Like Shields Library",
                             on_change=lambda code=code, key=key: state.set_review(where={code: st.session_state[key]}))
        for code, day in unplaced:
            st.markdown(f":orange[:material/schedule:] No free {settings['minutes']} minutes on "
                        f"{words.DAY_NAMES[day]} for **{code}**, between 8am and 9pm.")
        if untimed:
            st.caption(f"Add times for {words.join_and(untimed)} below to give them review blocks too.")
        st.caption("We put each block the day after a lecture (Friday's later that Friday, so weekends stay free): "
                   "in a gap between your classes, else right after your last class, else at the lecture's usual "
                   "time. Those rules are this app's choice. " + why)


def calendar_file(term, bundles, number):
    """One button that saves this option as a calendar file, with the quarter dates it uses."""
    quarter = ics.dates(term)
    if not quarter:
        st.caption(f"We don't have the first and last days of {term} yet, so we can't make a calendar file.")
        return
    try:
        text = ics.build(term, bundles, title=words.course_title)
    except ValueError as error:
        st.caption(str(error))
        return
    st.download_button("Add to my calendar", text.encode("utf-8"), file_name=ics.file_name(term, number),
                       mime="text/calendar", icon=":material/event_available:", on_click="ignore",
                       help="Saves a calendar file. Open it to add these classes to Google, Apple or Outlook.")
    begins, ends = quarter["begins"], quarter["ends"]
    has_reviews = any(b.get("about") for b in bundles)
    st.caption(f"Each class{' and review block' if has_reviews else ''} repeats every week from "
               f"{begins:%a %b} {begins.day} to {ends:%a %b} {ends.day}, "
               "skipping campus holidays. On a phone, open the file and add the events. In Google Calendar on "
               "a computer, use **Settings → Import & export**. Quarter dates come from the "
               f"[registrar's calendar]({ics.SOURCE}) and need review: check them there.")


pins = week["pins"].get(term, {})


def pin_picker(code):
    custom = week["custom"].get(term, {}).get(code, [])
    bundles = custom or REAL_OFFERINGS.get(term, {}).get(code, [])
    names = sorted({b.get("instructor") for b in bundles if b.get("instructor") and b.get("instructor") != "TBA"})
    if len(names) < 2:
        return
    key = f"w_pin_{term}_{code}"
    state.bind(key, pins.get(code, "Any"))

    def save_pin(code=code, key=key):
        new = copy.deepcopy(week)
        chosen = st.session_state[key]
        term_pins = new["pins"].setdefault(term, {})
        if chosen == "Any":
            term_pins.pop(code, None)
        else:
            term_pins[code] = chosen
        new["picks"][term] = 0
        st.session_state.pop(f"w_pick_{term}", None)
        save_week(new)

    st.selectbox(f"Professor you want for {code}", ["Any", *names], key=key, on_change=save_pin)


paste.card(term, row["courses"], row["untimed"], week, save_week)

# ---- Pick a schedule and see it, with the classes pinned beside the week
if row["options"]:
    picks = week["picks"]
    count = len(row["options"])
    pick_key = f"w_pick_{term}"
    if st.session_state.get(pick_key) not in range(count):
        st.session_state[pick_key] = min(picks.get(term, 0), count - 1)

    def save_pick():
        new = copy.deepcopy(week)
        new["picks"][term] = st.session_state[pick_key]
        save_week(new)

    option = row["options"][st.session_state[pick_key] or 0]
    m = option["metrics"]
    week_line = (f"**{words.plural(m['days'], 'day')}** on campus, first class at "
                 f"**{words.minutes_text(m['earliest'])}**, "
                 + ("no gaps between classes." if not m["gaps"] else f"{m['gaps']} minutes of gaps a week."))
    if row["untimed"]:
        timed_count = len(row["courses"]) - len(row["untimed"])
        head(f"In **{term}**, the {words.plural(timed_count, 'class', 'classes')} we have times for "
             f"{'fits' if timed_count == 1 else 'fit'}: "
             f"{week_line} We don't have times for {', '.join(row['untimed'])} yet.")
    else:
        head(f"Your **{term}** classes fit: {week_line}")

    meetings, table = [], []
    for slot, bundle in enumerate(option["bundles"]):
        who = bundle.get("instructor") or "TBA"
        for meeting in bundle["meetings"]:
            when = f"{words.minutes_text(meeting['start'])}–{words.minutes_text(meeting['end'])}"
            for day in meeting["days"]:
                meetings.append(dict(course=bundle["course"], slot=slot, day=day, start=meeting["start"],
                                     end=meeting["end"], kind=meeting.get("kind", ""),
                                     room="" if meeting.get("location") == NO_ROOM else meeting.get("location", ""),
                                     when=f"{words.DAY_NAMES[day]} {when}"))
            table.append({"Class": bundle["course"], "Type": meeting.get("kind", ""),
                          "Days": words.days_text(meeting["days"]), "Time": when,
                          "Room": meeting.get("location", ""), "Section": bundle["id"], "Professor": who})
    settings = state.review_settings()
    reviews, unplaced = (review.blocks(option["bundles"], week["blocked"], minutes=settings["minutes"],
                                       where=settings["where"]) if settings["on"] else ([], []))
    for r in reviews:
        when = f"{words.minutes_text(r['start'])}–{words.minutes_text(r['end'])}"
        meetings.append(dict(course=r["course"], slot=r["slot"], day=r["day"], start=r["start"], end=r["end"],
                             kind="Review", room=r["location"], when=f"{words.DAY_NAMES[r['day']]} {when}",
                             review=True))
        table.append({"Class": r["course"], "Type": "Review", "Days": words.DAYS[r["day"]], "Time": when,
                      "Room": r["location"], "Section": "", "Professor": ""})

    side, main = st.columns([2, 5], gap="large")
    with main:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.segmented_control("Pick a schedule", list(range(count)), format_func=lambda i: f"Option {i + 1}",
                                 required=True, key=pick_key, on_change=save_pick, label_visibility="collapsed")
            st.caption(f"{words.plural(count, 'option')} that fit. The first fits what you like best.")
        calendar.week_calendar(meetings, week["blocked"], key=f"cal_{term}")
        review_card(reviews, unplaced, row["untimed"])
        with st.expander("See as a table", icon=":material/table:"):
            st.dataframe(pd.DataFrame(table), hide_index=True,
                         alt=f"Class meetings for {term}, option {st.session_state[pick_key] + 1}")
        calendar_file(term, option["bundles"] + review.as_bundles(reviews), st.session_state[pick_key] + 1)
    with side:
        st.header("Your classes", anchor=False)
        for bundle in option["bundles"]:
            code = bundle["course"]
            who = bundle.get("instructor") or "TBA"
            times = "; ".join(f"{mt.get('kind', '')} {words.days_text(mt['days'])} "
                              f"{words.minutes_text(mt['start'])}–{words.minutes_text(mt['end'])}"
                              for mt in bundle["meetings"])
            lines = [f"**{code}** {words.course_title(code)}", f":gray[Section {bundle['id']} · {times}]"]
            if bundle.get("gap"):
                lines.append(":orange[It also has a meeting with no posted weekday time, so that one isn't on your calendar.]")
            with st.container(gap="xsmall"):
                st.markdown("  \n".join(lines))
                if who != "TBA":
                    with st.container(horizontal=True, gap="xsmall", vertical_alignment="center"):
                        experts.button(who, code.split()[0], f"week_{code}")
                        st.markdown(rmp_text(who, code))
            pin_picker(code)
        if row["untimed"]:
            st.markdown(":orange[:material/schedule:] **No times yet:** " + ", ".join(row["untimed"]))
            st.caption("We don't have their times yet. Get them in three steps under **Get class times** above.")
        ui.class_search_note({term: option["bundles"]})
        if any((b.get("instructor") or "TBA") != "TBA" for b in option["bundles"]):
            st.caption("Press a professor's name to see their papers and grants from Aggie Experts.")
        st.caption("RateMyProfessors links open their site. A profile link means we checked it's the same person. "
                   "A link with a full name is a likely match for a class list that only gives an initial: check "
                   "it's them. Other links search UC Davis for the name. We don't copy ratings into this app.")
elif row["status"] == "infeasible":
    head(f"Your **{term}** classes overlap no matter which sections you pick.")
    st.error("Try removing a busy time or moving a class to another quarter.", icon=":material/error:")
    for code in row["timed"]:
        st.markdown(f"**{code}** {words.course_title(code)}")
        pin_picker(code)
elif not row["timed"]:
    head(f"We don't have class times for **{term}** yet.")
    st.info("Get them in three steps above and we'll fit them together.", icon=":material/schedule:")
else:
    head(f"**{term}**: {label}.")

# ---- Your professors, then Plan B (backups if a class is full) and the classes you're waiting to get into
chosen = row["options"][st.session_state.get(f"w_pick_{term}") or 0]["bundles"] if row["options"] else []
sections = merged(term, REAL_OFFERINGS, week["custom"])
professors.card(term, row["courses"], chosen, sections, week["blocked"], start)
backups = planb.card(plan, profile, st.session_state.meta, term, row["courses"], chosen,
                     sections, week["blocked"], engine.preferences(week["likes"]),
                     week["pins"].get(term))
watching.card(term, row["courses"], chosen, sections, week["blocked"], backups)

# ---- Typed-in class times
untimed = [c for c in row["untimed"]]
with st.expander("Add class times yourself", icon=":material/edit_calendar:"):
    if untimed:
        st.write("We don't have times for " + ", ".join(f"**{c}**" for c in untimed) + ". The quickest way is **Get class "
                 "times** near the top. Or look them up in Schedule Builder and type them here.")
    else:
        st.caption("Know a section that isn't listed? Type it here and we'll use it.")

    with st.form(f"custom_{term}", border=True):
        a, b, c = st.columns(3)
        code = a.selectbox("Class", untimed + [x for x in row["courses"] if x not in untimed])
        section = b.text_input("Section", placeholder="A01", max_chars=24)
        who = c.text_input("Professor (optional)", max_chars=80)
        meeting_rows = []
        for label, kind in (("Lecture", "Lecture"), ("Discussion or lab (optional)", "Discussion")):
            st.markdown(f"**{label}**")
            d, e, f = st.columns([2, 1, 1])
            days = d.pills("Days", range(5), selection_mode="multi", format_func=lambda x: words.DAYS[x],
                           key=f"w_custom_days_{term}_{kind}")
            begin = e.time_input("Starts", value=dt.time(10, 0) if kind == "Lecture" else dt.time(14, 10),
                                 step=300, key=f"w_custom_start_{term}_{kind}", format="12h")
            end = f.time_input("Ends", value=dt.time(10, 50) if kind == "Lecture" else dt.time(15, 0),
                               step=300, key=f"w_custom_end_{term}_{kind}", format="12h")
            if days:
                meeting_rows.append(dict(kind=kind, days=sorted(days), start=begin.hour * 60 + begin.minute,
                                         end=end.hour * 60 + end.minute))
        wrong = st.container()
        if st.form_submit_button("Add these times", type="primary", icon=":material/add:"):
            new = copy.deepcopy(week)
            if meeting_rows:
                entries = new["custom"].setdefault(term, {}).setdefault(code, [])
                entry = dict(id=section.strip() or f"Mine {len(entries) + 1}", meetings=meeting_rows)
                if who.strip():
                    entry["instructor"] = who.strip()
                entries.append(entry)
            early = next((m for m in meeting_rows if m["start"] < 6 * 60), None)
            if not meeting_rows:
                problem = "Pick at least one day for the lecture."
            elif early:  # Schedule Builder says 3:10, and the box starts on AM.
                problem = (f"The {early['kind'].lower()} starts at {words.minutes_text(early['start'])}. Did you mean "
                           f"{words.minutes_text(early['start'] + 12 * 60)}? Change AM to PM, then add it again.")
            else:
                problem = engine.check_week(new)
            if problem:
                wrong.error(problem, icon=":material/error:")
            else:
                save_week(new, f"Added times for {code}.")
                st.rerun()

    def without(code, index=None):
        """The week without one typed-in section, or without everything pasted for a class."""
        new = copy.deepcopy(week)
        kept = [e for i, e in enumerate(new["custom"][term][code]) if (i != index if index is not None else not e.get("copied"))]
        new["custom"][term][code] = kept
        if not kept:
            del new["custom"][term][code]
        if not new["custom"][term]:
            del new["custom"][term]
        return new

    for code, entries in week["custom"].get(term, {}).items():
        pasted = [e for e in entries if e.get("copied")]
        if pasted:  # One line, not one for each of dozens of sections.
            with st.container(horizontal=True, vertical_alignment="center"):
                st.markdown(f"**{code}** · {words.plural(len(pasted), 'section')}  \n:gray[Copied from Class Search {words.day_year(pasted[0]['copied'])}. "
                            "Paste again any time for newer ones.]", width="stretch")
                if st.button("Remove", key=f"pasted_remove_{term}_{code}", type="tertiary", icon=":material/delete:"):
                    save_week(without(code), "Removed.")
                    st.rerun()
        for index, entry in enumerate(entries):
            if entry.get("copied"):
                continue
            with st.container(horizontal=True, vertical_alignment="center"):
                times = "; ".join(f"{m['kind']} {words.days_text(m['days'])} {words.minutes_text(m['start'])}–"
                                  f"{words.minutes_text(m['end'])}" for m in entry["meetings"])
                st.markdown(f"**{code}** section {entry['id']}" + (f" · {entry['instructor']}" if entry.get("instructor") else "")
                            + f"  \n:gray[{times}]", width="stretch")
                if st.button("Remove", key=f"custom_remove_{term}_{code}_{index}", type="tertiary", icon=":material/delete:"):
                    save_week(without(code, index), "Removed.")
                    st.rerun()
