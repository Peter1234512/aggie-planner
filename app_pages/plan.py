import streamlit as st

from backend.degree import term_rank
from planner_app import engine, progress, state, ui, words
from planner_app.engine import TERMS

PLAIN_ROUTES = {
    "early": ("Hard classes first", "Starts long class chains early so you never wait on a prerequisite."),
    "balanced": ("Even mix", "Spreads hard classes out so no quarter is too heavy."),
    "shared": ("Keep options open", "Takes classes that count for more than one major."),
}

ui.flash()
st.title("Graduation plan", anchor=False)
st.caption("Every class you still need, put into quarters in the right order.")
if ui.need_setup():
    st.stop()

profile = state.profile()
plan = state.plan()
start = engine.start_term(plan, profile["summers"])
with st.container(horizontal=True, vertical_alignment="center"):
    st.caption(ui.goal_line())
    ui.goals_popover()

modeled = engine.modeled(profile["major"])
if not modeled:
    st.warning(f"We don't have every rule for {words.major_name(profile['major'])} yet, so we can't build "
               "your plan for you. You can still add classes yourself, and the Switch major page lists this "
               "major's prep classes.", icon=":material/info:")

evaluation = engine.evaluate(plan, profile)
done = progress.finish(plan, profile, evaluation)
roles = progress.roles(evaluation)
kept = st.session_state.kept


# ---- Dialogs for changing one class

@st.dialog("Move a class")
def move_dialog(code):
    st.write(f"Where should **{code}** go?")
    choices = [t for t in words.future_terms(start, summers=True) if t != state.planned_term(code)]
    term = st.selectbox("Quarter", choices)
    if st.button("Move it", type="primary", icon=":material/check:"):
        ui.show_message(state.move_class(code, term), f"Moved {code} to {term}.")
        st.rerun()


@st.dialog("Swap a class")
def swap_dialog(code):
    st.write(f"Pick a class to take instead of **{code}** {words.course_title(code)}.")
    options = [c for c in st.session_state.meta.get("swaps", {}).get(code, []) if not state.planned_term(c)]
    pick = None
    if options:
        pick = st.radio("These count for the same thing:", options, format_func=words.course_label)
        st.caption("Or search for any class:")
    other = ui.course_picker("Search for a class", f"w_swap_{code}")
    choice = other or pick
    if st.button("Swap", type="primary", icon=":material/swap_horiz:", disabled=choice is None):
        ui.show_message(state.swap_class(code, choice), f"Swapped {code} for {choice}.")
        st.rerun()


@st.dialog("Clear your plan?")
def clear_dialog():
    st.write(f"This removes every class from {start} on. Your grades stay.")
    if st.button("Yes, clear it", type="primary", icon=":material/delete:"):
        ui.show_message(state.clear_future(start), "Cleared your plan.")
        st.session_state.pop("choosing", None)
        st.rerun()


def act(code):
    choice = st.session_state.get(f"act_{code}")
    if choice == "Remove":
        ui.show_message(state.remove_class(code), f"Removed {code}.")
    elif choice == "Move to another quarter":
        st.session_state.dialog = ("move", code)
    elif choice == "Swap for another class":
        st.session_state.dialog = ("swap", code)


retakes = {h["course"] for h in plan["history"] if h.get("grade") in ("F", "NP", "D+", "D", "D-")}


def tag(code):
    """Major, GE, Retake or Free choice: the one or two words that matter."""
    kinds = roles.get(code, [])
    words_ = [k for k in ("Major", "GE") if k in kinds]
    if code in retakes:
        words_.insert(0, "Retake")
    if not words_:
        reason = st.session_state.meta.get("reasons", {}).get(code, "")
        if reason.startswith("Preparation for "):
            words_ = ["Needed before " + reason.removeprefix("Preparation for ")]
        elif code.startswith("UWP") or "ELWR" in reason or "composition" in reason.lower():
            words_ = ["Writing requirement"]
        elif reason.startswith("Elective") or not kinds:
            words_ = ["Free choice"]
        else:
            words_ = ["Degree requirement"]
    if code in kept:
        words_.append("you picked")
    return " · ".join(words_)


