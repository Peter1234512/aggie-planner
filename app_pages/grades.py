import altair as alt
import pandas as pd
import streamlit as st

from backend import course_ratings
from backend import gpa as gpa_tools
from backend.degree import term_rank
from planner_app import ap, engine, state, ui, words

ui.begin()
profile = state.profile()
plan = state.plan()
gpa = engine.gpa(plan, profile) if profile.get("ready") else None


def answer():
    if not gpa or gpa["overall"] is None:
        return "Add the classes you've taken. We'll work out your GPA and help you fix low grades."
    line = f"Your GPA is **{words.gpa_text(gpa['overall'])}**, {words.average_words(gpa['overall'])} average"
    if gpa["major"] is not None:
        line += f", and **{words.gpa_text(gpa['major'])}** in major classes"
    return line + f". That's from {gpa['units']:g} units with letter grades."


ui.page_head("My grades", answer())
if ui.need_setup():
    st.stop()

start = engine.start_term(plan, profile["summers"])


def add_form():
    if st.session_state.pop("added_class", False):  # Ready for the next one, without clearing the old search first.
        st.session_state.w_add_history_query = ""
    code = ui.course_picker("Which class?", "w_add_history")
    terms = words.history_terms()
    left, right = st.columns(2)
    term = left.selectbox("When did you take it?", terms,
                          index=terms.index("Fall 2026") if "Fall 2026" in terms else 0, key="w_add_term")
    grade = right.selectbox("What grade did you get?", words.GRADE_OPTIONS, key="w_add_grade",
                            format_func=words.grade_label,
                            help="Pick \"Taking it now\" if the class isn't finished yet.")
    wrong = st.container()  # Above the button: the top of the page is behind this menu on a phone.
    if st.button("Add class", type="primary", icon=":material/add:", disabled=code is None):
        error = state.add_history(code, term, None if grade == words.TAKING_NOW else grade)
        if error:
            wrong.error(error, icon=":material/error:")
        else:
            ui.show_message(None, f"Added {code}.")
            st.session_state.added_class = True
            st.rerun()


# ---- Failed and low grades come first: they're the thing to act on.
if gpa["problems"]:
    st.header("Classes to fix", anchor=False)
    st.caption("At UC Davis you can retake a class you got a D+, D, D-, F or NP in. The new grade replaces "
               "the old one in your GPA, for up to 16 units of retakes. Both still show on your transcript.")
    for row in gpa["problems"]:
        status = {"action": ":red[:material/error:] Needs a plan",
                  "planned": ":blue[:material/event:] Retake planned",
                  "in_progress": ":blue[:material/pending:] Retaking now"}.get(
            row["state"], ":green[:material/check_circle:] Retaken")
        if row["state"] == "action" and row["course"] in (profile.get("skipped") or ()):
            status = ":gray[:material/block:] You skipped it"
        text = (f"**{row['course']}** {words.course_title(row['course'])} · {status}  \n"
                f"{row['label']} ({row['grade']}) in {row['term'] or 'an earlier quarter'}. {row['detail']}")
        if row.get("gpaAfterB") is not None and gpa["overall"] is not None:
            text += (f" A **B** on the retake takes your GPA from {words.gpa_text(gpa['overall'])} "
                     f"to **{words.gpa_text(row['gpaAfterB'])}**.")
        with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
            st.markdown(text, width="stretch")
            if row["state"] == "action":
                if st.button(f"Retake it in {start}", key=f"retake_{row['course']}_{row['term']}",
                             icon=":material/add:", type="primary"):
                    error = state.add_class(row["course"], start)
                    ui.show_message(error, f"Added {row['course']} to {start}.")
                    st.rerun()

# ---- Everything taken so far
history = sorted(enumerate(plan["history"]), key=lambda pair: (-term_rank(pair[1].get("term")),
                                                              pair[1]["course"]))
with st.container(horizontal=True, vertical_alignment="bottom"):
    st.header("Classes you've taken", anchor=False, width="stretch")
    if history:
        with st.popover("Add a class", icon=":material/add:"):
            add_form()
if not history:
    st.caption("No classes yet. Add your first one here, or add AP exam credit from high school.")
    with st.container(border=True, key="card_first_class"):
        add_form()
    if not plan.get("exams"):
        ap.button("ap_empty")
else:
    ratings = state.course_ratings()
    table = pd.DataFrame([{
        "Quarter": h.get("term") or "",
        "Class": h["course"],
        "Name": words.course_title(h["course"]),
        "Grade": words.TAKING_NOW if h.get("status") == "in_progress" else (h.get("grade") or ""),
        "How hard": course_ratings.label(ratings[h["course"]]["score"]) if h["course"] in ratings else "",
    } for _, h in history])
    editor_key = f"w_history_{st.session_state.revision}"

    def save_edits():
        change = st.session_state[editor_key]
        rows = [dict(h) for _, h in history]
        for index, edits in change.get("edited_rows", {}).items():
            row = rows[int(index)]
            if "Quarter" in edits:
                row["term"] = edits["Quarter"]
            if "Grade" in edits:
                taking = edits["Grade"] == words.TAKING_NOW
                row.update(status="in_progress" if taking else "completed",
                           grade=None if taking else edits["Grade"])
        gone = {int(i) for i in change.get("deleted_rows", [])}
        error = state.set_history([r for i, r in enumerate(rows) if i not in gone])
        if error:
            state.bump()
        ui.show_message(error, "Saved your changes.")

    st.data_editor(
        table, key=editor_key, on_change=save_edits, hide_index=True, num_rows="delete",
        column_order=["Quarter", "Class", "Grade", "Name", "How hard"],  # What you can change fits on a phone.
        disabled=["Class", "Name", "How hard"],
        column_config={
            "How hard": st.column_config.TextColumn("How hard", help="Your own rating, 1 to 5. Change it on Course ratings."),
            "Quarter": st.column_config.SelectboxColumn("Quarter", options=words.history_terms(), required=True),
            "Grade": st.column_config.SelectboxColumn("Grade", options=words.GRADE_OPTIONS, required=True,
                                                      format_func=words.grade_label),
            "Name": st.column_config.TextColumn("Name", width="large"),
        },
        alt="Your classes, with the quarter and grade for each. Change a grade or quarter right in the table.")
    st.caption("Change a quarter or grade right in the table. To remove a class, check the box at the start of its row, "
               "then press the trash can above the table.")
    st.page_link("app_pages/ratings.py", label="Rate how hard they were", icon=":material/speed:")

