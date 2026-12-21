import pandas as pd
import streamlit as st

from planner_app import engine, state, ui, words

ICONS = {
    "done": ":green[:material/check_circle:]",
    "in_progress": ":blue[:material/pending:]",
    "planned": ":blue[:material/event:]",
    "low": ":red[:material/error:]",
    "needed": ":orange[:material/radio_button_unchecked:]",
}

ui.flash()
profile = state.profile()
ui.page_head("Switch major", f"Right now you're in **{words.major_name(profile['major'])}**. "
                             "See the classes and grades another major needs, and when you'd graduate."
             if profile.get("ready") else "See what it takes to change majors.")
if ui.need_setup():
    st.stop()

plan = state.plan()
start = engine.start_term(plan, profile["summers"])

others = [m for m in words.major_ids() if m != profile["major"]]
target = st.selectbox("Which major are you thinking about?", others, index=None, key="w_switch_target",
                      format_func=words.major_name, placeholder="Pick a major", width=520)
if not target:
    full = [words.major_name(m) for m in others if engine.modeled(m)]
    st.caption("We know every rule (GPA minimums and deadlines) for: " + ", ".join(full) + " For other "
               "majors we show the prep classes from the UC Davis catalog.")
    st.stop()

choices = engine.tracks_for(target)
track = None
if len(choices) > 1:
    track = st.segmented_control("Which track?", list(choices), format_func=choices.get, default=next(iter(choices)),
                                 required=True, key=f"w_switch_track_{target}")
elif choices:
    track = next(iter(choices))

with st.spinner("Checking what you'd need..."):
    info = engine.switch_summary(plan, profile, target, track)


def describe(course):
    state_ = course["state"]
    if state_ == "done":
        return f"done ({course['grade']})" if course.get("grade") else "done"
    if state_ == "in_progress":
        return "taking it now"
    if state_ == "planned":
        return f"retake planned for {course['term']}" if course.get("retake") else f"planned for {course['term']}"
    if state_ == "low":
        return f"got {course['grade']}, needs a retake"
    if course.get("suggested"):
        return f"still needed · best in {course['suggested']}"
    return "still needed"


courses = [c for g in info["groups"] for c in g["courses"]]
ready = sum(c["state"] == "done" for c in courses)
st.header(info["name"], anchor=False)
st.caption(info["college"])

# The answer in one paragraph, with the numbers that matter.
facts = []
if courses:
    facts.append(f"You've done **{ready} of {len(courses)}** prep classes")
if info["modeled"]:
    met = [g for g in info["gpa"] if g["met"] is not None]
    if met:
        facts.append(f"you meet **{sum(g['met'] for g in met)} of {len(met)}** GPA rules")
    apply = (info["milestones"] or {}).get("apply") or {}
    if apply.get("term"):
        facts.append(f"the earliest you could apply is **{apply['term']}**")
    if info["finish"]:
        facts.append(f"you'd graduate in **{info['finish']}**, "
                     + ("on time" if info["onTime"] else "later than your goal"))
if facts:
    st.markdown((", ".join(facts[:-1]) + " and " + facts[-1] if len(facts) > 1 else facts[0]) + ".")

if info["lottery"]:
    st.info("This major has limited space. Meeting the minimums doesn't promise you a spot.", icon=":material/info:")
if not info["modeled"]:
    st.info("We have this major's prep class list from the UC Davis catalog, but not its GPA minimums or "
            "deadlines. Ask the department's advisors before you apply.", icon=":material/info:")

st.header("Prep classes", anchor=False)
missing = []
for group in info["groups"]:
    title = " · ".join(filter(None, [group["emphasis"], group["label"]]))
    lines = [f"**{title}**"]
    for course in group["courses"]:
        lines.append(f"{ICONS[course['state']]} **{course['code']}** {course['title']} · {describe(course)}")
        if course["state"] in ("needed", "low") and group["pick"] == "all":
            missing.append(course)
    st.markdown("  \n".join(lines))
    if group["pick"] == "ask":
        st.caption("Ask the department which of these you need. Some lists let you pick one.")
if missing:
    if st.button(f"Add {words.plural(len(missing), 'missing prep class', 'missing prep classes')} to my plan",
                 icon=":material/add:", type="primary"):
        errors = []
        for course in missing:
            term = course.get("suggested") or start
            if term not in engine.TERMS or engine.TERMS.index(term) < engine.TERMS.index(start):
                term = start
            error = state.add_class(course["code"], term)
            if error and "already" not in error:
                errors.append(error)
        ui.show_message(errors[0] if errors else None, "Added them to your plan.")
        st.rerun()

if info["gpa"]:
    st.header("Grades you need", anchor=False)
    for rule in info["gpa"]:
        have = words.gpa_text(rule["value"]) if rule["value"] is not None else "no grades yet"
        mark = {None: ":gray[:material/radio_button_unchecked:] Not yet", True: ":green[:material/check_circle:] Met",
                False: ":red[:material/cancel:] Not met"}[rule["met"]]
        text = f"{mark} · **{rule['label']}**: need {rule['minimum']:.2f}, you have {have}"
        if rule["floor"]:
            text += "  \n:gray[Each of these classes also needs a C- or better.]"
        if rule["low"]:
            text += "  \n:gray[Pulling it down: " + ", ".join(str(x) for x in rule["low"]) + "]"
        if rule["met"] is False:
            text += "  \n:gray[Retakes and new grades you earn before you apply can raise this.]"
        st.markdown(text)

if info["steps"]:
    st.header("Steps to switch", anchor=False)
    for number, step in enumerate(info["steps"], 1):
        st.markdown(f"{number}. **{step['label']}**: {step['detail']}")
if info.get("source"):
    st.caption(f"[Read the official major page]({info['source']})")


@st.dialog("Make this your major?")
def confirm():
    st.write(f"This changes your major to **{info['name']}** in the planner. It doesn't file anything with "
             "UC Davis. Your classes and grades stay.")
    if st.button("Yes, change my major", type="primary"):
        tracks = dict(profile.get("tracks") or {})
        if track:
            tracks[target] = track
        ui.show_message(state.set_profile(major=target, tracks=tracks), f"Your major is now {info['name']}.")
        state.forget_widgets()
        st.rerun()


if st.button("Plan as if I switched", icon=":material/swap_horiz:"):
    confirm()

compare = st.expander("Compare a few majors", icon=":material/compare_arrows:", key="w_switch_compare_open",
                      on_change="rerun")
if compare.open:
    with compare:
        picks = st.multiselect("Majors to compare", others, max_selections=3, format_func=words.major_name,
                               key="w_switch_compare", default=[target])
        rows = []
        for major in picks:
            other = engine.switch_summary(plan, profile, major)
            prep = [c for g in other["groups"] for c in g["courses"]]
            met = [g for g in other["gpa"] if g["met"] is not None]
            rows.append({"Major": other["name"],
                         "Prep classes done": f"{sum(c['state'] == 'done' for c in prep)} of {len(prep)}",
                         "GPA rules met": f"{sum(g['met'] for g in met)} of {len(met)}" if met else "Ask",
                         "You'd graduate": other["finish"] or "Ask"})
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True, alt="Comparison of the majors you picked")