# ---- Route options (making or remaking the plan)

def options_view(locked):
    found = engine.make_routes(plan, profile, locked)
    if not found["routes"]:
        st.warning("We couldn't build a plan with these goals. " + " ".join(found["messages"][:2]),
                   icon=":material/warning:")
        st.caption("Try more units per quarter, allowing summer classes, or a later graduation quarter.")
        return
    labels = {r["id"]: PLAIN_ROUTES.get(r["id"].rsplit("-", 1)[-1], (r["label"], r["summary"]))
              for r in found["routes"]}
    ids = [r["id"] for r in found["routes"]]
    best = (found["comparison"] or {}).get("recommended") or ids[0]
    choice = st.segmented_control("Pick a plan style", ids, default=best, required=True,
                                  format_func=lambda i: labels[i][0] + (" (best)" if i == best else ""),
                                  key="w_route_style")
    route = next(r for r in found["routes"] if r["id"] == choice)
    finish = route.get("finishTerm")
    with st.container(border=True):
        st.write(labels[choice][1])
        if finish:
            if route.get("meetsTarget"):
                st.success(f"You'd finish in **{finish}**, on time.", icon=":material/celebration:")
            else:
                st.warning(f"You'd finish in **{finish}**, after your goal of {profile['graduation']}. "
                           "Try more units per quarter or summer classes.", icon=":material/schedule:")
        preview = [t for t in TERMS[TERMS.index(start):] if route["quarters"].get(t)]
        grid = st.grid(4, min_column_width=220)
        for term in preview:
            with grid.container(border=True):
                st.markdown(f"**{term}**")
                st.caption("  \n".join(f"{c} · {words.course_title(c)}" for c in route["quarters"][term]))
    cols = st.container(horizontal=True)
    if cols.button("Use this plan", type="primary", icon=":material/check:"):
        error = state.apply_route(route, found["start"])
        if not error:
            st.session_state.pop("choosing", None)
        ui.show_message(error, "Your plan is ready.")
        st.rerun()
    if done["quarters"] and cols.button("Cancel"):
        st.session_state.pop("choosing", None)
        st.rerun()


if not done["quarters"] and modeled:
    st.subheader("Here's a plan that gets you there", anchor=False)
    st.caption("Pick a style you like, then press Use this plan. You can change any class after.")
    options_view(kept)
    st.stop()

if st.session_state.get("choosing") and modeled:
    mode = st.session_state["choosing"]
    if mode == "fill":
        st.subheader("Fill the gaps", anchor=False)
        st.caption("Keeps every class in your plan and adds what's still missing.")
        locked = [c for codes in plan["quarters"].values() for c in codes]
    else:
        st.subheader("Remake my plan", anchor=False)
        st.caption("Classes you picked yourself stay where they are.")
        locked = kept
    options_view(locked)
    st.stop()


# ---- The plan, year by year

stale = [t for t in TERMS[:TERMS.index(start)] if plan["quarters"].get(t)]
if stale:
    st.info(f"You had classes planned for {', '.join(stale)}. Add how they went on My grades.",
            icon=":material/history_edu:")
    st.page_link("app_pages/grades.py", label="Go to My grades", icon=":material/arrow_forward:")

with st.container(horizontal=True):
    if st.button("Add a class", icon=":material/add:"):
        st.session_state.dialog = ("add", None)
    if modeled and st.button("Remake my plan", icon=":material/refresh:",
                             help="Builds a new plan. Classes you picked yourself stay put."):
        st.session_state.choosing = "remake"
        st.rerun()
    if st.button("Clear my plan", icon=":material/delete:"):
        clear_dialog()