# ---- AP exam credit
exam_rows = [e for e in engine.evaluate(plan, profile)["ledger"]["entries"] if e["category"] == "exam"]
if exam_rows or history:  # Else the button is already under the first class.
    with st.container(horizontal=True, vertical_alignment="bottom"):
        st.header("AP exam credit", anchor=False, width="stretch")
        ap.button("ap_grades")
if exam_rows:
    ap.show(exam_rows, f"w_ap_table_{st.session_state.revision}")
elif history:
    st.caption("Took AP exams in high school? Add them so the plan skips classes you already have credit for.")

# ---- GPA by quarter
if len(gpa["terms"]) >= 2:
    st.header("Your GPA by quarter", anchor=False)
    data = pd.DataFrame([{"Quarter": t["term"], "GPA": t["gpa"], "Units": t["units"]}
                         for t in gpa["terms"] if t["gpa"] is not None])
    order = list(data["Quarter"])
    chart = alt.Chart(data).mark_bar(cornerRadiusEnd=4, size=36).encode(
        x=alt.X("Quarter:N", sort=order, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("GPA:Q", scale=alt.Scale(domain=[0, 4]), title="Quarter GPA"),
        tooltip=["Quarter", alt.Tooltip("GPA:Q", format=".2f"), "Units"],
    )
    st.altair_chart(chart, height=260, alt="Bar chart of your GPA in each quarter, from 0 to 4.")
    with st.expander("See as a table", icon=":material/table:"):
        st.dataframe(data, hide_index=True, alt="Your GPA in each quarter",
                     column_config={"GPA": st.column_config.NumberColumn(format="%.2f")})
elif gpa["terms"]:
    t = gpa["terms"][0]
    st.caption(f"{t['term']}: {words.gpa_text(t['gpa'])} GPA. A chart shows up after your second quarter.")

# ---- What grade do I need?
st.header("What grades do I need?", anchor=False)
if gpa["overall"] is None:
    st.caption("Add a class with a letter grade first.")
elif not gpa["plannedUnits"]:
    st.caption("Make your graduation plan first, then come back to see what grades you need.")
else:
    goal = st.number_input("My GPA goal", min_value=2.0, max_value=4.0, value=3.0, step=0.1, key="w_goal", width=220,
                           help="Many majors, internships and grad schools look for 3.0 or higher.")
    need = gpa_tools.needed_average(gpa["stays"], gpa["staysUnits"], goal, gpa["plannedUnits"])
    if gpa["overall"] >= goal and need is not None and need <= 0:
        st.success(f"You're already at {goal:.1f} or higher. Keep it up!", icon=":material/celebration:")
    elif need is None or need > 4.0:
        st.warning(f"Even straight A's in your planned classes won't quite reach {goal:.1f}. "
                   "Retaking a low grade helps the most.", icon=":material/warning:")
    else:
        st.info(f"To finish with a **{goal:.1f}**, aim for **{words.average_words(need)}** average "
                f"({need:.2f}) in your {gpa['plannedUnits']:g} planned units.", icon=":material/flag:")

# ---- What if?
upcoming = [c for c in plan["quarters"].get(start, [])]
st.header(f"What if? Guess your {start} grades", anchor=False)
if not upcoming:
    st.caption(f"Nothing planned for {start} yet.")
else:
    guesses_key = f"w_whatif_{start}_{'_'.join(upcoming)}"
    table = pd.DataFrame([{"Class": c, "Name": words.course_title(c), "My guess": "B"} for c in upcoming])
    edited = st.data_editor(
        table, key=guesses_key, hide_index=True, disabled=["Class", "Name"], column_order=["Class", "My guess", "Name"],
        column_config={"My guess": st.column_config.SelectboxColumn("My guess", options=words.LETTERS,
                                                                     required=True)},
        alt=f"Your {start} classes with a guessed grade for each")
    guesses = dict(zip(edited["Class"], edited["My guess"]))
    after = engine.what_if(plan, profile, guesses)
    if after is not None:
        if gpa["overall"] is None:
            st.markdown(f"With these grades, your GPA after {start} would be **{words.gpa_text(after)}**.")
        else:
            change = "stays at" if round(after, 2) == round(gpa["overall"], 2) else "goes from " + \
                words.gpa_text(gpa["overall"]) + " to"
            st.markdown(f"With these grades, your GPA {change} **{words.gpa_text(after)}** after {start}.")
