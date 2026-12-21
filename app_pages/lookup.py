import pandas as pd
import streamlit as st

from backend import breadth
from planner_app import engine, state, ui, words

ui.flash()
st.title("Look up", anchor=False)
st.caption("Find any UC Davis class or professor.")

kind = st.segmented_control("What are you looking for?", ["Classes", "Professors"], default="Classes",
                            required=True, key="w_lookup_kind")
profile = state.profile()
plan = state.plan()
start = engine.start_term(plan, profile["summers"])


def rating_text(r):
    if not r:
        return "No rating."
    if r["status"] == "found" and r["rating"] is not None:
        parts = [f"★ {r['rating']:.1f} of 5", words.plural(r["count"], "rating")]
        if r["difficulty"] is not None:
            parts.append(f"difficulty {r['difficulty']:.1f} of 5")
        if r["again"] is not None:
            parts.append(f"{r['again']}% would take again")
        return " · ".join(parts) + f" · [See reviews]({r['url']})"
    if r["status"] == "found":
        return f"No ratings yet. [See profile]({r['url']})"
    return f"{r['note']} [Search Rate My Professors]({r['url']})"


if kind == "Classes":
    code = ui.course_picker("Search classes", "w_lookup_class")
    if not code:
        st.caption("Try STA 35A, MAT 21B or a word like ocean.")
        st.stop()
    course = engine.course(code)
    st.subheader(f"{code} · {course.get('title', '')}", anchor=False)
    areas = [words.area_name(a) for a in breadth.designations(code, start)]
    with st.container(horizontal=True):
        st.metric("Units", course.get("unitsText") or course.get("units") or "—", border=True)
        st.metric("Counts for GE", ", ".join(areas) if areas else "None", border=True)
        where = state.planned_term(code)
        st.metric("In your plan", where or "Not yet", border=True)
    st.markdown("**Before you take it:** " + (course.get("prerequisiteText") or "Nothing"))
    if course.get("creditLimit"):
        st.caption(course["creditLimit"])
    if course.get("source"):
        st.caption(f"[See it in the UC Davis catalog]({course['source']})")

    offered = engine.sections(code)
    if offered:
        names = {b.get("instructor") for bundles in offered.values() for b in bundles}
        ratings = engine.ratings(names)
        for term, bundles in offered.items():
            st.markdown(f"**{term} sections**")
            st.dataframe(pd.DataFrame([{
                "Section": b["id"],
                "Professor": b.get("instructor") or "TBA",
                "Meets": "; ".join(f"{m['kind']} {words.days_text(m['days'])} "
                                   f"{words.minutes_text(m['start'])}–{words.minutes_text(m['end'])}"
                                   if m.get("days") and m.get("start") is not None else f"{m['kind']} TBA"
                                   for m in b["meetings"]),
                "Rating": (lambda r: f"{r['rating']:.1f} of 5" if r and r.get("rating") is not None else "—")(
                    ratings.get(b.get("instructor"))),
            } for b in bundles]), hide_index=True, alt=f"{code} sections in {term}")
    else:
        st.caption("We don't have section times for this class yet. Check Schedule Builder.")

    if not where:
        with st.container(border=True, horizontal=True, vertical_alignment="bottom"):
            term = st.selectbox("Add it to", words.future_terms(start, profile["summers"]), key="w_lookup_term")
            if st.button("Add to my plan", icon=":material/add:", type="primary"):
                ui.show_message(state.add_class(code, term), f"Added {code} to {term}.")
                st.rerun()
else:
    teaching = engine.instructors()
    known = engine.professors()
    everyone = sorted(set(teaching) | set(known))
    query = st.text_input("Professor's name", placeholder="Type a first or last name", type="search",
                          key="w_lookup_prof_query")
    matches = [n for n in everyone if all(w in n.lower() for w in query.lower().split())] if query.strip() else []
    if query.strip() and not matches:
        st.caption("We only list professors teaching math and a few other subjects right now. "
                   "Search Rate My Professors directly:")
        st.link_button("Search Rate My Professors", engine.rmp.search_url(query.strip()),
                       icon=":material/open_in_new:")
    if not matches:
        st.stop()
    name = st.selectbox("Matching professors", matches, key=f"w_lookup_prof_{query}", label_visibility="collapsed")
    info = known.get(name, {})
    st.subheader(name, anchor=False)
    if info.get("department"):
        st.caption(info["department"])
    st.markdown(rating_text(engine.ratings([name]).get(name)))
    rows = teaching.get(name, [])
    if rows:
        st.markdown("**Teaching:** " + ", ".join(f"{c} ({t})" for c, t in rows))
    for item in info.get("evidence", []):
        with st.container(border=True):
            st.markdown(f"**{item['course']}, {item['term']}**")
            st.write(item["summary"])
            if item.get("grading"):
                st.caption(f"Grading: {item['grading']}")
            st.caption(f"[Source]({item['source']})")
