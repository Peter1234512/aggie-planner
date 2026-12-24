"""Replace a GE, and "What do you like?": the picker, its warnings, and the preview. likes.py has the answers."""
from __future__ import annotations

import streamlit as st

from backend import breadth, ge_likes
from backend.sections import REAL_OFFERINGS

from . import engine, likes, progress, sharing, state, ui, words
from .engine import CATALOG, TERMS

OPEN = "ge_liking"
TOPICS, WORDS, INTRO, EASY, EASIEST = "w_like_topics", "w_like_words", "w_like_intro", "w_like_easy", "w_like_easiest"
GUESS = "GE labels after Summer 2027 are a guess from this year's catalog. Check each new catalog."


# ---- One class: the picker

def _fills(code, term):
    """What a class counts for in a quarter: its GE types and the history rule."""
    names = [words.area_name(a) for a in engine.ge_areas(code, term)]
    return names + (["American History & Institutions"] if code in breadth.HISTORY else [])


def _details(row, term):
    """The gray line under a class: units, what it counts for, and what's worth knowing."""
    code = row["course"]
    parts = [words.unit_count(words.units(code)), words.join_and(_fills(code, term)) or "no GE"]
    if code in (said := sharing.averages()):
        parts.append(f"students say {sharing.words_for(code, said)}")
    if row.get("like") and row["like"] != ge_likes.EASIEST:
        parts.append(f":orange[you like {ge_likes.label(row['like']).lower() if row['like'] in ge_likes.TOPICS else row['like']}]")
    if not row["open"]:
        parts.append("has prerequisites")
    if not row["fits"]:
        parts.append(f":red[{', '.join(row['opens']) or 'leaves a degree rule open'}]")
    return " · ".join(parts)


def show_check(found, plan, term, new):
    """Every problem in plain words, then the quarter's units and the finish."""
    for text in found["problems"]:
        st.markdown(f":red[:material/error:] {text}")
    for row in found["limits"]:
        ui.unit_line(row["term"], row["before"], row["after"])
    if found["complete"]:
        st.markdown(f":green[:material/check_circle:] Everything stays covered. You'd {'still ' if found['was_complete'] else ''}finish in "
                    f"**{found['last']}**{', on time' if found['on_time'] else ''}.")
    elif found["was_complete"]:
        st.markdown(f":red[:material/schedule:] You couldn't finish in **{found['last']}** until this is fixed.")
    elif not found["problems"]:
        st.markdown(":green[:material/check_circle:] This doesn't open anything new. Your plan still has other gaps.")
    if found["unposted"]:
        st.caption(f"{new} isn't in the posted {term} classes, so it may not be offered then. Check Schedule Builder.")
    for text in found["ask"]:
        st.markdown(f":orange[:material/help:] Check first: {text}")


def _fix(plan, profile, code, new, found, only_key, query_key):
    """The fixes that work: another class that covers it, or one more class. Returns the extra class to add, if chosen."""
    if not found["problems"] or not (found["opened"] or found["short"]):
        return None
    names = list(dict.fromkeys(name for _, name in found["opened"]))
    names = [n for n in names if n != likes.NAMES["ge-topical"]] or names
    extra = likes.extra_class(plan, profile, code, new, state.ge_likes())
    covering = likes.options(plan, profile, code, "", state.ge_likes())[0]
    if not extra and not covering:
        return None
    st.markdown("**This would fix it:**")
    chosen = None
    if extra:
        added, when = extra
        key = f"w_rep_extra_{code}_{new}"
        if st.checkbox(f"Add a {words.units(added):g}-unit class too: **{added}** {words.course_title(added)} in {when}", key=key):
            chosen = extra
    if covering:
        what = f"also counts for {words.join_and(names)}" if names else "keeps you at 180 units"

        def show():
            st.session_state[only_key], st.session_state[query_key] = True, ""

        st.button(f"Pick a class that {what}", icon=":material/build:", key=f"rep_only_{code}", on_click=show)
    return chosen


