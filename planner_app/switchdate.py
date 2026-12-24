"""When you'll have switched majors: the date, the steps to it, what holds it back and what would make it sooner."""
from __future__ import annotations

import streamlit as st

from backend import milestones, routes

from . import engine, state, ui, words

REVIEW = ":orange-badge[needs review]"
LOTTERY = engine.DS  # Its spots are drawn at random, so an application is never a sure thing.
FASTER = {"summer": "take summer classes", "units": "take 17 units a quarter",
          "both": "take summer classes and 17 units a quarter", "order": "take your classes in another order"}


def short_name(major):
    """Computer Science, or the full name when another major has the same title."""
    titles = [m.get("title") for m in engine.CATALOG["majors"].values()]
    title = engine.CATALOG["majors"][major].get("title")
    return title if title and titles.count(title) == 1 else words.major_name(major)


def _source(major):
    if major in routes.CHANGE:
        return routes.CHANGE[major].get("ask", routes.CHANGE[major]["source"])
    key = ("lottery" if major == LOTTERY else "statistics" if major in routes.STATS else
           "department" if major in milestones.CS else "engineering")
    return routes.SOURCES[key]


def headline(major, dates):
    """The answer in one line."""
    apply, name = (dates or {}).get("apply") or {}, short_name(major)
    if not apply.get("term"):
        return f"**We can't give you a date for {name} yet.** {apply.get('detail') or 'Ask an advisor.'}"
    maybe = "if you're picked" if major == LOTTERY else "if you're approved"
    return f"**You could be in {name} by {apply['term']}**, {maybe}."


def steps(major, dates):
    """Prep -> apply -> in the major -> graduate, each with its quarter."""
    prep, apply, degree = (dates.get(k) or {} for k in ("prep", "apply", "degree"))
    if not apply.get("term"):
        return ""
    ready = "done" if prep.get("status") == "completed" else prep.get("term") or "not known yet"
    parts = [f"Finish your prep: **{ready}**", f"Apply: **{apply['term']}**",
             f"In the major: **{apply['term']}** at the earliest", f"Graduate: **{degree.get('term') or 'not known yet'}**"]
    return " → ".join(parts)


def caveat(major):
    """How sure the date is, with the department's page."""
    if major == LOTTERY:
        why = "Data Science picks students at random from everyone who applies and qualifies, so you may need more than one try."
    else:
        why = "We know when you could apply, not how long approval takes."
        if engine.switch_unchecked(major):
            why = ("We couldn't check this department's rules for changing majors, so we used the prep classes in the catalog. "
                   "It may ask for something else.")
    return f"This date is an estimate. {REVIEW} {why} [Ask the department ↗]({_source(major)})"


def holding(chain):
    """What decides the date: the last prep class and the ones it waits on."""
    if not chain:
        return ""
    seasons = [c for c in chain if c["only"]]
    if seasons:
        said = [f"**{c['course']}** ({c['only'].lower()} only)" for c in seasons]
        return "**What's holding the date back:** " + ", then ".join(said) + ". This app plans each of those in just one season a year."
    codes = [f"**{c['course']}**" for c in chain]
    if len(codes) == 1:
        return f"**What's holding the date back:** {codes[0]}, your last prep class, in {chain[-1]['term']}."
    return "**What's holding the date back:** " + ", then ".join(codes) + ". Each one needs the one before it."


def faster(found, asked=True):
    """What would bring the date closer, or that the usual changes don't."""
    if found:
        said = [f"{FASTER[name]} and you could apply in **{term}**" for name, term in found]
        return "**What would make it faster:** " + "; or ".join(said) + ". Check that the classes are offered."
    return "Summer classes or 17 units a quarter wouldn't make it sooner." if asked else ""


def ask_first(major, apply, soonest):
    """The 36 series, as a question for the department. It's never the plan: those seats are for computing majors."""
    if not soonest:
        return ""
    n = engine.quarters_between(soonest, apply)
    return (f"**Worth asking:** you've finished ECS 36A. If the Computer Science department lets you take ECS 36B and 36C, "
            f"you could apply in **{soonest}**, {n} quarter{'' if n == 1 else 's'} sooner. A student in your major may not get a seat, so "
            f"your plan uses ECS 32B, 32C and 34. {REVIEW} [Ask the department ↗]({routes.SOURCES['department']})")


def card(major, dates, chain):
    """The first thing on Switch major: the date, how you get there and how sure it is.

    Returns the spot for what would make it faster (fill_faster), which takes longer to work out.
    """
    with st.container(border=True, key="card_switch_date"):
        st.header(headline(major, dates).replace("**", ""), anchor=False)
        lines = [steps(major, dates)]
        if lines[0]:
            lines.append(holding(chain))
        st.markdown("\n\n".join(x for x in lines if x))
        spot = st.empty()
        st.caption(caveat(major))
        in_new_major(major, "switch")
    return spot


def fill_faster(spot, major, dates, sooner, ask36=None):
    """The last lines of the card, once they're known."""
    if steps(major, dates):
        lines = [faster(sooner), ask_first(major, dates["apply"]["term"], ask36)]
        spot.markdown("\n\n".join(x for x in lines if x))
    else:
        spot.empty()


def in_new_major(major, where):
    """Until this is pressed, the plan is for someone still applying."""
    if state.profile().get("now") and state.profile()["major"] == major:
        if st.button("I'm in the new major now", icon=":material/how_to_reg:", key=f"in_new_major_{where}",
                     help="Press this once UC Davis has approved your switch. Until then we plan your classes as a "
                          f"{words.major_name(state.profile()['now'])} student."):
            ui.show_message(state.in_new_major(), f"Your plan is now for a {words.major_name(major)} student.")
            state.forget_widgets()
            st.rerun()


def plan_line(profile, found):
    """The same date in one line on Graduation plan."""
    if not profile.get("now"):
        return
    major, dates = profile["major"], (found or {}).get("dates") or {}
    with st.container(border=True, key="card_switch_date"):
        st.markdown(f":material/event_available: {headline(major, dates)}  \n{steps(major, dates)}".rstrip())
        if found and found["needed"]:
            st.markdown(f":material/error: These prep classes aren't in your plan yet: {words.codes(found['needed'])}.")
        now = words.major_name(profile["now"])
        st.caption(f"{caveat(major) + ' ' if found else ''}You're still in {now}, so we plan classes a {now} student can take.")
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            in_new_major(major, "plan")
            st.page_link("app_pages/switch.py", label="Steps to switch", icon=":material/checklist:")
