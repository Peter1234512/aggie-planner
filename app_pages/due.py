"""Due dates: enter each one once, then see when to start and the steps on the way.

The start dates and hours come from backend/deadlines.py. After two finished pieces of
the same kind, new guesses are corrected by how long the student's own work really took.
"""
import datetime as dt

import streamlit as st

from backend import deadlines, ics
from planner_app import engine, state, ui, weekly, words

ui.begin()
due = state.due()
items = due["items"]
per_day = due["per_day"]
today = dt.date.today()
KINDS = deadlines.KINDS


def when(day):
    return words.date_text(day, today)


def name(item):
    return " ".join(x for x in [item.get("course", ""), item["title"]] if x)


def plan_for(item):
    return deadlines.schedule(item, items, per_day=per_day, today=today)


open_items = sorted((i for i in items if not i.get("done")), key=lambda i: (i["due"], i["title"]))
ahead = [i for i in open_items if deadlines.parse_date(i["due"]) >= today]
missed = [i for i in open_items if deadlines.parse_date(i["due"]) < today]
finished = [i for i in items if i.get("done")]
coming = deadlines.upcoming(items, per_day=per_day, today=today)

# ---- The answer first: what to do next.
if not items:
    line = ("Put each due date from your syllabi here once. We'll tell you when to start, "
            "and split big work into steps.")
elif coming:
    first = coming[0]
    late = sum(1 for r in coming if r["late"])
    action = f"**{name(first['item'])}** is due {when(first['date'])}" if first["step"] is None else \
        f"{first['what'].split(',')[0].lower()} for **{name(first['item'])}** {when(first['date'])}"
    line = f"**Next:** {action}." + (f" You're behind on {words.plural(late, 'step')}." if late else "")
elif ahead:
    line = f"Nothing in the next week. Next due: **{name(ahead[0])}** on {when(deadlines.parse_date(ahead[0]['due']))}."
else:
    line = "Nothing coming up. Add your next due dates when you get a syllabus."
def reset_button():
    if st.button("Weekly reset", icon=":material/restart_alt:", key="w_due_reset"):
        weekly.dialog()


ui.page_head("Due dates", line, tools=reset_button)


def save_step(item_id, index, key):
    state.set_due_step(item_id, index, st.session_state[key])


def step_box(item, step, label, where):
    plan = (item.get("plans") or {}).get(str(step["index"]))
    label += f" · :blue[{plan}]" if plan else ""
    key = f"w_step_{where}_{item['id']}_{step['index']}"
    state.bind(key, step["done"])
    st.checkbox(label, key=key, on_change=save_step, args=(item["id"], step["index"], key))


left, right = st.columns([2, 3], gap="large")

# ---- This week: the steps to do now, as a checklist with one heading per day.
with left:
    if coming:
        st.header("This week", anchor=False)
        with st.container(border=True, key="card_week", gap="small"):
            day = None
            for row in coming:
                item = row["item"]
                if row["date"] != day:
                    day = row["date"]
                    late = " :red[· late]" if row["late"] else ""
                    st.markdown(f"**{words.first_upper(when(day))}**{late}")
                if row["step"] is None:
                    st.markdown(f":material/flag: **{name(item)}** is due")
                    continue
                step = plan_for(item)["steps"][row["step"]]
                step_box(item, step, f"{row['what']} · **{name(item)}**", "week")
        st.space("small")

# ---- Add a due date.
with left:
    st.header("Add a due date", anchor=False)
    profile = state.profile()
    term = engine.start_term(state.plan(), profile.get("summers", False)) if profile.get("ready") else None
    classes = state.plan()["quarters"].get(term, []) if term else []
    with st.form("w_due_add", clear_on_submit=True):
        course = st.selectbox("Class", classes, index=None, accept_new_options=True,
                              placeholder="Pick or type a class, like STA 35A",
                              help=f"Your {term} classes are listed. You can type any other." if term else None)
        title = st.text_input("What's due?", max_chars=80, placeholder="Midterm 1, Essay 2, Problem set 3")
        kind = st.segmented_control("What kind?", list(KINDS), default="homework", required=True,
                                    format_func=lambda k: KINDS[k]["label"])
        due_on = st.date_input("Due date", value=today + dt.timedelta(days=7), min_value=today,
                               max_value=today + dt.timedelta(days=400), format="MM/DD/YYYY")
        hours = st.number_input("Your guess: hours of work", min_value=0.5, max_value=200.0, step=0.5, value=None,
                                placeholder="Leave empty for a typical amount",
                                help="After you finish two of the same kind, we correct new guesses "
                                     "with how long yours really took.")
        wrong = st.container()  # Above the button: below it can be off the bottom of a phone's screen.
        if st.form_submit_button("Add", type="primary", icon=":material/add:"):
            if not (title or "").strip():
                wrong.error("Give it a name, like Midterm 1.", icon=":material/edit:")
            else:
                code = (engine.COURSE_INDEX.lookup(course) or course) if course else ""
                error = state.add_due(code, title, kind or "other", due_on, hours)
                if error:
                    wrong.error(error, icon=":material/error:")
                else:
                    ui.show_message(None, f"Added {title.strip()}.")
                    st.rerun()

    def save_per_day():
        state.set_per_day(st.session_state.w_due_per_day)

    state.bind("w_due_per_day", per_day)
    st.slider("Hours a day you can give one assignment", min_value=1.0, max_value=6.0, step=0.5,
              key="w_due_per_day", on_change=save_per_day, format="%.1f",
              help="Start dates are worked out backward from this.")
    st.caption("Why start dates? Most people guess too low on how long work takes. Basing the guess on "
               f"how long your own past work took fixes much of that ([Buehler et al., 1994]({deadlines.BUEHLER})). "
               "For exams, short practice tests spread over several days beat rereading "
               f"([Dunlosky et al., 2013]({deadlines.DUNLOSKY})).")


