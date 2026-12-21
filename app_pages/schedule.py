import copy
import datetime as dt

import pandas as pd
import streamlit as st

from backend.sections import REAL_OFFERINGS
from backend.year import year_of
from planner_app import calendar, engine, state, ui, words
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

ui.flash()
st.title("Weekly schedule", anchor=False)
st.caption("See when your classes meet, for every quarter of the school year.")
if ui.need_setup():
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
fall = st.segmented_control("School year", years, default=first, required=True, key="w_week_year",
                            format_func=words.short_year)
summer = profile["summers"] or bool(plan["quarters"].get(f"Summer {int(fall.split()[1]) + 1}"))

state.bind("w_week_likes", list(week["likes"]))


def save_likes():
    new = copy.deepcopy(week)
    new["likes"] = list(st.session_state.w_week_likes)
    save_week(new)


with st.container(horizontal=True, vertical_alignment="bottom"):
    st.pills("I like", list(LIKES), selection_mode="multi", format_func=LIKES.get, key="w_week_likes",
             on_change=save_likes, help="We'll show schedules with these first.")
    with st.popover("Busy times", icon=":material/work:", help="Work, practice or anything else you can't miss"):
        st.caption("We'll keep classes out of these times.")
        with st.form("busy_form", border=False):
            label = st.text_input("What is it?", placeholder="Like work or soccer practice", max_chars=48)
            days = st.pills("Which days?", range(5), selection_mode="multi", format_func=lambda d: words.DAYS[d])
            a, b = st.columns(2)
            begin = a.time_input("From", value=dt.time(12, 0), step=900)
            end = b.time_input("To", value=dt.time(13, 0), step=900)
            if st.form_submit_button("Add busy time", icon=":material/add:"):
                new = copy.deepcopy(week)
                start_min, end_min = begin.hour * 60 + begin.minute, end.hour * 60 + end.minute
                if not label.strip() or not days or end_min <= start_min:
                    ui.show_message("Give it a name, pick days, and make sure it ends after it starts.")
                else:
                    new["blocked"].append(dict(label=label.strip(), days=sorted(days), start=start_min, end=end_min))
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

with st.spinner("Finding schedules that fit..."):
    result = engine.year_schedule(plan["quarters"], week, fall, summer)

# ---- The year at a glance
rows = {row["term"]: row for row in result["terms"]}
taken = {}
for item in plan["history"]:
    if item.get("term"):
        taken.setdefault(item["term"], []).append(item["course"])


def is_done(term):
    """A quarter before the first one we plan has already happened."""
    return TERMS.index(term) < TERMS.index(start)


with st.container(horizontal=True):
    for row in result["terms"]:
        done = is_done(row["term"])
        status = row["status"]
        if status == "complete" and row["untimed"]:
            status = "partial"  # The classes we know fit, but some have no times yet.
        label, color, icon = STATUS["done"] if done else STATUS.get(status, STATUS["error"])
        count = len(taken.get(row["term"], [])) if done else len(row["courses"])
        with st.container(border=True):
            st.markdown(f"{words.SEASON_ICONS[row['term'].split()[0]]} **{row['term']}**")
            st.badge(label, color=color, icon=icon)
            st.caption(words.plural(count, "class", "classes") + (" taken" if done else ""))

terms = list(rows)
default = next((t for t in terms if rows[t]["courses"] and TERMS.index(t) >= TERMS.index(start)),
               next((t for t in terms if rows[t]["courses"]), terms[0]))
term = st.segmented_control("Quarter", terms, default=default, required=True, key=f"w_week_term_{fall}")
row = rows[term]
st.header(term, anchor=False)

if is_done(term):
    names = taken.get(term, [])
    st.caption("This quarter is over. " + (f"You took {', '.join(names)}." if names else
                                            "You didn't list any classes for it."))
    st.page_link("app_pages/grades.py", label="See your grades", icon=":material/arrow_forward:")
    st.stop()

if not row["courses"]:
    st.caption("No classes planned this quarter.")
    st.page_link("app_pages/plan.py", label="Add classes on your graduation plan", icon=":material/arrow_forward:")
    st.stop()

for message in row["messages"]:
    st.caption(message)

