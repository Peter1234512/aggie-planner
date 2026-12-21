import pandas as pd
import streamlit as st

from backend import breadth
from planner_app import engine, progress, state, ui, words

ui.flash()
profile = state.profile()
plan = state.plan()
needs = engine.ge_needs(plan, profile) if profile.get("ready") else {}
order = [c for c in (*words.TOPICAL, *words.CORE) if c in needs]
missing = [c for c in order if needs[c]["need"] > 0]


def answer():
    if not needs:
        return "General education (GE) classes are the ones every Aggie takes outside their major."
    if not missing:
        return "Every GE area is covered by your classes and plan. Swap our picks for classes that sound fun."
    names = [needs[c]["name"] for c in missing]
    listed = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return f"You still need classes in **{words.plural(len(missing), 'area')}**: {listed}. Pick ones that sound fun."


ui.page_head("Pick GEs", answer())
if ui.need_setup():
    st.stop()

start = engine.start_term(plan, profile["summers"])

if missing:
    st.header("Still needed", anchor=False)
    grid = st.grid(3, gap="large", min_column_width=220)
    for code in missing:
        row = needs[code]
        have = row["done"] + row["planned"]
        with grid.container(gap="xsmall"):
            st.markdown(f"**{row['name']}** · {row['need']:g} more units")
            st.progress(min(1.0, have / row["target"]) if row["target"] else 1.0,
                        text=f"{min(have, row['target']):g} of {row['target']:g} units")
finished = [needs[c]["name"] for c in order if needs[c]["need"] <= 0 and needs[c]["done"] >= needs[c]["target"]]
planned = [needs[c]["name"] for c in order if needs[c]["need"] <= 0 and needs[c]["done"] < needs[c]["target"]]
if finished:
    st.markdown(":green[:material/check_circle:] **Done:** " + ", ".join(finished))
if planned:
    st.markdown(":blue[:material/event:] **In your plan:** " + ", ".join(planned))
topical = needs.get("TOPICAL")
if topical:
    st.caption(f"Arts & Humanities, Science & Engineering and Social Sciences together need "
               f"{topical['target']:g} units. You have {topical['done'] + topical['planned']:g}, "
               "counting your major classes.")

st.header("Find a class you'll like", anchor=False)
st.caption("One class can count for one big area and one skill area at the same time, so classes that "
           "also count for something else come first.")
areas = missing + [c for c in order if c not in missing]
area = st.pills("Which area?", areas, default=areas[0] if areas else None, required=True, key="w_ge_area",
                format_func=lambda c: needs[c]["name"] + ("" if needs[c]["need"] > 0 else " ✓"))
if area:
    st.caption(needs[area]["hint"])
quarters = words.future_terms(start, profile["summers"])
left, right = st.columns([1, 2])
term = left.selectbox("For which quarter?", quarters, key="w_ge_term")
query = right.text_input("Search (optional)", placeholder="Like music, film or ocean", type="search",
                         key="w_ge_query")
with st.container(horizontal=True):
    easy = st.toggle("No prerequisites only", value=True, key="w_ge_easy",
                     help="Classes you can take without finishing another class first.")
    lower = st.toggle("Intro classes only", value=False, key="w_ge_lower",
                      help="Lower-division classes, numbered under 100.")

if area:
    result = engine.ge_options(plan, profile, area, term, query)
    rows = [o for o in result["options"] if (o["open"] or not easy) and (o["level"] == "lower" or not lower)]
    if not rows:
        st.caption("No classes match. Try turning off a filter or a different search.")
    else:
        table = pd.DataFrame([{
            "Class": o["course"],
            "Name": o["title"],
            "Units": o["units"],
            "Also counts for": ", ".join(h["name"] for h in o["helps"]) or "—",
            "Before you take it": o["prereq"] or "Nothing",
        } for o in rows])
        picked = st.dataframe(
            table, hide_index=True, on_select="rerun", selection_mode="multi-row",
            key=f"w_ge_table_{area}_{term}_{query}_{easy}_{lower}_{st.session_state.revision}",
            column_config={"Name": st.column_config.TextColumn(width="large"),
                           "Before you take it": st.column_config.TextColumn(width="large")},
            alt=f"{needs[area]['name']} classes you could take in {term}. Select rows to add them.")
        chosen = [rows[i]["course"] for i in picked.selection.rows]
        st.caption(f"Showing {len(rows)} of {result['total']} classes. Select the box at the start of a row "
                   "to pick it. Check Schedule Builder to see if a class is offered that quarter.")
        label = f"Add {words.plural(len(chosen), 'class', 'classes')} to {term}" if chosen else "Pick a class first"
        if st.button(label, type="primary", icon=":material/add:", disabled=not chosen):
            errors = [e for e in (state.add_class(code, term) for code in chosen) if e]
            ui.show_message(errors[0] if errors else None, f"Added to {term}.")
            st.rerun()

st.header("GE classes in your plan", anchor=False)
st.caption("Don't like a GE we picked for you? Remove it here, then pick one you like above.")
roles = progress.roles(engine.evaluate(plan, profile))
mine = [(t, c) for t in words.future_terms(start) for c in plan["quarters"].get(t, [])
        if "GE" in roles.get(c, []) and "Major" not in roles.get(c, [])]
if not mine:
    st.caption("None yet.")
for term, code in mine:
    areas_here = [words.area_name(a) for a in breadth.designations(code, term) if a in needs]
    with st.container(horizontal=True, vertical_alignment="center", wrap=False):
        st.markdown(f"**{code}** {words.course_title(code)}  \n:gray[{term} · {', '.join(areas_here)}]",
                    width="stretch")
        if st.button("Remove", key=f"ge_remove_{code}", icon=":material/delete:", type="tertiary",
                     help=f"Take {code} out of your plan"):
            ui.show_message(state.remove_class(code), f"Removed {code}.")
            st.rerun()
