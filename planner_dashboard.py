"""Public, read-only Streamlit companion to the UC Davis course planner."""

import streamlit as st

from backend.api import CATALOG, DEMO, Plan, Schedule, Settings, routes, run


@st.cache_data(max_entries=64)
def preview(target, calculus_grade, ap_biology):
    plan = Plan(
        admissionTerm="Fall 2026",
        standing="good",
        elwrTerm="prior",
        history=[dict(course="MAT 021A", status="completed", grade=calculus_grade,
                      term="Fall 2026")],
        exams=[dict(name="Biology", year=2026, score=5, posted=True)] if ap_biology else [],
        quarters={},
    )
    settings = Settings(
        current="economics-ab", targets=[target], year=CATALOG["year"],
        start="Winter 2027", graduation="Spring 2030", load=16,
    )
    result = routes.generate(CATALOG, plan.model_dump(), settings.model_dump())
    comparison = next(row for row in result["comparisons"] if row["id"] == target)
    return comparison, [row for row in result["routes"] if row["major"] == target]


def clock(minutes):
    hours, minute = divmod(minutes, 60)
    return f"{hours:02d}:{minute:02d}"


def schedule_demo():
    request = Schedule.model_validate(DEMO["draft"]["schedule"])
    result = run(request, sample=True)
    st.caption("Sample Fall 2026 timetable with fictional section times and a midday break.")
    if not result["schedules"]:
        st.warning(" ".join(result["messages"]))
        return
    option = st.selectbox("Timetable option", list(range(1, len(result["schedules"]) + 1)),
                          key="timetable_option")
    meetings = [
        {"Course": bundle["course"], "Section": bundle["id"], "Meeting": meeting["kind"],
         "Days": " ".join("MTWRF"[day] for day in meeting["days"]),
         "Time": f"{clock(meeting['start'])}–{clock(meeting['end'])}"}
        for bundle in result["schedules"][option - 1]["bundles"]
        for meeting in bundle["meetings"]
    ]
    st.dataframe(meetings, hide_index=True, key="timetable")


st.set_page_config(page_title="Aggie Course Planner", layout="wide")
st.title("Aggie Course Planner")
st.caption(
    f"Public demo with fictional coursework and the UC Davis {CATALOG['year']} catalog snapshot. "
    "Confirm projected offerings in Schedule Builder and review change-of-major timing with advising."
)

view = st.radio("View", ["Degree routes", "Weekly timetable"], horizontal=True, key="view")
if view == "Weekly timetable":
    schedule_demo()
    st.stop()

st.caption("The sample student is in Economics and plans to graduate by Spring 2030.")
majors = {
    f"{CATALOG['majors'][major]['title']}, {CATALOG['majors'][major]['degree']}": major
    for major in routes.covered()
}
labels = sorted(majors)
default_major = next(label for label, major in majors.items() if major == routes.STA_AB)
major = st.selectbox("Target major", labels, index=labels.index(default_major), key="target_major")
grade = st.selectbox("Fall 2026 MAT 021A grade", ["F", "D", "C-", "B"], key="calculus_grade",
                     help="Change the fictional grade to see how it affects prerequisites and the route.")
ap = st.checkbox("Include posted AP Biology credit (score 5)", key="ap_biology")
comparison, options = preview(majors[major], grade, ap)

earned, exam = st.columns(2)
earned.metric("Quarter units earned", comparison["tally"]["earned"])
exam.metric("AP quarter units included", comparison["tally"]["exam"])

if not options:
    st.info("A degree route is unavailable for this combination. Review the petition requirements below.")
    for message in comparison["messages"]:
        st.write(message)
else:
    choices = {row["label"]: row for row in options}
    route = choices[st.selectbox("Route", list(choices), key="route_choice")]
    milestones = route["milestones"]
    for column, (label, key) in zip(
        st.columns(3),
        [("Preparation complete", "prep"), ("Earliest modeled filing", "apply"),
         ("Projected graduation", "degree")],
    ):
        row = milestones[key]
        column.metric(label, row["term"] or "Needs review")
        column.caption(row["detail"])
    st.caption(milestones["decision"]["detail"])

    st.subheader("Quarter-by-quarter plan")
    st.dataframe([
        {"Quarter": term, "Course": course, "Title": CATALOG["courses"][course]["title"],
         "Why it’s planned": route["reasons"].get(course, "")}
        for term, courses in route["quarters"].items()
        for course in courses
    ], hide_index=True, key="course_route")
    for message in route["messages"]:
        st.caption(message)

with st.expander("Change-of-major requirements"):
    st.dataframe([
        {"Requirement": row["label"], "Status": row["status"], "Details": row["detail"],
         "Source": row["source"]}
        for row in comparison["petition"]
    ], hide_index=True, key="petition_requirements")