# ---- Pick a schedule and see it
ratings = engine.ratings([n for n in result["professors"]])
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

    choice = st.segmented_control("Pick a schedule", list(range(count)), format_func=lambda i: f"Option {i + 1}",
                                  required=True, key=pick_key, on_change=save_pick)
    option = row["options"][choice or 0]
    m = option["metrics"]
    st.caption(f"{words.plural(m['days'], 'day')} on campus · first class at {words.minutes_text(m['earliest'])} · "
               f"{m['gaps']} minutes of gaps a week")

    meetings, table = [], []
    for slot, bundle in enumerate(option["bundles"]):
        who = bundle.get("instructor") or "TBA"
        for meeting in bundle["meetings"]:
            when = f"{words.minutes_text(meeting['start'])}–{words.minutes_text(meeting['end'])}"
            for day in meeting["days"]:
                meetings.append(dict(course=bundle["course"], slot=slot, day=day, start=meeting["start"],
                                     end=meeting["end"], kind=meeting.get("kind", ""),
                                     room=meeting.get("location", ""), when=f"{words.DAY_NAMES[day]} {when}"))
            table.append({"Class": bundle["course"], "Type": meeting.get("kind", ""),
                          "Days": words.days_text(meeting["days"]), "Time": when,
                          "Room": meeting.get("location", ""), "Section": bundle["id"], "Professor": who})
    calendar.week_calendar(meetings, week["blocked"], key=f"cal_{term}",
                           dark=st.context.theme.type == "dark")
    if row["untimed"]:
        st.caption(f"Not on the calendar yet: {', '.join(row['untimed'])}. We don't have their times. "
                   "You can add them under **Add class times yourself** below.")
    st.dataframe(pd.DataFrame(table), hide_index=True, alt=f"Class meetings for {term}, option {choice + 1}")
elif row["status"] == "infeasible":
    st.error("These classes overlap no matter which sections you pick. Try removing a busy time or "
             "moving a class to another quarter.", icon=":material/error:")
elif not row["timed"]:
    st.info("We don't have class times for this quarter yet. Copy them from Schedule Builder below "
            "and we'll fit them together.", icon=":material/schedule:")

# ---- Professors
timed = row["timed"]
st.header("Professors", anchor=False)
st.caption("Ratings come from Rate My Professors. We only show a rating when the name is an exact match at UC Davis.")


def rating_line(name):
    r = ratings.get(name)
    if not r:
        return "No rating"
    if r["status"] == "found" and r["rating"] is not None:
        parts = [f"★ {r['rating']:.1f} of 5", words.plural(r["count"], "rating")]
        if r["difficulty"] is not None:
            parts.append(f"difficulty {r['difficulty']:.1f} of 5")
        if r["again"] is not None:
            parts.append(f"{r['again']}% would take again")
        return " · ".join(parts) + f" · [See reviews]({r['url']})"
    if r["status"] == "found":
        return f"No ratings yet · [See profile]({r['url']})"
    return f"{r['note']} [Search Rate My Professors]({r['url']})"


pins = week["pins"].get(term, {})
for code in timed:
    custom = week["custom"].get(term, {}).get(code, [])
    bundles = custom or REAL_OFFERINGS.get(term, {}).get(code, [])
    names = sorted({b.get("instructor") for b in bundles if b.get("instructor") and b.get("instructor") != "TBA"})
    if not names:
        continue
    with st.container(border=True):
        st.markdown(f"**{code}** {words.course_title(code)}")
        for name in names:
            st.markdown(f"{name}: {rating_line(name)}")
        if len(names) > 1:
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

# ---- Typed-in class times
st.header("Add class times yourself", anchor=False)
untimed = [c for c in row["untimed"]]
if untimed:
    st.write("We don't have times for " + ", ".join(f"**{c}**" for c in untimed) + ". Look them up in "
             "Schedule Builder, then type them here.")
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
                             step=300, key=f"w_custom_start_{term}_{kind}")
        end = f.time_input("Ends", value=dt.time(10, 50) if kind == "Lecture" else dt.time(15, 0),
                           step=300, key=f"w_custom_end_{term}_{kind}")
        if days:
            meeting_rows.append(dict(kind=kind, days=sorted(days), start=begin.hour * 60 + begin.minute,
                                     end=end.hour * 60 + end.minute))
    if st.form_submit_button("Add these times", type="primary", icon=":material/add:"):
        if not meeting_rows:
            ui.show_message("Pick at least one day for the lecture.")
        else:
            new = copy.deepcopy(week)
            entries = new["custom"].setdefault(term, {}).setdefault(code, [])
            entry = dict(id=section.strip() or f"Mine {len(entries) + 1}", meetings=meeting_rows)
            if who.strip():
                entry["instructor"] = who.strip()
            entries.append(entry)
            save_week(new, f"Added times for {code}.")
        st.rerun()

for code, entries in week["custom"].get(term, {}).items():
    for index, entry in enumerate(entries):
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            times = "; ".join(f"{m['kind']} {words.days_text(m['days'])} {words.minutes_text(m['start'])}–"
                              f"{words.minutes_text(m['end'])}" for m in entry["meetings"])
            st.markdown(f"**{code}** section {entry['id']}" + (f" · {entry['instructor']}" if entry.get("instructor") else "")
                        + f"  \n:gray[{times}]", width="stretch")
            if st.button("Remove", key=f"custom_remove_{term}_{code}_{index}", type="tertiary", icon=":material/delete:"):
                new = copy.deepcopy(week)
                new["custom"][term][code].pop(index)
                if not new["custom"][term][code]:
                    del new["custom"][term][code]
                if not new["custom"][term]:
                    del new["custom"][term]
                save_week(new, "Removed.")
                st.rerun()
