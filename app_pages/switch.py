import pandas as pd
import streamlit as st

from planner_app import engine, minor, state, switchdate, switching, ui, words

ICONS = {
    "done": ":green[:material/check_circle:]",
    "in_progress": ":blue[:material/pending:]",
    "planned": ":blue[:material/event:]",
    "low": ":red[:material/error:]",
    "needed": ":orange[:material/radio_button_unchecked:]",
}

ui.begin()
profile = state.profile()
now = engine.major_now(profile)  # Not the plan's major while a switch waits for approval.
name = words.major_name(now)
ui.page_head("Switch major", f"Right now you're in **{name}**{'' if name.endswith('.') else '.'} "
                             "See the classes and grades another major needs, or add a minor, and when you'd graduate."
             if profile.get("ready") else "See what it takes to change majors or add a minor.")
if ui.need_setup():
    st.stop()

ui.undo_bar()
plan = state.plan()
start = engine.start_term(plan, profile["summers"])

first_plan = not any(plan["quarters"].values())  # No plan yet, so this page is where it starts.
if first_plan or not state.decided():
    with st.container(border=True, key="card_stay", horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown("**Happy where you are?** " + (f"Then make your plan for {words.end(name)}" if engine.modeled(now) else
                                                   "Then go on to your plan."), width="stretch")
        if st.button(f"I'm staying in {switchdate.short_name(now)}", icon=":material/check:", key="stay",
                     type="secondary" if st.session_state.get("w_switch_target") or profile.get("now") else "primary"):
            error = state.stay()
            ui.show_message(error)
            if error:
                st.rerun()
            state.forget_widgets()
            st.switch_page("app_pages/plan.py")

if st.session_state.pop("switch_to_minor", False):  # From "Pick a minor" on the Graduation plan page.
    st.session_state.w_switch_topic = "A minor"
st.session_state.setdefault("w_switch_topic", "A new major")
topic = st.segmented_control("What are you thinking about?", ["A new major", "A minor"], required=True,
                             key="w_switch_topic")
if topic == "A minor":
    minor.page()
    st.stop()

others = [m for m in words.major_ids() if m != now]
if profile.get("now"):
    st.session_state.setdefault("w_switch_target", profile["major"])
target = st.selectbox("Which major are you thinking about?", others, index=None, key="w_switch_target",
                      format_func=words.major_name, placeholder="Pick a major", width=520)
if not target:
    whole = [m for m in others if engine.modeled(m)]
    full = [words.major_name(m) for m in whole if not engine.switch_unchecked(m)]
    st.caption(f"We can plan {len(whole)} of these {len(others)} majors. We know every rule for switching (GPA minimums and "
               f"deadlines) for: {', '.join(full)} For the rest, we couldn't check the GPA to switch in, so ask the department. "
               f"The last {len(others) - len(whole)}, like individual majors, have no set list of classes, so we only show "
               "what the UC Davis catalog says.")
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


planned_switch = target == profile["major"]  # The plan is already for this major.
if info["modeled"]:
    kept = st.session_state.kept + state.locks()
    mine = engine.switch_dates(plan, profile) if planned_switch and any(plan["quarters"].values()) else None
    dates, chain = (mine["dates"], mine["chain"]) if mine else (info["milestones"], info["chain"])
    can_apply = (dates.get("apply") or {}).get("term")
    # Trying summer classes and more units takes longest, so that line is filled in at the end of the page.
    faster_spot = switchdate.card(target, dates, chain)
elif planned_switch:
    switchdate.in_new_major(target, "switch")
if info["modeled"] and first_plan:  # Nothing to compare yet, so the way forward comes right after the date.
    switching.first(info, target, track)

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
if facts:
    st.markdown((", ".join(facts[:-1]) + " and " + facts[-1] if len(facts) > 1 else facts[0]) + ".")


fast = info.get("fastest")
if fast and not info["current"]:
    with st.container(border=True, key="card_fastest"):
        st.subheader("Fastest way to switch", anchor=False)
        first = ", ".join(fast["needed"]) if fast["needed"] else "none, your prep classes are done"
        st.markdown(f"**Take these first:** {first}")
        have, lose = st.columns(2)
        with have:
            st.markdown(f"**Counts toward {info['name']}**")
            st.markdown("\n".join(f"- {c}" for c in fast["counts"]) if fast["counts"] else "Nothing yet.")
        with lose:
            st.markdown("**Won't count toward this major**")
            if fast["wont"]:
                st.markdown("\n".join(f"- {w['course']} · " + ("still counts for a GE" if w["ge"] else
                                                                  "still counts toward 180 units")
                                       for w in fast["wont"]))
            else:
                st.markdown("Nothing. Every class you've taken counts.")
        note = ("Fastest means the soonest quarter you can apply, then the soonest graduation, then the "
                "fewest units. ")
        if fast["proven"]:
            note += "We checked every order for these classes and none is faster. "
        elif fast["limited"]:
            note += "We stopped searching at our limit, so a faster order may exist. "
        note += "It assumes you pass and classes are offered as planned. Confirm with an advisor."
        st.caption(note)

if info["modeled"] and not first_plan:
    switching.card(info, target, track)
if not planned_switch:
    minor.with_major(target, info["name"])

if info["lottery"]:
    st.info("This major has limited space. Meeting the minimums doesn't promise you a spot.", icon=":material/info:")
if not info["modeled"]:
    st.info("We have this major's prep class list from the UC Davis catalog, but not its GPA minimums or "
            "deadlines. Ask the department's advisors before you apply.", icon=":material/info:")

st.header("Prep classes you need" if first_plan else "Prep classes in your plan", anchor=False)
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
if missing and not (first_plan and info["modeled"]):  # A first plan has them all.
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


if not info["modeled"] and not planned_switch:
    switching.only_major(info, target, track)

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
            apply = ((other["milestones"] or {}).get("apply") or {}).get("term")
            rows.append((other["speed"] or [10 ** 6] * 4, {"Major": other["name"],
                         "Earliest you can apply": apply or "Ask",
                         "You'd graduate": other["finish"] or "Ask",
                         "Prep classes done": f"{sum(c['state'] == 'done' for c in prep)} of {len(prep)}",
                         "GPA rules met": f"{sum(g['met'] for g in met)} of {len(met)}" if met else "Ask",
                         **({"Your minor": minor.cell(major)} if profile.get("minor") else {})}))
        if rows:
            rows.sort(key=lambda pair: list(pair[0]))
            st.caption("Fastest first: soonest you can apply, then soonest graduation.")
            st.dataframe(pd.DataFrame([row for _, row in rows]), hide_index=True,
                         alt="Comparison of the majors you picked")

if info["modeled"]:
    with faster_spot, st.spinner("Looking for a faster way..."):
        sooner = engine.sooner(plan, profile, target, track, can_apply, kept)
        ask36 = engine.ask_36(plan, profile, target, track, can_apply)
    switchdate.fill_faster(faster_spot, target, dates, sooner, ask36)
