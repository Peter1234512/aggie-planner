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
st.title("Switch major", anchor=False)
st.caption("See what it takes to change majors: the classes, the grades, and when you'd graduate.")
if ui.need_setup():
    st.stop()

profile = state.profile()
plan = state.plan()
start = engine.start_term(plan, profile["summers"])
st.caption(f"Right now you're in **{words.major_name(profile['major'])}**")

others = [m for m in words.major_ids() if m != profile["major"]]
target = st.selectbox("Which major are you thinking about?", others, index=None, key="w_switch_target",
                      format_func=words.major_name, placeholder="Pick a major")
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
st.subheader(info["name"], anchor=False)
st.caption(info["college"])

with st.container(horizontal=True):
    st.metric("Prep classes done", f"{ready} of {len(courses)}" if courses else "—", border=True, height="stretch")
    if info["modeled"]:
        met = [g for g in info["gpa"] if g["met"] is not None]
        st.metric("GPA rules met", f"{sum(g['met'] for g in met)} of {len(met)}" if met else "—", border=True,
                  height="stretch")
        apply = (info["milestones"] or {}).get("apply") or {}
        st.metric("Earliest you could apply", apply.get("term") or "Ask an advisor", border=True, height="stretch",
                  help="After your prep classes are done and their grades post.")
        if info["finish"]:
            st.metric("You'd graduate", info["finish"], border=True, height="stretch",
                      delta="On time" if info["onTime"] else "Later than your goal",
                      delta_color="normal" if info["onTime"] else "inverse", delta_arrow="off")
        else:
            st.metric("You'd graduate", "Not sure yet", border=True, height="stretch")

if info["lottery"]:
    st.info("This major has limited space. Meeting the minimums doesn't promise you a spot.", icon=":material/info:")
if not info["modeled"]:
    st.info("We have this major's prep class list from the UC Davis catalog, but not its GPA minimums or "
            "deadlines. Ask the department's advisors before you apply.", icon=":material/info:")

st.subheader("Prep classes", anchor=False)
missing = []
for group in info["groups"]:
    with st.container(border=True):
        title = " · ".join(filter(None, [group["emphasis"], group["label"]]))
        st.markdown(f"**{title}**")
        if group["pick"] == "ask":
            st.caption("Ask the department which of these you need. Some lists let you pick one.")
        for course in group["courses"]:
            st.markdown(f"{ICONS[course['state']]} **{course['code']}** {course['title']} · {describe(course)}")
            if course["state"] in ("needed", "low") and group["pick"] == "all":
                missing.append(course)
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
    st.subheader("Grades you need", anchor=False)
    for rule in info["gpa"]:
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            have = words.gpa_text(rule["value"]) if rule["value"] is not None else "no grades yet"
            text = f"**{rule['label']}** · need {rule['minimum']:.2f}, you have {have}"
            if rule["floor"]:
                text += "  \n:gray[Each of these classes also needs a C- or better.]"
            if rule["low"]:
                text += "  \n:gray[Pulling it down: " + ", ".join(str(x) for x in rule["low"]) + "]"
            if rule["met"] is False:
                text += "  \n:gray[Retakes and new grades you earn before you apply can raise this.]"
            st.markdown(text, width="stretch")
            if rule["met"] is None:
                st.badge("Not yet", color="gray")
            elif rule["met"]:
                st.badge("Met", color="green", icon=":material/check:")
            else:
                st.badge("Not met", color="red", icon=":material/close:")

if info["steps"]:
    st.subheader("Steps to switch", anchor=False)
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
