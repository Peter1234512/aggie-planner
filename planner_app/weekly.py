"""The weekly reset: a card on Home and a short dialog (logic in backend/reset.py)."""
import datetime as dt

import streamlit as st

from backend import deadlines, reset

from . import engine, state, words


def _name(item):
    return " ".join(x for x in [item.get("course", ""), item["title"]] if x)


def _day(day, today):
    return words.first_upper(words.date_text(day, today))


def facts(today=None):
    today = today or dt.date.today()
    due = state.due()
    return {"today": today, "due": due,
            "review": reset.review(due["items"], per_day=due["per_day"], today=today),
            "grades": reset.grades_to_enter(state.plan(), lambda term: engine.quarter_over(term, today))}


def _save_plan(item_id, index, key):
    state.set_step_plan(item_id, index, st.session_state[key])


# Closing it any way (✕, Esc, clicking outside) redraws the page, so saved plans and finished work show up.
@st.dialog("Your weekly reset", width="large", on_dismiss="rerun")
def dialog():
    f = facts()
    today, r = f["today"], f["review"]
    st.caption("Three short parts, about 10 minutes. Do it on the same day each week.")

    st.markdown("**1. Look back**")
    if r["past_steps"]:
        st.markdown(f"In the last 7 days you checked off **{r['done_steps']} of "
                    f"{words.plural(r['past_steps'], 'step')}**.")
    else:
        st.markdown("No steps were planned for the last 7 days.")
    for item in r["left_over"]:
        with st.container(border=True, key=f"card_left_{item['id']}"):
            st.markdown(f"**{_name(item)}** was due {words.date_text(deadlines.parse_date(item['due']), today)}. "
                        "Did you finish it? Your hours help the next guess.")
            with st.container(horizontal=True, vertical_alignment="bottom", gap="small"):
                hours = st.number_input("Hours it really took", min_value=0.5, max_value=200.0, step=0.5,
                                        value=None, key=f"w_reset_hours_{item['id']}", placeholder="Your best guess",
                                        width=220)
                if st.button("Finished", icon=":material/check:", key=f"w_reset_done_{item['id']}"):
                    error = state.finish_due(item["id"], hours)
                    if error:
                        st.error(error)
                    else:
                        st.rerun(scope="fragment")
    for row in f["grades"]:
        codes = row["taking"] + row["planned"]
        st.markdown(f":material/school: **{row['term']} is over.** Add your grades for "
                    f"{words.join_and(codes)}, so your GPA and plan stay right.")
        if st.button(f"Add {row['term']} grades", key=f"w_reset_grades_{row['term']}", icon=":material/grade:"):
            st.switch_page("app_pages/grades.py")

    st.markdown("**2. Look ahead**")
    if r["due_soon"]:
        st.markdown("Due in the next 7 days:  \n" + "  \n".join(
            f"{_day(deadlines.parse_date(i['due']), today)} · **{_name(i)}**" for i in r["due_soon"]))
    else:
        st.markdown("Nothing is due in the next 7 days.")
    if r["busiest"]:
        day, count = r["busiest"]
        st.markdown(f"Busiest day: **{_day(day, today)}**, with {words.plural(count, 'step')}. "
                    "If that's too much, do one a day early.")
    if not f["due"]["items"]:
        st.page_link("app_pages/due.py", label="Add your due dates first", icon=":material/event_upcoming:")

    if r["coming"]:
        st.markdown("**3. Pick when and where**")
        st.caption("Write the time and place for each step, like *2pm, Shields Library*. Deciding exactly when "
                   "and where you'll do something makes you much more likely to do it "
                   f"([Gollwitzer & Sheeran, 2006]({reset.GOLLWITZER})).")
        for row in r["coming"][:10]:
            item, step = row["item"], row["step"]
            key = f"w_reset_plan_{item['id']}_{step['index']}"
            state.bind(key, row["plan"])
            label = f"{_day(step['date'], today)} · {step['what']} · **{_name(item)}**"
            left, right = st.columns([3, 2], vertical_alignment="center", gap="small")
            left.markdown(label)
            right.text_input(label, key=key, label_visibility="collapsed", max_chars=reset.PLAN_CHARS,
                             placeholder="When and where?", on_change=_save_plan,
                             args=(item["id"], step["index"], key))
        if len(r["coming"]) > 10:
            st.caption(f"Plus {words.plural(len(r['coming']) - 10, 'more step')} later in the week, on Due dates.")

    st.space("small")
    if st.button("Done for this week", type="primary", icon=":material/check_circle:", key="w_reset_finish"):
        state.finish_reset(today)
        st.session_state.flash_ok = (f"Weekly reset done. Next one: "
                                     f"{words.date_text(reset.next_one(today.isoformat()), today)}.")
        st.rerun()


def card():
    """The weekly reset on Home. Draws nothing for a student with no due dates and no grades to enter."""
    f = facts()
    today, r, due = f["today"], f["review"], f["due"]
    if not due["items"] and not f["grades"]:
        return
    with st.container(border=True, key="card_reset"):
        if reset.is_due(due.get("reset"), today):
            st.markdown("**Your weekly reset** · about 10 minutes")
            lines = []
            if r["past_steps"]:
                lines.append(f"Last 7 days: {r['done_steps']} of {words.plural(r['past_steps'], 'step')} checked off.")
            if r["left_over"]:
                lines.append(f":orange[{words.plural(len(r['left_over']), 'due date')} passed without Finished.]")
            if f["grades"]:
                lines.append(f"{words.join_and([g['term'] for g in f['grades']])}: grades to add.")
            ahead = [words.plural(len(r["due_soon"]), "due date")] if r["due_soon"] else []
            if r["coming"]:
                ahead.append(words.plural(len(r["coming"]), "step"))
            lines.append("Next 7 days: " + (" and ".join(ahead) if ahead else "nothing due") + ".")
            st.markdown("  \n".join(lines))
            if st.button("Start my weekly reset", type="primary", icon=":material/restart_alt:", key="w_reset_open"):
                dialog()
        else:
            last = deadlines.parse_date(due["reset"])
            st.markdown(f":material/check_circle: **Weekly reset done** {words.date_text(last, today)}. "
                        f"Next one: {words.date_text(reset.next_one(due['reset']), today)}.")
            end = today + dt.timedelta(days=2)
            soon = [(row["step"]["date"], 0, f"{row['step']['what']} · **{_name(row['item'])}**"
                     + (f" · {row['plan']}" if row["plan"] else "")) for row in r["coming"] if row["step"]["date"] <= end]
            soon += [(deadlines.parse_date(i["due"]), 1, f"**{_name(i)}** is due") for i in r["due_soon"]
                     if deadlines.parse_date(i["due"]) <= end]
            if soon:
                st.markdown("**Next 3 days**  \n" + "  \n".join(
                    f"{_day(day, today)}: {text}" for day, _, text in sorted(soon)[:5]))
            if st.button("Do it again", type="tertiary", key="w_reset_again"):
                dialog()
        st.page_link("app_pages/due.py", label="See all due dates", icon=":material/event_upcoming:")