# Summary of the whole plan
if done["complete"]:
    if done["on_time"]:
        st.success(f"Your plan covers everything. You finish in **{done['last']}**, on time.",
                   icon=":material/celebration:")
    else:
        st.warning(f"Your plan covers everything, but you finish in **{done['last']}**, after your goal "
                   f"of {profile['graduation']}.", icon=":material/schedule:")
else:
    with st.container(border=True):
        st.markdown("**Your plan is missing a few things**")
        for row in done["missing"][:6]:
            need = ", ".join(row.get("remaining", [])[:4])
            st.markdown(f"- {row['label']}" + (f": {need}" if need else ""))
        if done["units_left"]:
            st.markdown(f"- {done['units_left']:g} more units to reach 180")
        if modeled and st.button("Fill the gaps for me", type="primary", icon=":material/auto_fix_high:"):
            st.session_state.choosing = "fill"
            st.rerun()

problems = progress.problems(evaluation)
if problems:
    with st.container(border=True):
        st.markdown(":red[:material/error:] **Fix these first**")
        for row in problems:
            st.markdown(f"- **{row['course']}** in {row['term']}: {row['message']}")
        st.caption("Usually the fix is moving the class to a later quarter. Click a class code to move it.")

shown = [t for t in TERMS[TERMS.index(start):]
         if plan["quarters"].get(t) or term_rank(t) <= term_rank(profile["graduation"])]
shown = [t for t in shown if profile["summers"] or not t.startswith("Summer") or plan["quarters"].get(t)]
years = {}
for term in shown:
    season, year = term.split()
    fall = f"Fall {int(year) - (season != 'Fall')}"
    years.setdefault(fall, []).append(term)

for fall, terms in years.items():
    st.subheader(f"School year {words.short_year(fall)}", anchor=False)
    cols = st.columns(max(3, len(terms)))
    for col, term in zip(cols, terms):
        codes = plan["quarters"].get(term, [])
        total = sum(words.units(c) for c in codes)
        with col, st.container(border=True, height="stretch"):
            season = term.split()[0]
            st.markdown(f"{words.SEASON_ICONS[season]} **{term}**")
            if codes:
                note = f"{total:g} units"
                if total > 20:
                    note += " · that's a lot"
                elif total < 12 and term_rank(term) < term_rank(done["last"] or term):
                    note += " · under full time"
                st.caption(note)
            else:
                st.caption("No classes")
            for code in codes:
                with st.container(gap="xxsmall"):
                    st.menu_button(f"**{code}**", ["Move to another quarter", "Swap for another class", "Remove"],
                                   key=f"act_{code}", on_click=act, args=(code,), type="tertiary",
                                   help=f"Move, swap or remove {code}")
                    st.caption(f"{words.course_title(code)}  \n{tag(code)}")

if any(tag(c).startswith("Free choice") for codes in plan["quarters"].values() for c in codes):
    st.caption("**Free choice** classes only fill units so you reach 180. We picked ones with no prerequisites. "
               "Swap them for anything you like. Upper-division (numbered 100 and up) keeps your upper-division "
               "units on track.")

checks = progress.double_checks(evaluation)
if checks:
    with st.expander(f"Double-check with an advisor ({len(checks)})", icon=":material/fact_check:"):
        st.caption("These usually work out. They depend on passing an earlier class or on registration rules.")
        for row in checks:
            st.markdown(f"- **{row['course']}** ({row['term']}): {row['message']}")

# Open a dialog requested by a menu click (dialogs must open during the script run).
request = st.session_state.pop("dialog", None)
if request:
    kind, code = request
    if kind == "move":
        move_dialog(code)
    elif kind == "swap":
        swap_dialog(code)


@st.dialog("Add a class")
def add_dialog():
    code = ui.course_picker("Which class?", "w_add_plan")
    term = st.selectbox("Which quarter?", words.future_terms(start, summers=True))
    if st.button("Add it", type="primary", icon=":material/add:", disabled=code is None):
        ui.show_message(state.add_class(code, term), f"Added {code} to {term}.")
        st.rerun()


if request and request[0] == "add":
    add_dialog()