def _instead(plan, profile, code, only_key, query_key):
    """Classes that do work, one press each. Shown when the picked one opens something that one more class can't fix."""
    works = [r["course"] for r in likes.options(plan, profile, code, "", state.ge_likes())[0]][:4]
    if not works:
        return

    def pick(other):
        st.session_state[query_key] = ""
        st.session_state[f"w_rep_pick_{code}__True"] = other

    st.markdown("**These work instead:**")
    for other in works:
        st.button(f"{other} {words.course_title(other)}", key=f"rep_works_{code}_{other}", icon=":material/check:", on_click=pick, args=(other,))


def body(code, term, areas=(), more=None, save=None, rule=""):
    """The picker inside a dialog. more: a button's label for other changes, shown on the Graduation plan.

    save: on Pick GEs, the function that saves. It never saves a swap that opens something, so there's no Replace anyway:
    the main button adds the class that fixes it, or the picker shows classes that work. rule: what can go here.
    """
    plan, profile, liked = state.plan(), state.profile(), state.ge_likes()
    need = likes.covers(plan, profile, code)
    names = list(dict.fromkeys(name for _, name in need))
    names = [n for n in names if n != likes.NAMES["ge-topical"]] or names
    if save:
        st.markdown(f"**{rule}** " + ("Those come first." if names else "Pick one you like."))
    elif names:
        st.markdown(f"Your plan needs it for **{words.join_and(names)}**. Classes that keep everything covered come first.")
    else:
        st.markdown((f"We picked it for {words.join_and([words.area_name(a) for a in areas])}. " if areas else "") +
                    f"Your GEs are covered without it, so pick anything you like. Its {words.unit_count(words.units(code))} still count "
                    "toward 180.")
    query_key, only_key = f"w_rep_query_{code}", f"w_rep_only_{code}"
    query = st.text_input("Search any class", placeholder="Try music, wine or VEN 3", type="search", key=query_key,
                          help="Searches every UC Davis class. Leave it empty to see classes that fit best.")
    only = st.toggle("Only classes that keep everything covered", key=only_key) if query.strip() else True
    good, rest, taken = likes.options(plan, profile, code, query, liked, only)
    rows = good + ([] if only else rest)
    if taken:
        st.caption(". ".join(f"{r['course']}: {words.first_lower(r['status'])}" for r in taken) + ".")
    pick = None
    if rows:
        by_code = {r["course"]: r for r in rows}
        with st.container(height=300 if len(rows) > 5 else "content", border=False):
            pick = st.radio("Classes", list(by_code), key=f"w_rep_pick_{code}_{query}_{only}", index=None,
                            format_func=lambda c: f"**{c}** {words.course_title(c)}", label_visibility="collapsed",
                            captions=[_details(r, term) for r in rows])
    elif query.strip():
        st.caption(f"No class for “{query.strip()}” keeps everything covered. Turn the switch off to see the rest." if only and not taken else
                   "" if taken else f"No classes match “{query.strip()}”. Try one word, like wine, or the subject and number, like VEN 3.")
    extra, risky = None, False
    if pick and save:
        found = likes.check(plan, profile, code, pick)
        extra = likes.extra_class(plan, profile, code, pick, liked) if found["problems"] and (found["opened"] or found["short"]) else None
        if extra:
            st.markdown(f"On its own, {pick} would leave a gap:\n" + "\n".join(f"- {text}" for text in found["problems"]))
            st.markdown(f"**{extra[0]}** {words.course_title(extra[0])} in {extra[1]} fixes that. With both classes:")
        show_check(likes.check(plan, profile, code, pick, extra) if extra else found, plan, term, pick)
        if term in REAL_OFFERINGS and pick in REAL_OFFERINGS[term]:
            when = [pick if c == code else c for c in plan["quarters"][term]]
            st.caption(f"{term}: {ui.times_words(term, when, pick, state.week())}.")
        if found["problems"] and not extra:
            _instead(plan, profile, code, only_key, query_key)
            pick = None
    elif pick:
        found = likes.check(plan, profile, code, pick)
        extra = _fix_and_show(plan, profile, code, pick, term, found, only_key, query_key)
        after = likes.check(plan, profile, code, pick, extra) if extra else found
        risky = bool(after["problems"]) or any(r["over"] for r in after["limits"])
        if extra:
            st.markdown("**With both classes:**")
            show_check(after, plan, term, pick)
    if term not in REAL_OFFERINGS:
        st.caption(f"Times for {term} aren't posted yet. Check Schedule Builder before you sign up.")
    with st.container(horizontal=True):
        label = ("Pick a class first" if not pick else f"Use {pick} and add {extra[0]} in {extra[1]}" if save and extra else
                 "Replace anyway" if risky else f"Use {pick}")
        if st.button(label, type="secondary" if risky else "primary", icon=":material/swap_horiz:", disabled=not pick,
                     key=f"rep_use_{code}"):
            error = (save or state.replace_ge)(code, pick, extra)
            said = f"{pick} replaces {code} in {term}." + (f" We added {extra[0]} to {extra[1]} too." if extra else "")
            if not error and not save:
                st.session_state.flash_ok = said
            ui.show_message(error, said if save else None)
            st.rerun()
        if more and st.button(more, key=f"rep_other_{code}"):
            st.session_state.dialog = ("class", code)
            st.rerun()


