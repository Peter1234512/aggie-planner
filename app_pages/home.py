import streamlit as st

from backend import minors
from planner_app import account, ap, engine, pictures, progress, state, ui, words

ui.begin()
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
        st.caption("Been here before? Press **Sign in** at the top right and type your email. Have a plan file? Open it from **Your plan**."
                   if account.ready() and not account.me() else "Have a saved plan? Open it from **Your plan** at the top.")
    st.stop()

plan = state.plan()
evaluation = engine.evaluate(plan, profile)
gpa = engine.gpa(plan, profile)
done = progress.finish(plan, profile, evaluation)
fix = [row for row in progress.to_fix(gpa) if row["course"] not in (profile.get("skipped") or ())]
earned = evaluation["ledger"]["earned"]

# ---- The answer: will I graduate on time?
if done["complete"] and done["on_time"]:
    headline = f"You're on track to graduate in {done['last']}"
elif done["complete"]:
    headline = f"Your plan finishes in {done['last']}, {engine.late_words(profile['graduation'], done['last'])}"
elif not done["quarters"]:
    headline = "Let's make your graduation plan"
else:
    headline = "Your plan has a few gaps"
evidence = [f"GPA **{words.gpa_text(gpa['overall'])}**", f"**{earned:g}** of {engine.TOTAL_UNITS} units",
            words.plan_major(profile) + (f" + {minors.name(profile['minor'])}" if profile.get("minor") else ""),
            f"goal {profile['graduation']}"]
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
pictures.path(quarters, label=", ".join(summary) + ".")

# ---- What to do next
needs = engine.ge_needs(plan, profile)
ge_left = sum(1 for code, row in needs.items() if code != "TOPICAL" and row["need"] > 0)
steps = [(bool(plan["history"]), "Add the classes you've already taken",
          "Grades help us figure out your GPA and what you can take next.", "app_pages/grades.py", "Add classes")]
if gpa["problems"]:
    steps.append((not fix, f"Plan {words.plural(len(fix), 'retake')}" if fix else "Plan retakes for failed classes",
                  "A retake can replace a low grade in your GPA.", "app_pages/grades.py", "Plan retakes"))
steps.append((state.decided(), "Decide on your major",
              "Stay or switch? Your plan is built from your major, so decide first. You can compare minors there too.",
              "app_pages/switch.py", "Decide on my major"))
steps.append((done["complete"], "Make your graduation plan" if not done["quarters"] else "Finish your graduation plan",
              "We put every class you still need into quarters, in the right order.", "app_pages/plan.py",
              "Open my plan"))
if done["complete"] and not done["on_time"]:
    steps.append((False, f"Get back on time for {profile['graduation']}",
                  "See what would do it, like a few extra units in one quarter. One press changes your plan.",
                  "app_pages/plan.py", "Show me how"))
steps.append((ge_left == 0 and done["complete"], "Pick GE classes you like",
              "Swap our GE picks for classes that sound fun to you." if ge_left == 0 else
              f"{words.plural(ge_left, 'GE area')} still need classes.", "app_pages/ge.py", "Pick GEs"))
steps.append((False, f"See your weekly schedule for {start}", "Find class times that fit your week.",
              "app_pages/schedule.py", "See my week"))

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
    for row in progress.grades_to_enter(plan):
        with st.container(border=True, key=f"card_grades_{row['term'].replace(' ', '_')}"):
            st.markdown(f":material/school: **{row['term']} is over.** Add your grades for {words.join_and(row['courses'])}, "
                        "so your GPA and plan stay right.")
            if st.button(f"Add {row['term']} grades", key=f"w_add_grades_{row['term']}", icon=":material/grade:"):
                st.switch_page("app_pages/grades.py")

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
