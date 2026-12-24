import pandas as pd
import streamlit as st

from backend import breadth, ge_picker
from planner_app import engine, ge_add, ge_counts, ge_replace, likes, sharing, state, ui, words

ui.flash()
profile = state.profile()
plan = state.plan()
ready = bool(profile.get("ready"))
needs = engine.ge_needs(plan, profile) if ready else {}
order = [c for c in (*words.TOPICAL, *words.CORE) if c in needs]
missing = [c for c in order if needs[c]["need"] > 0]
counts = ge_picker.counters(engine.evaluate(plan, profile)) if ready else None
to_go = engine.ge_left(plan, profile) if ready else 0


def answer():
    if not ready:
        return "General education (GE) classes are the ones every Aggie takes outside their major."
    if counts["cert"]:
        return f"**{counts['cert']} covers your lower-division GE.**"
    if to_go:
        return f"You still need about **{words.plural(to_go, 'GE class', 'GE classes')}**. Pick ones that sound fun."
    return "**Every GE is covered.** Swap our picks for classes that sound fun."


ui.page_head("Pick GEs", answer())
if ui.need_setup():
    st.stop()

start = engine.start_term(plan, profile["summers"])
ui.undo_bar()
if st.session_state.get(ge_add.OPEN) and engine.modeled(profile["major"]):
    ge_add.view(plan, profile)
    st.stop()
own = state.own_picks()
reasons = st.session_state.meta.get("reasons") or {}
picks = likes.app_picks(plan, profile, reasons, own)
if st.session_state.get(ge_replace.OPEN) and picks:
    ge_replace.view(plan, profile, picks, own)
    st.stop()
ge_counts.card(counts, to_go, ge_counts.late(plan), button=lambda: ge_add.button(plan, profile, to_go))

ge_replace.card(plan, profile, picks)

chosen_area = st.session_state.get(ge_counts.AREA)
with st.container(gap=None):
    ge_counts.landing(needs[chosen_area]["name"] if chosen_area in needs else "GE")
    st.header("Find a class you'll like", anchor=False)
st.caption("One class can count for one big area and one skill area at the same time, so classes that "
           "also count for something else come first.")
ANY = "ANY"
areas = missing + [c for c in order if c not in missing] + [ANY]


def area_label(code):
    if code == ANY:
        return "Any area"
    return needs[code]["name"] + ("" if needs[code]["need"] > 0 else " ✓")


def search_everywhere():
    # A typed search looks in every area, so a class is never hidden by the area picked above.
    if st.session_state.get(ge_counts.QUERY, "").strip():
        st.session_state[ge_counts.AREA] = ANY


area = st.pills("Which area?", areas, default=areas[0], required=True, key=ge_counts.AREA, format_func=area_label)
if area and area != ANY:
    st.caption(needs[area]["hint"])
quarters = words.future_terms(start, profile["summers"])
left, right = st.columns([1, 2])
term = left.selectbox("For which quarter?", quarters, key="w_ge_term")
query = right.text_input("Search every GE class", placeholder="Like wine, music, VEN 3 or film", type="search",
                         key=ge_counts.QUERY, on_change=search_everywhere,
                         help="Type a class code or any word from its name.")
with st.container(horizontal=True):
    easy = st.toggle("No prerequisites only", value=not query.strip(), key=f"w_ge_easy_{bool(query.strip())}",
                     help="Classes you can take without finishing another class first.")
    lower = st.toggle("Intro classes only", value=False, key="w_ge_lower",
                      help="Lower-division classes, numbered under 100.")
    said = sharing.averages()
    easiest = bool(said) and st.toggle("Easiest first", value=state.ge_likes()["easiest"], key="w_ge_easiest",
                                       help=f"Classes students rate easy come first, then ones without enough ratings. {sharing.FROM}")

