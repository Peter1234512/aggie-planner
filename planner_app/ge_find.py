"""Find a class on Pick GEs: a simple list, and "Use this class", which shows what it can take the place of."""
from __future__ import annotations

from html import escape

import streamlit as st

from backend import ge_picker
from backend.sections import REAL_OFFERINGS

from . import engine, ge_change, ge_counts, ge_replace, likes, sharing, state, ui, words

ANY = "ANY"
EXTRA = ""  # The choice that adds the class without taking one out.
PAGE, START = 5, 3  # Results at once, and before the student looks for anything. Each is checked against every class it could replace.


def _type_label(code, needs):
    if code == ANY:
        return "Any type of GE"
    need = needs[code]["need"]
    return needs[code]["name"] + (f" · {words.unit_count(need)} to go" if need else " · covered")


def _any_type():
    # A typed search looks in every type, so a class is never hidden by the one picked.
    if st.session_state.get(ge_counts.QUERY, "").strip():
        st.session_state[ge_counts.AREA] = ANY


def _fits(places, rows, room):
    """Where a class can go, in a few words."""
    free = [r for r in rows if not r["locked"]]
    if places and len(places) == len(free) > 1:
        return f"✓ Can replace any of your {len(free)} classes"
    if places:
        names = [r["course"] for r in places]
        return f"✓ Can replace {words.codes(names) if len(names) < 4 else f'{len(names)} of your {len(free)} classes'}"
    return "✓ There's room to add it" if room() else "Doesn't fit on its own. Press to see why" if free else "No quarter has room for it"


def _result(option, plan, profile, rows, said):
    code = option["course"]
    parts = [words.unit_count(option["units"]), words.join_and([g["name"] for g in option["ge"]])]
    if code in said:
        parts.append(f"students say {sharing.words_for(code, said)}")
    parts += [option["note"]] if option["note"] else []
    first = f'<p class="ge-row-when">Before you take it: {escape(option["prereq"])}</p>' if option["prereq"] else ""
    if option["status"]:
        fits = option["status"]
    else:
        fits = _fits(ge_change.places(plan, profile, code, rows), rows, lambda: ge_change.has_room(plan, profile, code))
    with st.container(key=f"gefound_{code}", horizontal=True, vertical_alignment="center", gap="small"):
        st.html(f'<div class="ge-row"><p class="ge-row-name"><b>{escape(code)}</b> {escape(option["title"])}</p>'
                f'<p class="ge-row-when">{escape(" · ".join(parts))}</p>{first}<p>{escape(fits)}</p></div>', width="stretch")
        if not option["status"] and st.button("Use this class", key=f"ge_use_{code}", icon=":material/add_circle:", help=f"See where {code} can go"):
            st.session_state.pop("ge_using", None)
            use(code)