def _fix_and_show(plan, profile, code, pick, term, found, only_key, query_key):
    show_check(found, plan, term, pick)
    return _fix(plan, profile, code, pick, found, only_key, query_key)


@st.dialog("Replace a GE class", width="medium", on_dismiss="rerun")
def dialog(code, more=None):
    term = state.planned_term(code)
    if not term:
        st.write(f"{code} isn't in your plan anymore.")
        return
    st.markdown(f"**{code}** {words.course_title(code)}  \n:gray[{term} · {words.unit_count(words.units(code))}]")
    if code in state.locks():
        st.caption("You locked this class. Unlock it on Graduation plan to replace it.")
        return
    body(code, term, (st.session_state.meta.get("slots") or {}).get(code) or (), more)


# ---- What do you like?

def _save():
    """Widgets to saved likes. Words are typed as a list with commas."""
    ss = st.session_state
    error = state.set_ge_likes(topics=list(ss.get(TOPICS) or []), words=ge_likes.split(ss.get(WORDS, "")),
                               intro=bool(ss.get(INTRO)), easy=bool(ss.get(EASY, True)), easiest=bool(ss.get(EASIEST)))
    ss["like_error"] = error


def _count_text(count):
    return words.plural(count, "class", "classes")


def card(plan, profile, picks):
    """Topics with how many classes match, the student's own words, two filters, and the button."""
    liked = state.ge_likes()
    record = engine.with_minor(plan, profile)
    counts, own = ge_likes.counts(CATALOG, record, liked)
    for key, value in ((TOPICS, liked["topics"]), (WORDS, ", ".join(liked["words"])), (INTRO, liked["intro"]), (EASY, liked["easy"]),
                       (EASIEST, liked["easiest"])):
        state.bind(key, value)
    with st.container(border=True, key="card_like", gap="small"):
        st.header("What do you like?", anchor=False)
        st.caption("Pick some topics. The number is how many GE classes match.")
        st.pills("Topics", list(ge_likes.TOPICS), selection_mode="multi", key=TOPICS, on_change=_save,
                 format_func=lambda t: f"{ge_likes.label(t)} · {counts[t]}", label_visibility="collapsed")
        st.text_input("Anything else?", key=WORDS, on_change=_save, placeholder="Like dance, Vietnam war, insects",
                      help="Type words from class names, with commas between them.")
        if own:
            st.caption(" · ".join(f"{word}: {_count_text(n) if n else 'no classes. Try one word.'}" for word, n in own.items()))
        with st.container(horizontal=True):
            st.toggle("Intro classes only", key=INTRO, on_change=_save, help="Lower-division classes, numbered under 100.")
            st.toggle("No prerequisites", key=EASY, on_change=_save, help="Classes you can take without finishing another class first.")
            if sharing.ready() or liked["easiest"]:
                none = not sharing.averages()
                st.toggle("Easiest first", key=EASIEST, on_change=_save, disabled=none and not liked["easiest"],
                          help="This works once 5 students rate a class." if none else
                          f"Classes students rate easy come first. {sharing.FROM}")
        if error := st.session_state.pop("like_error", None):
            st.error(error, icon=":material/error:")
        ready = likes.active(liked)
        if picks:
            if st.button("Use what I like" if ready else "Pick something you like first", type="primary", disabled=not ready,
                         icon=":material/favorite:"):
                st.session_state[OPEN] = True
                st.rerun()
            st.caption("Swaps only the GEs we picked for you. You see every change before it's saved. We remember what you like, so new "
                       "plans use it too.")
        else:
            st.caption("We remember this and use it when we pick GEs for you."
                       if not any(plan["quarters"].values()) else
                       "Every GE in your plan is one you picked, so there's nothing for us to swap. New plans will use this.")