if area:
    result = engine.ge_options(plan, profile, area, term, query, {c: average for c, (average, _) in said.items()} if easiest else None)
    rows = [o for o in result["options"] if (o["open"] or not easy) and (o["level"] == "lower" or not lower)]
    if not rows and result.get("elsewhere"):
        other = result["elsewhere"][0]
        st.info(f"**{other['course']} {other['title']}** counts for "
                f"{', '.join(g['name'] for g in other['ge'])}, not {needs[area]['name']}. "
                "Pick **Any area** to see it.", icon=":material/info:")
    elif not rows:
        hidden = len(result["options"]) - len(rows)
        st.caption(f"No classes match. {words.plural(hidden, 'class', 'classes')} hidden by the filters above. "
                   "Try turning one off." if hidden else
                   "No GE classes match. Try the subject and number, like VEN 3, or one word, like wine.")
    else:
        table = pd.DataFrame([{
            "Class": o["course"],
            "Name": o["title"],
            "Units": o["units"],
            "Difficulty": sharing.words_for(o["course"], said),
            "Counts for": ", ".join(g["name"] for g in o["ge"]),
            "Before you take it": o["prereq"] or "Nothing",
            "Note": o["status"] or o["note"] or "",
        } for o in rows])
        if not table["Note"].any():
            table = table.drop(columns="Note")
        if not any(o["course"] in said for o in rows):
            table = table.drop(columns="Difficulty")
        picked = st.dataframe(
            table, hide_index=True, on_select="rerun", selection_mode="multi-row",
            key=f"w_ge_table_{area}_{term}_{query}_{easy}_{lower}_{easiest}_{st.session_state.revision}",
            column_config={"Name": st.column_config.TextColumn(width="large"),
                           "Before you take it": st.column_config.TextColumn(width="large")},
            alt=f"{area_label(area)} classes you could take in {term}. Select rows to add them.")
        chosen = [rows[i]["course"] for i in picked.selection.rows if rows[i]["addable"]]
        skipped = [rows[i]["course"] for i in picked.selection.rows if not rows[i]["addable"]]
        if skipped:
            st.caption(f"{', '.join(skipped)} already counts for you, so it won't be added again.")
        st.caption(f"Showing {len(rows)} of {words.plural(result['total'], 'class', 'classes')}. "
                   "Select the box at the start of a row "
                   "to pick it. Check Schedule Builder to see if a class is offered that quarter.")
        if "Difficulty" in table:
            st.caption(f"**Difficulty** goes from 1 (very easy) to 5 (very hard). {sharing.FROM}")
        if chosen:
            ui.unit_change(term, plan["quarters"][term], plan["quarters"][term] + chosen)
        label = f"Add {words.plural(len(chosen), 'class', 'classes')} to {term}" if chosen else "Pick a class first"
        if st.button(label, type="primary", icon=":material/add:", disabled=not chosen):
            errors = [e for e in (state.add_class(code, term) for code in chosen) if e]
            ui.show_message(errors[0] if errors else None, f"Added to {term}.")
            st.rerun()

st.header("GE classes in your plan", anchor=False)
st.caption("Don't like one? Replace it, and we check that everything stays covered.")
mine = likes.ge_classes(plan, profile, reasons, own)
if not mine:
    st.caption("None yet.")
for term, code in mine:
    areas_here = [words.area_name(a) for a in breadth.designations(code, term) if a in needs]
    who = " · you picked it" if code in own else ""
    said, tools = st.columns([3, 1], vertical_alignment="center")
    said.markdown(f"**{code}** {words.course_title(code)}  \n:gray[{term} · {', '.join(areas_here)}{who}]")
    with tools.container(horizontal=True, wrap=False):
        if st.button("Replace", key=f"ge_replace_{code}", icon=":material/swap_horiz:", help=f"Pick another class instead of {code}"):
            ge_replace.dialog(code)
        if st.button("Remove", key=f"ge_remove_{code}", icon=":material/delete:", type="tertiary",
                     help=f"Take {code} out of your plan"):
            ui.show_message(state.remove_class(code), f"Removed {code}.")
            st.rerun()