def card(plan, profile, needs, lists, to_go):
    """Search or browse. needs: units still needed for each type."""
    ge, free, _ = lists
    rows, said = ge + free, sharing.averages()
    order = [c for c in (*words.TOPICAL, *words.CORE) if c in needs]
    missing = [c for c in order if needs[c]["need"] > 0]
    types = [*missing, ANY, *(c for c in order if c not in missing)] if missing else [ANY, *order]
    picked = st.session_state.get(ge_counts.AREA)
    with st.container(gap=None):
        ge_counts.landing(needs[picked]["name"] if picked in needs else "GE")
        with st.container(border=True, key="card_ge_find", gap="small"):
            st.header("Find a class", anchor=False)
            left, right = st.columns([3, 2])
            query = left.text_input("Search every GE class", placeholder="Like wine, music, VEN 3 or film", type="search",
                                    key=ge_counts.QUERY, on_change=_any_type, help="Type a class code or any word from its name.")
            kind = right.selectbox("Type of GE", types, key=ge_counts.AREA, format_func=lambda c: _type_label(c, needs))
            with st.container(horizontal=True):
                easy = st.toggle("No prerequisites", value=not query.strip(), key=f"w_ge_easy_{bool(query.strip())}",
                                 help="Classes you can take without finishing another class first.")
                lower = st.toggle("Intro classes only", value=False, key="w_ge_lower", help="Lower-division classes, numbered under 100.")
                easiest = bool(said) and st.toggle("Easiest first", value=state.ge_likes()["easiest"], key="w_ge_easiest",
                                                   help=f"Classes students rate easy come first, then ones without enough ratings. {sharing.FROM}")
            term = engine.start_term(plan, profile["summers"])
            result = engine.ge_options(plan, profile, kind, term, query, {c: a for c, (a, _) in said.items()} if easiest else None)
            options = [o for o in result["options"] if (o["open"] or not easy) and (o["level"] == "lower" or not lower)]
            if not options:
                _nothing(result, kind, needs, len(result["options"]))
                return
            asked = f"{kind}|{query}|{easy}|{lower}|{easiest}"
            if st.session_state.get("ge_asked") != asked:
                st.session_state.ge_asked, st.session_state.ge_shown = asked, PAGE if query.strip() or kind != ANY else START
            shown = st.session_state.ge_shown
            for option in options[:shown]:
                _result(option, plan, profile, rows, said)
            if len(options) > shown and st.button(f"Show {min(PAGE, len(options) - shown)} more", icon=":material/expand_more:"):
                st.session_state.ge_shown = shown + PAGE
                st.rerun()
            st.caption(f"Showing {min(shown, len(options))} of {result['total']:,} {'class' if result['total'] == 1 else 'classes'}. "
                       "Type a word to find yours faster. Check Schedule Builder to see if a class is offered that quarter.")
            if any(o["course"] in said for o in options[:shown]):
                st.caption(f"**Difficulty** goes from 1 (very easy) to 5 (very hard). {sharing.FROM}")


def _nothing(result, kind, needs, hidden):
    if result.get("elsewhere") and kind != ANY:
        other = result["elsewhere"][0]
        st.info(f"**{other['course']} {other['title']}** counts for {', '.join(g['name'] for g in other['ge'])}, not {needs[kind]['name']}. "
                "Pick **Any type of GE** to see it.", icon=":material/info:")
    else:
        st.caption(f"No classes match. {words.plural(hidden, 'class', 'classes')} hidden by the switches above. Try turning one off." if hidden else
                   "No GE classes match. Try the subject and number, like VEN 3, or one word, like wine.")


# ---- Use this class

def _spot_label(rows, fixes, choice):
    if choice == EXTRA:
        return "**Add as an extra class**"
    row = rows[choice]
    more = f", and add {fixes[choice][0]} in {fixes[choice][1]}" if choice in fixes else ""
    return f"Instead of **{choice}** {words.course_title(row['course'])}{more}"


def _spot_caption(rows, profile, choice, new, plan):
    if choice == EXTRA:
        return "Your units go up. Nothing comes out."
    row = rows[choice]
    total = sum(map(words.units, plan["quarters"][row["term"]]))
    then, limit = total - row["units"] + words.units(new), engine.limit(profile, row["term"])
    parts = [row["term"], "you picked this one" if row["own"] else "",
             f"goes to {then:g} units, more than the {limit} you'd like" if then > max(total, limit) else ""]
    return " · ".join(filter(None, parts))


def _fixable(plan, profile, code, rows):
    """{class: (extra class, quarter)}: when it can't replace anything on its own, the first swap one more class makes work."""
    for row in [r for r in rows if not r["locked"]][:4]:
        extra = likes.extra_class(plan, profile, row["course"], code, state.ge_likes())
        if extra:
            return {row["course"]: extra}
    return {}


