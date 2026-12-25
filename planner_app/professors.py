"""Your professors: who teaches the classes you're signing up for, and who else you could pick."""
from __future__ import annotations

import datetime as dt

import streamlit as st

from backend import professors, ratings
from backend.sections import REAL_OFFERINGS
from backend.year import merged, year_of

from . import engine, experts, state, words


def _times(bundle):
    return "; ".join(f"{m.get('kind', '')} {words.days_text(m['days'])} {words.minutes_text(m['start'])}–"
                     f"{words.minutes_text(m['end'])}" if m.get("days") and m.get("start") is not None
                     else f"{m.get('kind', '')} time not posted" for m in bundle["meetings"])


def _last(name):
    """A short name for buttons: "Zhang" for "Melissa Zhang" or a typed-in "Zhang, Melissa"."""
    return ratings.last_name(name)


def difficulty(name, where):
    """A box for the difficulty the student saw on RateMyProfessors, saved in their own plan."""
    saved = state.difficulty().get(name)
    key = f"w_difficulty_{where}_{name}"
    state.bind(key, saved["score"] if saved else None)
    # value=None so an emptied box means "no number", not the lowest one.
    st.number_input(f"Difficulty you saw for {_last(name)} (1 easy, 5 hard)", professors.LOW, professors.HIGH, value=None,
                    step=0.1, format="%.1f", key=key, placeholder="Like 3.2",
                    on_change=lambda: state.set_difficulty(name, st.session_state[key]))
    if saved:
        day = dt.date.fromisoformat(saved["on"])
        st.caption(f"You entered {saved['score']:.1f} from RateMyProfessors on {day:%b} {day.day}, {day.year}.")


def _notes(name, courses, term):
    """Markdown lines for what the app knows from their class pages."""
    lines = []
    for item in professors.notes(engine.professors().get(name), courses, term):
        text = f"**From their {item['course']} page, {item['term']}:** {item['summary']}"
        if item.get("grading"):
            text += f" **Grading:** {item['grading']}"
        if item["older"]:
            text += " :gray[This quarter may be different.]"
        lines.append(f"- {text} [Source ↗]({item['source']})")
    return lines


def _rating_button(name, code, where):
    link = engine.rmp_link(name, code)
    st.link_button(f"See {_last(name)} on RateMyProfessors", link["url"], icon=":material/open_in_new:",
                   key=f"rmp_{where}_{name}")
    st.caption({"profile": "Opens their ratings and difficulty. ", "likely": "**A likely match, not a checked profile.** "}
               .get(link["status"], "**A search, not a checked profile.** ") + link["note"])


def _mine(row, term):
    """One of the student's own professors."""
    name, sections = row["name"], row["sections"]
    courses = [b["course"] for b in sections]
    department = engine.professors().get(name, {}).get("department")
    left, right = st.columns([3, 2], gap="medium")
    with left:
        with st.container(horizontal=True, gap="small", vertical_alignment="center"):
            experts.button(name, courses[0].split()[0], "mine")
            if department:
                st.markdown(f":gray[{department}]")
        lines = []
        for b in sections:
            crn = f" (CRN {b['crn']})" if b.get("crn") else ""
            source = f" · [Posted class list ↗]({b['source']})" if str(b.get("source") or "").startswith("https://") else ""
            lines.append(f"{b['course']} {words.course_title(b['course'])} · section {b['id']}{crn}  \n"
                         f":gray[{_times(b)}]{source}")
        st.markdown("  \n".join(lines))
        also = [f"{c} ({t})" for c, t in engine.instructors().get(name, []) if (c, t) not in {(c, term) for c in courses}]
        found = _notes(name, courses, term)
        if also:
            found.append("- **Also teaching:** " + ", ".join(also))
        st.markdown("\n".join(found) if found else ":gray[We don't have notes from their class pages.]")
    with right:
        _rating_button(name, courses[0], "mine")
        difficulty(name, "mine")


def _compare(course, chosen, bundles, blocked, term):
    """The other professors teaching one of the student's classes."""
    rows = professors.others(course, chosen, bundles, blocked)
    if not rows:
        return
    mine = [n for n in (professors.named(b) for b in chosen if b["course"] == course) if n]
    with st.expander(f"Who {'else ' if mine else ''}teaches {course}? {words.plural(len(rows), 'professor')}",
                     icon=":material/group:"):
        best = professors.easiest(mine + [r["name"] for r in rows], state.difficulty())
        if best:
            st.markdown(f":material/trending_down: Lowest difficulty you've noted for {course}: **{best[0]}**, {best[1]:.1f}.")
        for row in rows:
            left, right = st.columns([3, 2], gap="medium")
            with left:
                sections = words.plural(row["sections"], "section")
                if chosen:
                    sections += (f", {row['fit'] if row['fit'] < row['sections'] else 'all'} fit your week" if row["fit"] else
                                 ", none fit your week")
                with st.container(horizontal=True, gap="small", vertical_alignment="center"):
                    experts.button(row["name"], course.split()[0], f"else_{course}")
                    st.markdown(f":gray[{sections}]")
                if found := _notes(row["name"], [course], term):
                    st.markdown("\n".join(found))
            with right:
                _rating_button(row["name"], course, course)
                difficulty(row["name"], course)
        if len(set(mine)) + len(rows) > 1:  # The picker needs two names to choose from.
            st.caption(f"To switch, choose a name in **Professor you want for {course}** on the Weekly schedule page.")


def card(term, courses, chosen, sections, blocked, start):
    """The section itself. `chosen` is the schedule you picked; `sections` is {course: every section this quarter}."""
    posted = [c for c in courses if any(professors.named(b) for b in sections.get(c, []))]
    if not posted and term != start:
        return  # Nothing is posted for a later quarter yet.
    with st.container(border=True, key="card_professors"):
        st.subheader("Your professors", anchor=False)
        st.caption(f"Who teaches the {term} classes you're signing up for. Ratings live on RateMyProfessors' own site: "
                   "open it, then type the difficulty here to compare. Press a name for their papers and grants.")
        found, unlisted = professors.roster(chosen)
        for row in found:
            _mine(row, term)
        if unlisted:
            st.markdown("**Not announced yet:** " + ", ".join(f"{b['course']} section {b['id']}" for b in unlisted) + ".")
        for course in posted:
            _compare(course, chosen, sections[course], blocked, term)
        unknown = [c for c in courses if c not in posted and c not in {b["course"] for b in unlisted}]
        if unknown:
            st.markdown(f":material/help: **We don't know who teaches {words.join_and(unknown)}.** We don't have "
                        f"{'its' if len(unknown) == 1 else 'their'} sections. Get the times and "
                        "names under **Get class times** on Weekly schedule.")
        st.caption("Class-page notes come from the professor's own or department pages and can be out of date. We don't copy "
                   "RateMyProfessors' ratings. Numbers you type are saved only in your plan.")


def next_quarter(plan, profile):
    """The same section for the next quarter, with the schedule saved on Weekly schedule."""
    week, term = state.week(), engine.start_term(plan, profile["summers"])
    fall = year_of(term)
    summer = profile["summers"] or bool(plan["quarters"].get(f"Summer {int(fall.split()[1]) + 1}"))
    rows = engine.year_schedule(plan["quarters"], week, fall, summer)["terms"]
    row = next((r for r in rows if r["term"] == term and r["courses"]), None)
    if not row:
        return
    options = row["options"]
    chosen = options[min(week["picks"].get(term, 0), len(options) - 1)]["bundles"] if options else []
    card(term, row["courses"], chosen, merged(term, REAL_OFFERINGS, week["custom"]), week["blocked"], term)
