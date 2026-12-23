"""Advisor meeting: one sheet of questions, the plan and room for notes.

The questions come from what the planner already marks as needing review or an
advisor's confirmation (backend/advising.py). Nothing here is new academic data.
"""
import datetime as dt

import streamlit as st

from backend import advising
from planner_app import engine, progress, state, ui, words

ui.flash()
TITLE = "Get ready for your advisor"
if not state.profile().get("ready"):
    ui.page_head(TITLE, "One sheet with your questions and your plan, to bring to an advising meeting.")
    ui.need_setup()
    st.stop()

profile = state.profile()
plan = state.plan()
evaluation = engine.evaluate(plan, profile)
gpa = engine.gpa(plan, profile)
four = engine.four_year(plan, profile)
done = progress.finish(plan, profile, evaluation)
rows, start = progress.timeline(plan, profile)
today = dt.date.today()
made = f"{today:%a %b} {today.day}, {today.year}"

sheet = advising.gather(evaluation, gpa["problems"], four.get("offerings", {}), done,
                        goal=profile["graduation"], terms=done["quarters"],
                        own=advising.own_questions(state.questions()))
total = advising.count(sheet)

major = words.major_name(profile["major"])
track = engine.tracks_for(profile["major"]).get(profile["tracks"].get(profile["major"]))
if done["complete"] and done["on_time"]:
    finishes = f"{done['last']}, on time"
elif done["complete"]:
    late = engine.TERMS.index(done["last"]) - engine.TERMS.index(profile["graduation"])
    finishes = f"{done['last']}, {words.plural(late, 'quarter')} late"
else:
    finishes = "not finished yet: the plan has gaps"
minor = evaluation.get("minor") or {}
facts = [("Major", major + (f", {track} track" if track else "")),
         *([("Minor", f"{minor['name'].removesuffix(' minor')}, {minor['done']} of {minor['slots']} classes done and "
                      f"{minor['planned']} planned")] if minor.get("slots") else []),
         ("Goal", f"Graduate in {profile['graduation']}"),
         ("Plan finishes", finishes),
         ("GPA", words.gpa_text(gpa["overall"])),
         ("Units", f"{evaluation['ledger']['earned']:g} of {engine.TOTAL_UNITS} earned"),
         ("Next quarter", start)]
plan_rows = []
for row in rows:
    if row["past"] and row["history"]:
        plan_rows.append((row["term"], "done", [f"{h['course']} ({h['grade']})" if h.get("grade") else h["course"]
                                                for h in row["history"]]))
    elif row["codes"]:
        plan_rows.append((row["term"], "planned", row["codes"]))



def download():
    """The sheet as a print-ready page, in the banner so it's the first thing on a phone too."""
    st.download_button("Download my sheet", advising.page(sheet, facts, plan_rows, made=made).encode("utf-8"),
                       file_name=f"advisor-meeting-{today:%Y-%m-%d}.html", mime="text/html",
                       icon=":material/print:", on_click="ignore", type="primary",
                       help="Saves a page you can open in any browser, then print or save as a PDF.")


rest = total - len(sheet["first"])
ui.page_head(TITLE, f"Start with **{words.plural(len(sheet['first']), 'question')}**"
                    + (f", then {rest} more things the app can't be sure about" if rest else "")
                    + ". Bring the sheet to your meeting.", tools=download)


def show(items):
    for item in items:
        link = f" [Source ↗]({item['source']})" if item["source"] else ""
        st.markdown(f"- **{item['title']}**: {item['text']}{link}")


def save_questions():
    error = state.set_questions(st.session_state.w_advisor_questions)
    if error:
        st.session_state.flash = error


left, right = st.columns([3, 2], gap="large")
with left:
    with st.container(border=True, key="card_ask"):
        st.subheader("Ask first", anchor=False)
        st.caption("Bring these up early: meetings are often short.")
        for number, item in enumerate(sheet["first"], 1):
            st.markdown(f"{number}. **{item['title']}**: {item['text']}")
        state.bind("w_advisor_questions", state.questions())
        st.text_area("Your own questions, one a line", key="w_advisor_questions", on_change=save_questions,
                     max_chars=advising.QUESTION_CHARS, height=110,
                     placeholder="Like: Can I take a lighter load next spring?",
                     help=f"Up to {advising.QUESTION_LINES} questions. They're saved with your plan.")
    sections = [(f"Coming up: {' and '.join(t for t, _ in sheet['soon'])}", sheet["soon"],
                 ":material/event:", "Classes in your next quarters that the app couldn't fully check."),
                ("Exam credit to confirm", [(None, sheet["credit"])], ":material/school:",
                 "Exam scores count once UC Davis posts them to your record."),
                ("Degree rules the app can't check", [(None, sheet["rules"])], ":material/rule:",
                 "Rules that depend on records or choices this app can't see."),
                ("Later quarters", sheet["later"], ":material/update:",
                 "Worth a look now, so there are no surprises later.")]
    for label, groups, icon, why in sections:
        count = sum(len(items) for _, items in groups)
        if not count:
            continue
        with st.expander(f"{label} ({count})", icon=icon):
            st.caption(why)
            for sub, items in groups:
                if sub:
                    st.markdown(f"**{sub}**")
                show(items)

with right, st.container(border=True, key="card_sheet"):
    st.subheader("Your sheet", anchor=False)
    st.markdown("**Download my sheet** (at the top) puts everything on this page on paper: a box to check off "
                "each item, your plan by quarter and room for notes. What to ask first comes first; the rest "
                "follows in smaller print.")
    st.caption("Open the file, then click **Print or save as PDF**.")
    with st.popover("Copy as text", icon=":material/content_copy:", width="stretch"):
        st.caption("Paste it into an email or an appointment note, so your advisor can look before you meet.")
        st.code(advising.text(sheet, facts, plan_rows, made=made), language=None, wrap_lines=True)
    st.caption("Each item keeps the app's own words and source. This isn't an official degree audit, so "
               "anything here can change once an advisor looks. Book with your major or college advising "
               "office.")
    st.caption("Why bother: in a randomized study, CUNY's ASAP program raised three-year graduation from 22% "
               f"to 40% ([MDRC, 2015]({advising.MDRC})). ASAP pairs advising with tutoring, career help and "
               "money for school, so a sheet alone won't do that. It helps you use the meeting well.")