def _dead_end(plan, profile, code, rows):
    """Nothing fits: what's in the way, and classes that do work."""
    free = [r for r in rows if not r["locked"]]
    if not free:
        st.warning("There's nothing it can replace, and no quarter has room for it. Allow more units a quarter on **Graduation plan**, "
                   "or unlock a class.", icon=":material/info:")
        return
    found = likes.check(plan, profile, free[0]["course"], code)
    st.markdown(f"**{code} can't take the place of any class in your plan.** For example, instead of {free[0]['course']}:\n"
                + "\n".join(f"- {text}" for text in found["problems"]))
    works = [r["course"] for r in likes.options(plan, profile, free[0]["course"], "", state.ge_likes())[0]][:4]
    if works:
        st.markdown("**These would work:**")
    for other in works:
        if st.button(f"{other} {words.course_title(other)}", key=f"ge_works_{other}", icon=":material/check:"):
            st.session_state.ge_using = other
            st.rerun(scope="fragment")


@st.dialog("Use this class", width="medium", on_dismiss="rerun")
def use(code):
    code = st.session_state.get("ge_using") or code
    plan, profile = state.plan(), state.profile()
    ge, free, _ = ge_change.classes(plan, profile)
    rows = {r["course"]: r for r in ge + free}
    places, rooms = [r["course"] for r in ge_change.places(plan, profile, code, ge + free)], ge_change.rooms(plan, profile, code)
    fixes = {} if places else _fixable(plan, profile, code, ge + free)
    counts = words.join_and([words.area_name(a) for a in engine.ge_areas(code)])
    st.markdown(f"**{code}** {words.course_title(code)}  \n:gray[{words.unit_count(words.units(code))}{' · ' + counts if counts else ''}]")
    few = 4 if len(places) > 5 and not st.session_state.get(f"w_use_all_{code}") else len(places)
    choices = [*places[:few], *fixes]
    if rooms:  # While GEs are missing, adding comes first. Otherwise the plan is probably full.
        choices = [EXTRA, *choices] if engine.ge_left(plan, profile) or not choices else [*choices, EXTRA]
    if not choices:
        _dead_end(plan, profile, code, ge + free)
        return
    with st.container(height=280 if len(choices) > 6 else "content", border=False):
        choice = st.radio("Where should it go?", choices, key=f"w_use_{code}", format_func=lambda c: _spot_label(rows, fixes, c),
                          captions=[_spot_caption(rows, profile, c, code, plan) for c in choices])
    if few < len(places):
        st.button(f"Show all {len(places)} it can replace", type="tertiary", icon=":material/expand_more:", key=f"ge_use_all_{code}",
                  on_click=lambda: st.session_state.update({f"w_use_all_{code}": True}))
    left = [r["course"] for r in ge + free if r["course"] not in places and r["course"] not in fixes]
    if left and choices != [EXTRA]:
        st.caption(f"Not listed, because {'it' if len(left) == 1 else 'they'} can't come out for this class: {words.codes(left)}.")
    if choice == EXTRA:
        term = st.selectbox("For which quarter?", rooms, key=f"w_use_term_{code}", help="Quarters with room for it, without a later finish.")
        extra, found, old = (code, term), likes.check(plan, profile, None, code, (code, term)), None
        label, done = f"Add {code} to {term}", f"Added {code} to {term}."
    else:
        old, extra, term = choice, fixes.get(choice), rows[choice]["term"]
        found = likes.check(plan, profile, old, code, extra)
        label = f"Use it instead of {old}" + (f" and add {extra[0]} in {extra[1]}" if extra else "")
        done = f"{code} replaces {old} in {term}."
    ge_replace.show_check(found, plan, term, code)
    if term in REAL_OFFERINGS and code in REAL_OFFERINGS[term]:
        there = [code if c == old else c for c in plan["quarters"][term]] + ([code] if not old else [])
        st.caption(f"{term}: {ui.times_words(term, there, code, state.week())}.")
    elif term not in REAL_OFFERINGS:
        st.caption(f"Times for {term} aren't posted yet. Check Schedule Builder before you sign up.")
    if st.button(label, type="primary", icon=":material/check:", disabled=bool(found["problems"]), key=f"ge_use_save_{code}"):
        ui.show_message(ge_change.save(old, code if old else None, extra), done)
        st.rerun()
