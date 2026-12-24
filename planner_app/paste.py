"""Get class times from a Class Search page the student copies and pastes."""
from __future__ import annotations

import copy
import datetime as dt

import streamlit as st

from backend import class_search
from backend.sections import CLASS_SEARCH

from . import engine, state, words


def entries(found, wanted, today):
    """The pasted sections of the classes in `wanted`, ready to save with the plan."""
    return {code: [{**s, "copied": today.isoformat()} for s in found["courses"][code]] for code in wanted if code in found["courses"]}


def problem(found, term):
    """Why a paste can't be used, or None."""
    if not found["rows"]:
        return ("We couldn't find any classes in that. On the Class Search results page, select everything "
                "(Ctrl+A, or Cmd+A on a Mac), copy it, then paste it here.")
    if found["term"] and found["term"] != term:
        return f"Those are {found['term']} classes. Pick **{words.quarter_name(term)}** under Term on Class Search, search again and copy that page."
    return None


def _was(codes):
    return "was" if len(codes) == 1 else "were"


def summary(found, added, wanted, term):
    """What was added, and what wasn't and why. Sentences for one message."""
    left = [c for c in wanted if c not in added]
    said = []
    if added:
        said.append("Added " + words.join_and([f"{c} ({words.plural(len(x), 'section')})" for c, x in added.items()]) + ".")
    for codes, text in (([c for c in left if c in found["untimed"]], "{} {was} listed without a weekday time."),
                        ([c for c in left if c in found["arranged"]], "{} {was} listed without a CRN. Ask the department for one."),
                        ([c for c in wanted if c in found["unread"]], "We couldn't read some of the times for {}. Check them on Class Search.")):
        if codes:
            said.append(text.format(words.join_and(codes), was=_was(codes)))
    absent = [c for c in left if not any(c in found[k] for k in ("untimed", "arranged", "unread"))]
    if absent:
        them = "it" if len(absent) == 1 else "them"
        said.append(f"{words.join_and(absent)} {_was(absent)}n't on that page. If you searched for {them}, "
                    f"{'it' if len(absent) == 1 else 'they'} may not be offered in {term}.")
    if found["listed"] and found["rows"] < found["listed"]:
        said.append(f"We read {found['rows']} of the page's {found['listed']} rows. Copy the whole page to get the rest.")
    if added and not found["term"]:
        said.append(f"The copy doesn't say which quarter you searched, so check that it was {words.quarter_name(term)}.")
    return " ".join(said)


def card(term, untimed, week, save_week):
    """Three steps to times for every class that has none."""
    many = len(untimed) > 1
    with st.expander(f"Get class times for {words.join_and(untimed)}", icon=":material/content_paste:", expanded=True):
        st.markdown(f"**1.** Open [Class Search ↗]({CLASS_SEARCH}) and pick **{words.quarter_name(term)}** under Term. "
                    + ("Press **multi course search** and paste this list:" if many else "Search for this class:"))
        st.code(", ".join(untimed), language=None, wrap_lines=True)
        st.markdown("**2.** Press **Search**. When the results show, select the whole page (Ctrl+A, or Cmd+A on a Mac) "
                    "and copy it (Ctrl+C or Cmd+C).")
        st.markdown("**3.** Paste it here and press **Add class times**.")
        with st.form(f"paste_{term}_{st.session_state.revision}", border=False):
            text = st.text_area("The copied page", height=120, label_visibility="collapsed", placeholder="Paste the whole page. We only keep the classes in your plan.",
                                key=f"w_paste_{term}_{st.session_state.revision}")
            wrong = st.container()
            if st.form_submit_button("Add class times", type="primary", icon=":material/add:"):
                found = class_search.read_copy(text)
                bad = problem(found, term)
                added = {} if bad else entries(found, untimed, dt.date.today())
                if added:
                    new = copy.deepcopy(week)
                    new["custom"].setdefault(term, {}).update(added)
                    bad = engine.check_week(new)
                if bad or not added:
                    wrong.error(bad or summary(found, {}, untimed, term), icon=":material/error:")
                else:
                    save_week(new, None)
                    st.session_state.flash_ok = summary(found, added, untimed, term)
                    st.rerun()
        st.caption(f"Class Search blocks apps, so we can't get these for you. If {term} isn't under Term yet, its classes haven't been "
                   "posted. The page gives CRNs, times and teachers, but no rooms."
                   + (" If the list doesn't work there, search one class at a time: you can paste as often as you like." if many else ""))
