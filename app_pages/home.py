import streamlit as st

from planner_app import engine, progress, state, ui, words

ui.flash()
profile = state.profile()

if not profile.get("ready"):
    st.title("Let's plan your way to graduation", anchor=False)
    st.write("Answer a few quick questions. You can change them any time.")
    left, right = st.columns([3, 2], gap="large")
    with left, st.container(border=True):
        ui.goals_form("start", "Let's go")
    with right:
        with st.container(border=True):
            st.subheader("Just looking?", anchor=False)
            st.write("See how everything works with a made-up Data Science student.")
            ui.try_sample("home")
        with st.container(border=True):
            st.subheader("Already have a plan?", anchor=False)
            ui.save_controls("home")
    st.stop()

plan = state.plan()
evaluation = engine.evaluate(plan, profile)
gpa = engine.gpa(plan, profile)
done = progress.finish(plan, profile, evaluation)
fix = progress.to_fix(gpa)
start = engine.start_term(plan, profile["summers"])

st.title("Hi, Aggie!", anchor=False)
with st.container(horizontal=True, vertical_alignment="center"):
    st.caption(ui.goal_line())
    ui.goals_popover()

with st.container(horizontal=True):
    st.metric("Your GPA", words.gpa_text(gpa["overall"]), border=True, height="stretch",
              help="Your UC Davis GPA. When you retake a D or F, the new grade replaces the old one "
                   "(for up to 16 units of retakes).")
    st.metric("Units earned", f"{evaluation['ledger']['earned']:g} of {engine.TOTAL_UNITS}", border=True,
              height="stretch", help="You need 180 units to graduate.")
    if done["complete"]:
        late = 0 if done["on_time"] else (engine.TERMS.index(done["last"])
                                          - engine.TERMS.index(profile["graduation"]))
        st.metric("You finish", done["last"], border=True, height="stretch",
                  delta="On time" if done["on_time"] else f"{words.plural(late, 'quarter')} late",
                  delta_color="normal" if done["on_time"] else "inverse", delta_arrow="off",
                  help="When the last class in your plan ends.")
    else:
        st.metric("You finish", "Not planned yet", border=True, height="stretch",
                  help="Make a graduation plan to see when you finish.")
    st.metric("Classes to fix", len(fix), border=True, height="stretch",
              help="Failed or low grades that don't have a retake planned yet.")

st.subheader("What to do next", anchor=False)

steps = [
    (bool(plan["history"]), "Add the classes you've already taken",
     "Grades help us figure out your GPA and what you can take next.", "app_pages/grades.py"),
]
if gpa["problems"]:
    steps.append((not fix, "Plan retakes for failed classes",
                  "A retake can replace a low grade in your GPA.", "app_pages/grades.py"))
steps.append((done["complete"], "Make your graduation plan",
              "We put every class you still need into quarters, in the right order.", "app_pages/plan.py"))
needs = engine.ge_needs(plan, profile)
ge_left = sum(1 for code, row in needs.items() if code != "TOPICAL" and row["need"] > 0)
steps.append((ge_left == 0 and done["complete"], "Pick GE classes you like",
              "Swap our GE picks for classes that sound fun to you." if ge_left == 0 else
              f"{words.plural(ge_left, 'GE area')} still need classes.", "app_pages/ge.py"))
steps.append((False, f"See your weekly schedule for {start}",
              "Find class times that fit your week.", "app_pages/schedule.py"))
steps.append((False, "Thinking about another major?",
              "See which classes and grades you'd need to switch.", "app_pages/switch.py"))

for finished, label, detail, target in steps:
    with st.container(border=True, horizontal=True, vertical_alignment="center"):
        icon = ":green[:material/check_circle:]" if finished else ":material/radio_button_unchecked:"
        st.markdown(f"{icon} **{label}**  \n{detail}", width="stretch")
        st.page_link(target, label="Open" if finished else "Start", icon=":material/arrow_forward:")

upcoming = plan["quarters"].get(start, [])
st.subheader(f"Your classes for {start}", anchor=False)
if upcoming:
    total = sum(words.units(c) for c in upcoming)
    st.caption(f"{words.plural(len(upcoming), 'class', 'classes')} · {total:g} units")
    for code in upcoming:
        st.markdown(f"- **{code}** {words.course_title(code)}")
else:
    st.caption(f"Nothing planned for {start} yet. Make your graduation plan to fill it in.")
