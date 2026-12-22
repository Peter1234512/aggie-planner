import streamlit as st

from backend import deadlines
from planner_app import ap, engine, pictures, progress, state, ui, words

ui.flash()
profile = state.profile()

if not profile.get("ready"):
    ui.page_head("Let's plan your way to graduation", "Answer a few quick questions. You can change them any time.")
    left, right = st.columns([3, 2], gap="large")
    with left:
        ui.goals_form("start", "Let's go")
        st.space("small")
        st.markdown("**Took AP exams in high school?** A good score can skip classes like MAT 21A.")
        ap.button("ap_home")
        exams = state.plan().get("exams")
        if exams:
            st.caption(f"{words.plural(len(exams), 'AP exam')} saved. They're in your plan once you click Let's go.")
    with right, st.container(border=True, key="card_sample"):
        st.header("Just looking?", anchor=False)
        st.write("See how everything works with a made-up Data Science student who failed one class.")
        ui.try_sample("home")
        st.caption("Have a saved plan? Open it from **Your plan** at the top.")
    st.stop()

plan = state.plan()
evaluation = engine.evaluate(plan, profile)
gpa = engine.gpa(plan, profile)
done = progress.finish(plan, profile, evaluation)
fix = progress.to_fix(gpa)
earned = evaluation["ledger"]["earned"]

# ---- The answer: will I graduate on time?
if done["complete"] and done["on_time"]:
    headline = f"You're on track to graduate in {done['last']}"
elif done["complete"]:
    late = engine.TERMS.index(done["last"]) - engine.TERMS.index(profile["graduation"])
    headline = f"Your plan finishes in {done['last']}, {words.plural(late, 'quarter')} late"
elif not done["quarters"]:
    headline = "Let's make your graduation plan"
else:
    headline = "Your plan has a few gaps"
evidence = [f"GPA **{words.gpa_text(gpa['overall'])}**", f"**{earned:g}** of {engine.TOTAL_UNITS} units",
            words.major_name(profile["major"]), f"goal {profile['graduation']}"]
ui.page_head(headline, " · ".join(evidence), tools=ui.goals_popover)

rows, start = progress.timeline(plan, profile)
quarters = []
for row in rows:
    look = progress.quarter_state(row, start, profile["graduation"])
    count = len(row["history"]) if row["past"] else len(row["codes"])
    quarters.append(dict(term=row["term"], state=look, goal=row["term"] == profile["graduation"],
                         title=f"{row['term']}: {words.plural(count, 'class', 'classes')}"))
past = sum(q["state"] == "done" for q in quarters)
ahead = sum(q["state"] in ("plan", "late") for q in quarters)
summary = [f"Your path: {words.plural(past, 'quarter')} done", f"next up {start}"]
if ahead:
    summary.append(f"then {words.plural(ahead, 'more quarter')} planned")
summary.append(f"your goal is {profile['graduation']}")
pictures.path(quarters, label=", ".join(summary) + ".", dark=st.context.theme.type == "dark")

# ---- What to do next
needs = engine.ge_needs(plan, profile)
ge_left = sum(1 for code, row in needs.items() if code != "TOPICAL" and row["need"] > 0)
steps = [(bool(plan["history"]), "Add the classes you've already taken",
          "Grades help us figure out your GPA and what you can take next.", "app_pages/grades.py", "Add classes")]
if gpa["problems"]:
    steps.append((not fix, f"Plan {words.plural(len(fix), 'retake')}" if fix else "Plan retakes for failed classes",
                  "A retake can replace a low grade in your GPA.", "app_pages/grades.py", "Plan retakes"))
steps.append((done["complete"], "Make your graduation plan" if not done["quarters"] else "Finish your graduation plan",
              "We put every class you still need into quarters, in the right order.", "app_pages/plan.py",
              "Open my plan"))
steps.append((ge_left == 0 and done["complete"], "Pick GE classes you like",
              "Swap our GE picks for classes that sound fun to you." if ge_left == 0 else
              f"{words.plural(ge_left, 'GE area')} still need classes.", "app_pages/ge.py", "Pick GEs"))
steps.append((False, f"See your weekly schedule for {start}", "Find class times that fit your week.",
              "app_pages/schedule.py", "See my week"))
due = state.due()
steps.append((bool(due["items"]), "Add your due dates", "Put in each due date from your syllabi once. "
              "We'll tell you when to start.", "app_pages/due.py", "Add due dates"))
steps.append((False, "Thinking about another major?", "See which classes and grades you'd need to switch.",
              "app_pages/switch.py", "Compare majors"))

left, right = st.columns([3, 2], gap="large")
with left:
    st.header("Next step", anchor=False)
    first = next(s for s in steps if not s[0])
    finished, label, detail, target, action = first
    st.markdown(f"**{label}**  \n{detail}")
    if st.button(action, type="primary", icon=":material/arrow_forward:", key="next_step"):
        st.switch_page(target)
    st.space("small")
    for finished, label, detail, target, action in steps:
        if (finished, label) == first[:2]:
            continue
        icon = ":material/check_circle:" if finished else ":material/radio_button_unchecked:"
        st.page_link(target, label=label + (" (done)" if finished else ""), icon=icon, help=detail)
    coming = deadlines.upcoming(due["items"], per_day=due["per_day"], within=3)
    if coming:
        st.space("small")
        st.markdown("**Coming up in the next 3 days**")
        lines = []
        for row in coming[:4]:
            item = row["item"]
            what = f"{item.get('course', '')} {item['title']}".strip()
            day = words.first_upper(words.date_text(row["date"]))
            lines.append(f"{day}: **{what}** is due" if row["step"] is None else
                         f"{day}{' :red[(late)]' if row['late'] else ''}: {row['what']} · **{what}**")
        st.markdown("  \n".join(lines))
        st.page_link("app_pages/due.py", label="See all due dates", icon=":material/event_upcoming:")

with right:
    upcoming = plan["quarters"].get(start, [])
    st.header(f"Your classes for {start}", anchor=False)
    if upcoming:
        total = sum(words.units(c) for c in upcoming)
        st.caption(f"{words.plural(len(upcoming), 'class', 'classes')} · {total:g} units")
        retakes = {h["course"] for h in plan["history"] if h.get("grade") in ("F", "NP", "D+", "D", "D-")}
        lines = []
        for code in upcoming:
            note = " · :red[retake]" if code in retakes else ""
            lines.append(f"**{code}** {words.course_title(code)}{note}")
        st.markdown("  \n".join(lines))
        st.page_link("app_pages/schedule.py", label="See when they meet", icon=":material/calendar_month:")
    else:
        st.caption(f"Nothing planned for {start} yet. Make your graduation plan to fill it in.")