def _close():
    st.session_state.pop(OPEN, None)


def view(plan, profile, picks, mine):
    """Every swap at once, before it's saved: what changes, what stays and why."""
    liked, week = state.ge_likes(), state.week()
    st.header("GEs you'll like", anchor=False)
    with st.spinner("Finding classes you'll like..."):
        quarters, traded, stays = likes.trades(plan, profile, picks, liked, week)
    new = dict(plan, quarters=quarters)
    evaluation = engine.evaluate(new, profile)
    done = progress.finish(new, profile, evaluation)
    if traded:
        count = f"{len(traded)} of the {words.plural(len(picks), 'GE', 'GEs')} we picked become{'s' if len(traded) == 1 else ''} classes you like."
        if done["complete"]:
            st.success(f"{count} Everything is still covered, and you'd finish in **{done['last']}**"
                       f"{', on time' if done['on_time'] else ''}.", icon=":material/check_circle:")
        else:
            st.info(f"{count} Nothing you had covered is lost. Your plan still has other gaps.", icon=":material/info:")
    else:
        st.warning("Nothing you like can replace a GE without opening a gap. Add another topic, or press Swap on one class to see why.",
                   icon=":material/info:")
    with st.container(horizontal=True):
        if traded and st.button("Use this plan", type="primary", icon=":material/check:"):
            error = state.use_trades(quarters, traded)
            if not error:
                _close()
                st.session_state.flash_ok = f"Swapped {words.plural(len(traded), 'GE', 'GEs')} for classes you like."
            ui.show_message(error)
            st.rerun()
        if st.button("Cancel" if traded else "Go back"):
            _close()
            st.rerun()
    if traded:
        source, fills, said = likes.source(liked), progress.counts_for(evaluation), sharing.averages()
        where = {c: t for t in TERMS for c in quarters.get(t, [])}
        with st.container(border=True, key="card_ge_trades", gap="small"):
            st.subheader("What changes", anchor=False)
            lines = []
            for old, code in sorted(traded.items(), key=lambda row: TERMS.index(where[row[1]])):
                term = where[code]
                topic = source.get(code)
                parts = [term, f"{words.units(code):g} units", "" if topic == ge_likes.EASIEST else ge_likes.label(topic),
                         f"Students say {sharing.words_for(code, said)}" if code in said else "", words.join_and(fills.get(code) or ["Units toward 180"]),
                         ui.times_words(term, quarters[term], code, week)]
                lines.append(f"- **{code}** {words.course_title(code)}  \n  :gray[{' · '.join(filter(None, parts))}]  \n"
                             f"  :gray[Instead of {old} {words.course_title(old)}]")
            st.markdown("\n".join(lines))
    if stays:
        st.markdown("**These stay:**\n" + "\n".join(
            f"- **{c}** {words.course_title(c)}: {likes.why_stays(why)}." for c, why in stays.items()))
    own = [c for _, c in likes.ge_classes(plan, profile, st.session_state.meta.get("reasons") or {}, mine) if c in mine]
    if own:
        st.markdown(f"**You picked or locked these, so we left them alone:** {words.codes(own)}.")
    st.caption("Each class stays in the same quarter. Where it says no times yet, check Schedule Builder before you sign up.")
    st.caption(GUESS)
