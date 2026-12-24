import streamlit as st

from backend import course_ratings
from planner_app import sharing, state, ui, words

ui.begin()
ratings = state.course_ratings()
rows = course_ratings.classes(state.plan()["history"])
told = course_ratings.summary(rows, ratings)


def answer():
    if not told["total"]:
        return "Rate how hard your classes were, once you finish them."
    if not told["rated"]:
        return f"You've finished **{words.plural(told['total'], 'class', 'classes')}**. How hard were they?"
    return f"You've rated **{told['rated']} of the {words.plural(told['total'], 'class', 'classes')}** you finished."


def names(codes):
    """Up to three classes with their names."""
    said = "  \n".join(f"**{c}** {words.course_title(c)}" for c in codes[:3])
    return said + (f"  \nand {len(codes) - 3} more" if len(codes) > 3 else "")


ui.page_head("Course ratings", answer())

shares = sharing.ready()
if not rows:
    if shares and sharing.mine()["on"]:
        sharing.card()  # So ratings shared from a plan that's gone can still be taken back.
    st.info("Your classes come from My grades. Add the ones you've taken there first.", icon=":material/grade:")
    st.page_link("app_pages/grades.py", label="Go to My grades", icon=":material/arrow_forward:")
    st.stop()

if told["easiest"]:
    st.header("Easiest and hardest", anchor=False)
    left, right = st.columns(2)
    for where, title, codes, score in ((left, "Easiest", told["easiest"], told["low"]), (right, "Hardest", told["hardest"], told["high"])):
        with where.container(border=True, key=f"card_{title.lower()}", height="stretch", gap="small"):
            st.subheader(title, anchor=False)
            st.markdown(names(codes))
            st.caption(f"You rated {'it' if len(codes) == 1 else 'them'} {course_ratings.label(score)}.")
elif told["rated"] > 1:
    st.caption(f"You rated them all {course_ratings.label(told['low'])}.")
elif told["rated"]:
    st.caption("Rate one more to see your easiest and hardest.")

if shares:
    sharing.card()
students = sharing.averages()
st.header("Your classes", anchor=False)
share = sharing.mine()
st.caption("1 is very easy and 5 is very hard. " + (
    "Your ratings are saved only with your plan. Nobody else sees them." if not shares or not share["on"] else
    "Other students see each rating you share, but not your name." if share["open"] else
    "Other students see only the average, once 5 students rate a class."))
if any(r["course"] in students for r in rows):
    st.caption(f"**What students say:** {sharing.FROM}")


def save(code, key):
    ui.show_message(state.set_course_rating(code, st.session_state[key]))


for row in rows:
    code, rated = row["course"], ratings.get(row["course"])
    with st.container(border=True, key=f"card_rate_{code}"):
        about, asked = st.columns([2, 3], vertical_alignment="center")
        when = " · ".join(filter(None, [row["term"], "Taking it now" if row["state"] == "now" else words.grade_label(row["grade"])]))
        about.markdown(f"**{code}** {words.course_title(code)}  \n:gray[{when}]" + (
            f"  \n:gray[Students say {sharing.words_for(code, students)}]" if code in students else ""))
        if row["state"] != "done":
            asked.caption("Rate it when it's over." if row["state"] == "now" else "You didn't finish this one, so there's nothing to rate yet.")
            continue
        key = f"w_rate_{code}"
        state.bind(key, rated["score"] if rated else None)
        with asked:
            # Pills wrap on a phone, so "5 Very hard" is never hidden off to the side.
            st.pills(f"How hard was {code}?", list(course_ratings.SCALE), format_func=course_ratings.label, key=key, on_change=save,
                     args=(code, key), wrap=True)
            if rated:
                with st.container(horizontal=True, vertical_alignment="center", gap="small"):
                    st.caption(f"Rated on {words.day_year(rated['on'])}.", width="content")
                    if st.button("Clear", key=f"rate_clear_{code}", type="tertiary", icon=":material/close:",
                                 help=f"Take back your rating of {code}"):
                        ui.show_message(state.set_course_rating(code, None))
                        st.rerun()