def finish_box(item):
    with st.popover("Finished", icon=":material/check:"):
        key = f"w_actual_{item['id']}"
        actual = st.number_input("How many hours did it really take?", min_value=0.5, max_value=200.0, step=0.5,
                                 value=None, key=key, placeholder="Your best guess",
                                 help="This is how the planner learns. Skip it if you don't know.")
        if st.button("Save", type="primary", key=f"w_finish_{item['id']}"):
            error = state.finish_due(item["id"], actual)
            if error:
                st.error(error)
            else:
                ui.show_message(None, f"Nice work on {item['title']}.")
                st.rerun()


def remove_box(item):
    with st.popover("Remove", icon=":material/delete:"):
        st.markdown(f"Remove **{name(item)}** and its steps?")
        if st.button("Remove it", type="primary", key=f"w_remove_{item['id']}"):
            state.remove_due(item["id"])
            st.rerun()


def item_card(item):
    plan = plan_for(item)
    kind = KINDS[item["kind"]]
    with st.container(border=True, key=f"card_due_{item['id']}"):
        days = plan["days_left"]
        st.markdown(f"**{name(item)}** · {kind['label']}  \n"
                    f":gray[Due {when(plan['due'])}" + (f", in {words.plural(days, 'day')}" if days > 1 else "") + "]")
        sentence = (f"Start by **{when(plan['start'])}**. Plan for **{words.hours_text(plan['hours'])}**, "
                    f"about {per_day:g} a day.")
        if plan["ratio"] != 1:
            which = f"your {kind['plural']}" if plan["scope"] == "kind" else "your finished work"
            sentence += (f" You guessed {plan['guess']:g}; {which} took about {plan['ratio']:.1f}× "
                         f"your guesses ({words.plural(plan['based_on'], 'finished piece')}).")
        st.markdown(sentence)
        if plan["behind"] and plan["per_day_now"]:
            st.markdown(f":orange[:material/schedule: You're behind:] about **{plan['per_day_now']:g} hours a day** "
                        "from now on gets it done.")
        for step in plan["steps"]:
            step_box(item, step, f"{words.first_upper(when(step['date']))} · {step['what']}", "card")
        with st.container(horizontal=True, gap="small"):
            finish_box(item)
            remove_box(item)


# ---- Coming up: one card per due date, with its steps.
with right:
    st.header("Coming up", anchor=False)
    if not ahead:
        st.caption("Nothing yet. Fill in **Add a due date** to start.")
    for item in ahead:
        item_card(item)
    if ahead:
        entries = deadlines.calendar_entries(items, per_day=per_day, today=today)
        if entries:
            st.download_button("Add steps to my calendar", ics.build_days(entries).encode("utf-8"),
                               file_name="due-dates-and-steps.ics", mime="text/calendar",
                               icon=":material/event_available:", on_click="ignore",
                               help="All-day reminders for each step and due date.")
    if missed:
        with st.expander(f"Past due and not marked finished ({len(missed)})", icon=":material/history:"):
            for item in missed:
                st.markdown(f"**{name(item)}** was due {when(deadlines.parse_date(item['due']))}.")
                with st.container(horizontal=True, gap="small"):
                    finish_box(item)
                    remove_box(item)
    if finished:
        with st.expander(f"Finished: what we learned ({len(finished)})", icon=":material/insights:"):
            lines = []
            for kind_key, kind in KINDS.items():
                ratio, count, scope = deadlines.correction(kind_key, items)
                if scope == "kind":
                    lines.append(f"Your {kind['plural']} took about **{ratio:.1f}×** your guesses "
                                 f"({words.plural(count, 'finished piece')}).")
            st.markdown("  \n".join(lines) if lines else
                        "Finish two of the same kind and tell us the hours, and we'll start correcting your guesses.")
            for item in sorted(finished, key=lambda i: i["due"], reverse=True):
                took = f"took {words.hours_text(item['actual'])}" if item.get("actual") else "hours not given"
                with st.container(horizontal=True, vertical_alignment="center"):
                    st.markdown(f"**{name(item)}** · guessed {words.hours_text(item['hours'])}, {took}",
                                width="stretch")
                    if st.button("Not finished", key=f"w_reopen_{item['id']}", type="tertiary"):
                        state.reopen_due(item["id"])
                        st.rerun()
