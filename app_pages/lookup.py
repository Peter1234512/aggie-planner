import streamlit as st

from backend import breadth, course_ratings
from planner_app import engine, experts, professors, sharing, state, ui, words

FEW = 6  # A quarter with more sections than this starts closed.

ui.begin()
ui.page_head("Look up", "Find any UC Davis class or professor, with prerequisites, sections and RateMyProfessors links.")

kind = st.segmented_control("What are you looking for?", ["Classes", "Professors"], default="Classes",
                            required=True, key="w_lookup_kind")
profile = state.profile()
plan = state.plan()
start = engine.start_term(plan, profile["summers"])


def rmp_button(name, code=None, key=None):
    """The one RateMyProfessors link for a professor: a checked profile, or a UC Davis search."""
    link = engine.rmp_link(name, code)
    if link["url"]:
        st.link_button(link["label"], link["url"], icon=":material/open_in_new:", help=link["note"])


if kind == "Classes":
    code = ui.course_picker("Search classes", "w_lookup_class")
    if not code:
        st.caption("Try STA 35A, MAT 21B or a word like ocean.")
        st.stop()
    course = engine.course(code)
    st.header(f"{code} · {course.get('title', '')}", anchor=False)
    areas = [words.area_name(a) for a in breadth.designations(code, start)]
    where = state.planned_term(code)
    units = course.get("unitsText") or course.get("units") or "—"
    st.markdown(f"**{units} units** · GE: {', '.join(areas) if areas else 'none'} · "
                + (f"in your plan for **{where}**" if where else "not in your plan yet"))
    rated = state.course_ratings().get(code)
    if rated:
        st.markdown(f":material/speed: You rated it **{course_ratings.label(rated['score'])}** on {words.day_year(rated['on'])}.")
    elif any(r["course"] == code and r["state"] == "done" for r in course_ratings.classes(plan["history"])):
        st.page_link("app_pages/ratings.py", label="You finished this class. Rate how hard it was", icon=":material/speed:")
    if sharing.ready():
        said = sharing.words_for(code)
        st.markdown(f":material/groups: How hard students say it is: **{said}**", help=sharing.FROM)
        many = sum(row[4] for row in sharing.everyone() if row[0] == code and row[3])
        if many:
            st.page_link("app_pages/everyone.py", label=f"See {'the 1 rating' if many == 1 else f'all {many} ratings'} so far",
                         icon=":material/groups:", query_params={"class": code})
    st.markdown("**Before you take it:** " + (course.get("prerequisiteText") or "Nothing"))
    if not where:  # Before the sections: a big class lists dozens of them.
        with st.container(horizontal=True, vertical_alignment="bottom"):
            term = st.selectbox("Add it to", words.future_terms(start, profile["summers"]), key="w_lookup_term")
            if st.button("Add to my plan", icon=":material/add:", type="primary"):
                ui.show_message(state.add_class(code, term), f"Added {code} to {term}.")
                st.rerun()
    if course.get("creditLimit"):
        st.caption(course["creditLimit"])
    if course.get("source"):
        st.caption(f"[See it in the UC Davis catalog]({course['source']})")

    offered = engine.sections(code)
    if offered:
        for term, bundles in offered.items():
            lines = []
            for b in bundles:
                who = b.get("instructor") or "TBA"
                meets = "; ".join(f"{m['kind']} {words.days_text(m['days'])} "
                                  f"{words.minutes_text(m['start'])}–{words.minutes_text(m['end'])}"
                                  if m.get("days") and m.get("start") is not None else f"{m['kind']} TBA"
                                  for m in b["meetings"])
                link = engine.rmp_link(who, code)
                rmp = f" · [{link['label']} ↗]({link['url']})" if link["url"] else ""
                lines.append(f"- **{b['id']}** · {meets} · {who}{rmp}")
            # A long list starts closed, so the next quarter isn't screens away.
            with st.expander(f"{term}: {words.plural(len(lines), 'section')}", expanded=len(lines) <= FEW, icon=":material/groups:"):
                st.markdown("\n".join(lines))
                if names := sorted({who for b in bundles if (who := b.get("instructor") or "TBA") != "TBA"}):
                    st.markdown("**Their research.** Press a name to see their papers and grants.")
                    with st.container(horizontal=True, gap="small"):
                        for who in names:
                            experts.button(who, code.split()[0], f"class_{term}")
        st.caption("A profile link means we checked it's the same person. A link with a full name is a likely match "
                   "for a class list that only gives an initial: check it's them. Other links search "
                   "RateMyProfessors for the name at UC Davis. We don't copy ratings into this app.")
        ui.class_search_note({t: [{**b, "course": code} for b in x] for t, x in offered.items()})
    else:
        st.caption("We don't have section times for this class yet. Check Schedule Builder.")
else:
    teaching = engine.instructors()
    known = engine.professors()
    query = st.text_input("Professor's name", placeholder="Type a name, a department like math, or a class",
                          type="search", key="w_lookup_prof_query")
    matches = engine.search_professors(query)
    if query.strip() and not matches:
        st.caption(f"No matches for “{query.strip()}”. Try a last name, or a class like MAT 21B. We only have "
                   "section lists for some subjects, so you can still search RateMyProfessors for anyone at "
                   "UC Davis:")
        rmp_button(query.strip())
    if not matches:
        if not query.strip() and profile.get("ready"):
            professors.next_quarter(plan, profile)
        st.stop()

    def who(n):
        codes = list(dict.fromkeys(c for c, _ in teaching.get(n, [])))
        return " · ".join(x for x in (n, known.get(n, {}).get("department", ""), ", ".join(codes[:3])) if x)

    name = st.selectbox("Matching professors", matches, key=f"w_lookup_prof_{query}", label_visibility="collapsed",
                        format_func=who)
    info = known.get(name, {})
    st.header(name, anchor=False)
    if info.get("department"):
        st.caption(info["department"])
    rows = teaching.get(name, [])
    with st.container(horizontal=True):
        experts.button(name, rows[0][0].split()[0] if rows else None, "lookup", "See papers and grants")
        rmp_button(name, rows[0][0] if rows else None)
    st.caption(engine.rmp_link(name, rows[0][0] if rows else None)["note"])
    with st.container(width=320):
        professors.difficulty(name, "lookup")
    if rows:
        st.markdown("**Teaching:** " + ", ".join(f"{c} ({t})" for c, t in rows))
    for item in info.get("evidence", []):
        st.markdown(f"**{item['course']}, {item['term']}**  \n{item['summary']}")
        st.caption((f"Grading: {item['grading']} · " if item.get("grading") else "") + f"[Source]({item['source']})")
