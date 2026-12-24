"""Add AP exam credit in one short form, and show what it's worth.

Scores aren't on a new student's UC Davis record yet, so the planner counts a
qualifying score as expected credit and says so (backend/credits.py). The
awards, unit limits and sources all come from data/credits.v3.json.
"""
from __future__ import annotations

import copy
import re

import pandas as pd
import streamlit as st

from backend import credits
from . import engine, state, words

YEARS = sorted(credits.EXAM_YEARS, reverse=True)
NO_GE = "AP credit doesn't count for GE areas at UC Davis."
# Said once under the table or shown in another column, so not repeated per row.
REPEATED = (r"No UC GPA or GE credit\. See the separate college composition check\.", r"No UC GPA or GE credit\.",
            r"Expected credit: planned as if UC Davis has posted it\. Confirm it posts to your record with an advisor\.",
            r"Course credit for [^.]+\.")


def worth(exams, major=None):
    """Ledger rows for these exams alone, in the order they were entered."""
    _, ledger = credits.normalize(engine.CATALOG, dict(history=[], quarters={}, exams=exams), major)
    return [e for e in ledger["entries"] if e["category"] == "exam"]


def short(detail):
    for pattern in REPEATED:
        detail = re.sub(pattern, "", detail)
    return re.sub(r"\s+", " ", detail).strip() or "—"


def table(rows):
    status = {"earned": "Counts", "expected": "Counts (expected)", "excluded": "No credit",
              "review": "Needs review", "evidence": "Writing only"}
    return pd.DataFrame([{
        "Exam": f"AP {r['name']}",
        "Score": r.get("score"),
        "Credit": status.get(r["status"], r["status"]),
        "Units": r["units"],
        "Counts as": ", ".join(r.get("equivalents") or []) or "—",
        "GE": "None",
        "Notes": short(r["detail"]),
    } for r in rows])


def show(rows, key):
    total = sum(r["units"] for r in rows)
    covered = sorted({c for r in rows if r["units"] or r["status"] in ("earned", "expected")
                      for c in r.get("equivalents") or []})
    line = f"**{total:g} units** of AP credit"
    if covered:
        line += f". You won't need to take {words.join_and(covered)}"
    st.markdown(line + ".")
    st.dataframe(table(rows), hide_index=True, key=key,
                 column_config={"Notes": st.column_config.TextColumn(width="large")},
                 alt="AP exams with the units, UC Davis courses and notes each score earns.")
    st.caption(f"{NO_GE} Scores count once UC Davis posts them to your record; until then the plan treats "
               f"them as expected. Confirm with an advisor. [UC Davis AP chart]({credits.SOURCES['ap']})")


def save(exams):
    """Store the exams and drop any future class the new credit already covers."""
    new = copy.deepcopy(state.plan())
    new["exams"] = exams
    normalized, _ = credits.normalize(engine.CATALOG, new, state.profile().get("major"))
    # Taking a covered class again earns no more units, so the plan doesn't schedule it.
    covered = set(normalized["examCourses"])
    removed = []
    for term, codes in new["quarters"].items():
        for code in codes:
            if code in covered:
                removed.append(f"{code} ({term})")
        new["quarters"][term] = [c for c in codes if c not in covered]
    return state.set_plan(new), removed


@st.dialog("Add AP exam credit", width="large")
def dialog():
    plan = state.plan()
    options = credits.exam_options()
    saved = {e["name"]: e for e in plan.get("exams", [])}
    others = [e for e in plan.get("exams", []) if e["name"] not in options]
    st.caption("Pick each AP exam you took and tap your score. We'll show what it's worth before you save.")
    names = st.multiselect("Which AP exams did you take?", options, default=[n for n in saved if n in options],
                           placeholder="Type an exam, like Calculus AB", key="w_ap_names",
                           select_all=False)  # Else the first choice for "calculus" adds three exams.
    exams, missing = [], []
    for name in names:
        before = saved.get(name, {})
        with st.container(horizontal=True, vertical_alignment="bottom", gap="small"):
            st.markdown(f"**AP {name}**", width="stretch")
            score = st.segmented_control("Score", [1, 2, 3, 4, 5], default=before.get("score"),
                                         key=f"w_ap_score_{name}")
            year = st.selectbox("Year taken", YEARS, key=f"w_ap_year_{name}", width=120,
                                index=YEARS.index(before["year"]) if before.get("year") in YEARS else 0)
        if score is None:
            missing.append(name)
        else:
            exams.append(dict(name=name, score=score, year=year, posted=before.get("posted", False)))
    if exams:
        st.subheader("What you get", anchor=False)
        show(worth(exams, state.profile().get("major")), "w_ap_preview")
    if missing:
        st.caption("Tap a score for " + words.join_and([f"AP {n}" for n in missing]) + ".")
    nothing = not names and not saved
    label = ("Pick an exam first" if nothing else "Save " + words.plural(len(exams), "exam") if exams or not saved
             else "Remove all AP exams")
    if st.button(label, type="primary", icon=":material/check:", disabled=bool(missing) or nothing):
        error, removed = save(exams + others)
        if error:
            st.error(error, icon=":material/error:")
            return
        note = f"Saved {words.plural(len(exams), 'AP exam')}."
        if removed:
            note += " Took " + words.join_and(removed) + " out of your plan, since AP credit covers it."
        st.session_state.flash_ok = note
        st.rerun()


def button(key, kind="secondary"):
    has = bool(state.plan().get("exams"))
    if st.button("Edit AP exam credit" if has else "Add AP exam credit", key=key, type=kind,
                 icon=":material/workspace_premium:"):
        dialog()
