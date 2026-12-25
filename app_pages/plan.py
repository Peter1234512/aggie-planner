import copy

import streamlit as st

from backend import minors, offerings
from planner_app import engine, ge_replace, likes, on_time, pictures, progress, state, switchdate, ui, units, words
from planner_app.engine import TERMS

PLAIN_ROUTES = {
    "early": ("Hard classes first", "Starts long class chains early so you never wait on a prerequisite."),
    "balanced": ("Even mix", "Spreads hard classes out so no quarter is too heavy."),
    "shared": ("Keep options open", "Takes classes that count for more than one major."),
}
SEASON_ORDER = ["Fall", "Winter", "Spring", "Summer"]
LOW = ("F", "NP", "D+", "D", "D-")
BOARD_KEY = "plan_board"

ui.begin()
profile = state.profile()
plan = state.plan()
ready = profile.get("ready")
evaluation = engine.evaluate(plan, profile) if ready else None
done = progress.finish(plan, profile, evaluation) if ready else None
switching_to = engine.switch_dates(plan, profile) if ready and done["quarters"] else None
view = engine.four_year(plan, profile) if ready else None
modeled = engine.modeled(profile["major"])


def answer():
    if not ready:
        return None
    if not done["quarters"]:
        return "Every class you still need, put into quarters in the right order."
    return "Your four years, quarter by quarter."


ui.page_head("Graduation plan", answer())
if ui.need_setup():
    st.stop()

counter = units.place()  # Every state below fills it, before the page can stop: it's never missing.
choosing = modeled and (not done["quarters"] or st.session_state.get("choosing"))
if not choosing:  # While picking a plan, the bar counts that plan instead (options_view).
    units.bar(counter, evaluation, profile["major"])
    switchdate.plan_line(profile, switching_to)
ui.undo_bar()
start = engine.start_term(plan, profile["summers"])
roles = progress.roles(evaluation)
reasons = st.session_state.meta.get("reasons", {})
slots = st.session_state.meta.get("slots") or {}
locked = set(state.locks())
retakes = progress.retakes(plan)
problems = progress.problems(evaluation)

if not modeled:
    st.warning(f"We don't have every rule for {words.major_name(profile['major'])} yet, so we can't build "
               "your plan for you. You can still add classes yourself, and the Switch major page lists this "
               "major's prep classes.", icon=":material/info:")


# ---- What each class is for

def kind(code, roles=roles, reasons=reasons):
    """(role, words): Major, Minor, GE, Writing, Retake or Free choice. Reads the current plan unless given another's."""
    return progress.kind(code, roles, reasons, retakes)


def units_of(codes):
    return sum(words.units(c) for c in codes)


def slot_name(areas):
    return " + ".join(words.area_name(a) for a in areas)


def board_years(rows, start_term, issues=(), interactive=True, grid=None, holds=None, kind=kind, apply_in=None):
    """The board's data: school years down, quarters across.

    `grid` is the four-year view (running totals and offering marks); `holds`
    maps a GE class the plan holds a place with to the areas it holds; `kind`
    says what each class is for; `apply_in` is the quarter to apply to a new major.
    """
    holds = holds or {}
    trouble = {(p["course"], p["term"]): words.needs_first(p) for p in issues}
    years, by_fall = [], {}
    for row in rows:
        term = row["term"]
        season, year = term.split()
        fall = int(year) - (season != "Fall")
        if fall not in by_fall:
            label = f"{fall}–{str(fall + 1)[-2:]}"
            sub = ""
            if fall == int(start_term.split()[1]) - (not start_term.startswith("Fall")):
                sub = "This year"
            by_fall[fall] = dict(label=label, sub=sub, quarters={})
            years.append(by_fall[fall])
        look = progress.quarter_state(row, start_term, profile["graduation"])
        marks, classes = [], []
        if row["past"]:
            for item in row["history"]:
                grade = "Now" if item.get("status") == "in_progress" else (item.get("grade") or "")
                classes.append(dict(code=item["course"], title=words.course_title(item["course"]), past=True,
                                    grade=grade, low=grade in LOW))
            units = f"{units_of([h['course'] for h in row['history']]):g} units" if row["history"] else ""
            empty = "No classes listed"
        else:
            total = units_of(row["codes"])
            units = f"{total:g} units" if row["codes"] else ""
            if term == start_term:
                marks.append(dict(text="Next up"))
            if term == apply_in:
                marks.append(dict(text="Apply"))
            if total > 20:
                marks.append(dict(text="Heavy", warn=True))
            if look == "late":
                marks.append(dict(text="After your goal", warn=True))
            for code in row["codes"]:
                role, tag = kind(code)
                issue = trouble.get((code, term), "")
                came = engine.next_after(plan, code)
                item = dict(code=code, title=f"Next after {came}. " * bool(came) + words.course_title(code), kind=role, tag=tag,
                            color=pictures.role_color(role), problem=issue)
                if code in holds:
                    item.update(slot=slot_name(holds[code]) + " GE", tag="Pick one", kind="ge",
                                title=f"Holding {code} for now", color=pictures.role_color("ge"))
                if interactive and code in locked:
                    item.update(locked=True, tag="Locked")
                if grid and grid["offerings"].get(term, {}).get(code) == "missing":
                    item["unsure"] = f"Not in the posted {term} sections. Check Schedule Builder."
                classes.append(item)
            empty = "Nothing planned"
        if term == profile["graduation"]:
            marks.append(dict(text="Your goal"))
        state_words = {"done": "done", "next": "next up", "plan": "planned", "empty": "nothing planned",
                       "late": "after your goal"}[look]
        running = (grid or {}).get("running", {}).get(term)
        total = f"{running['total']:g} of 180" if running and (row["past"] or row["codes"]) else ""
        by_fall[fall]["quarters"][season] = dict(
            term=term, state="past" if look == "done" else look, units=units, marks=marks, classes=classes,
            empty=empty, canAdd=not row["past"], total=total,
            label=", ".join(filter(None, [term, units, state_words, total and total + " units toward graduation"])))
    seasons = [s for s in SEASON_ORDER if any(s in y["quarters"] for y in years)]
    return years, seasons


def legend_for(years, issues):
    chips = [c for y in years for q in y["quarters"].values() for c in q["classes"] if not c.get("past")]
    present = {c["kind"] for c in chips}
    names = [(k, pictures.ROLES[k][0]) for k in ("major", "minor", "ge", "writing", "retake", "free") if k in present]
    if any(c.get("slot") for c in chips):
        names.append(("slot", "Dashed: a GE you pick"))
    if issues:
        names.append(("problem", "Red outline: can't take it yet"))
    return names


def before_words(grid):
    if not grid or not grid["before"]:
        return None
    return (f"{grid['before']:g} units before your first quarter",
            "from AP exams, transfer work or classes with no quarter listed. They count toward 180.")


# ---- Changing one class

def preview(new_quarters):
    """The problems a change would add and fix, before it's made."""
    trial = copy.deepcopy(plan)
    trial["quarters"] = new_quarters
    after = progress.problems(engine.evaluate(trial, profile))
    key = lambda p: (p["course"], p["term"])  # noqa: E731
    before = {key(p) for p in problems}
    now = {key(p) for p in after}
    return [p for p in after if key(p) not in before], [p for p in problems if key(p) not in now]


def show_effects(added, fixed):
    for row in added:
        st.markdown(f":red[:material/error:] **{row['course']}** in {row['term']}: {words.first_lower(words.needs_first(row))}. "
                    "You'd need to fix this.")
    for row in fixed:
        st.markdown(f":green[:material/check_circle:] Fixes **{row['course']}** in {row['term']}.")


def move_body(code, here):
    choices = [t for t in words.future_terms(start, summers=True) if t != here]
    term = st.selectbox("Move it to", choices, key=f"w_move_to_{code}")
    moved = {t: [c for c in codes if c != code] for t, codes in plan["quarters"].items()}
    moved[term] = moved[term] + [code]
    st.caption(f"{here} goes from {units_of(plan['quarters'][here]):g} to {units_of(moved[here]):g} units.")
    ui.unit_change(term, plan["quarters"][term], moved[term])
    added, fixed = preview(moved)
    show_effects(added, fixed)
    if away := offerings.problem(engine.CATALOG["courses"], code, term):
        st.markdown(f":orange[:material/event_busy:] {away}")
    if st.button("Move anyway" if added or away else f"Move to {term}", type="secondary" if added or away else "primary",
                 icon=":material/check:", key=f"move_{code}"):
        ui.show_message(state.move_class(code, term), f"Moved {code} to {term}.")
        st.rerun()


def swap_body(code, here):
    options = [c for c in st.session_state.meta.get("swaps", {}).get(code, []) if not state.planned_term(c)]
    pick = None
    if options:
        pick = st.radio("These count for the same thing:", options, format_func=words.course_label,
                        key=f"w_swap_pick_{code}")
        st.caption("Or search for any class:")
    other = ui.course_picker("Search for a class", f"w_swap_{code}")
    choice = other or pick
    if choice:
        swapped = {t: [choice if c == code else c for c in codes] for t, codes in plan["quarters"].items()}
        show_effects(*preview(swapped))
    if st.button("Swap", type="primary", icon=":material/swap_horiz:", disabled=choice is None,
                 key=f"swap_{code}"):
        ui.show_message(state.swap_class(code, choice), f"Swapped {code} for {choice}.")
        st.rerun()


def remove_body(code, here):
    role, tag = kind(code)
    if role == "free":
        st.write(f"{code} only fills units. Your plan will show if you drop under 180.")
    else:
        st.write(f"{code} counts for: {tag}. Your plan will show what's missing so you can fill it.")
    gone = {t: [c for c in codes if c != code] for t, codes in plan["quarters"].items()}
    show_effects(*preview(gone))
    if st.button("Remove it", type="primary", icon=":material/delete:", key=f"remove_{code}"):
        ui.show_message(state.remove_class(code), f"Removed {code}.")
        st.rerun()


@st.dialog("Change a class", on_dismiss="rerun")
def class_dialog(code):
    here = state.planned_term(code)
    if not here:
        st.write(f"{code} isn't in your plan anymore.")
        return
    role, tag = kind(code)
    st.markdown(f"**{code}** {words.course_title(code)}  \n:gray[{here} · {words.units(code):g} units · {tag}]")
    if came := engine.next_after(plan, code):
        st.markdown(f":material/arrow_forward: Next after {came}.")
    issue = next((p for p in problems if p["course"] == code), None)
    if issue:
        st.markdown(f":red[:material/error:] {issue['message']}")
    elif away := offerings.problem(engine.CATALOG["courses"], code, here):
        st.markdown(f":orange[:material/event_busy:] {away}")
    lock_key = f"w_lock_{code}"
    state.bind(lock_key, code in state.locks())
    st.toggle(f"Lock it in {here}", key=lock_key,
              on_change=lambda: state.set_lock(code, bool(st.session_state[lock_key])),
              help="A locked class stays put. You can't drag it, and Remake my plan keeps it there.")
    if code in state.locks():
        st.caption("Unlock it to move, swap or remove it.")
        return
    # A GE gets the same picker as Pick GEs, which checks every GE rule before it's saved.
    swap = "Replace" if role == "ge" else "Swap"
    action = st.segmented_control("What do you want to do?", ["Move", swap, "Remove"], default="Move",
                                  required=True, key=f"w_class_action_{code}")
    if action == "Replace":
        ge_replace.body(code, here)
    else:
        {"Move": move_body, "Swap": swap_body, "Remove": remove_body}[action](code, here)


@st.dialog("Add a class")
def add_dialog(term=None):
    code = ui.course_picker("Which class?", "w_add_plan")
    terms = words.future_terms(start, summers=True)
    term = st.selectbox("Which quarter?", terms, index=terms.index(term) if term in terms else 0,
                        key="w_add_plan_term")
    if code:
        added = {t: list(codes) for t, codes in plan["quarters"].items()}
        added[term] = added[term] + [code]
        ui.unit_change(term, plan["quarters"][term], added[term])
        show_effects(*preview(added))
    if st.button("Add it", type="primary", icon=":material/add:", disabled=code is None):
        ui.show_message(state.add_class(code, term), f"Added {code} to {term}.")
        st.rerun()


@st.dialog("Clear your plan?")
def clear_dialog():
    st.write(f"This removes every class from {start} on. Your grades stay.")
    if st.button("Yes, clear it", type="primary", icon=":material/delete:"):
        ui.show_message(state.clear_future(start), "Cleared your plan.")
        st.session_state.pop("choosing", None)
        st.rerun()


def picked():
    value = (st.session_state.get(BOARD_KEY) or {}).get("pick")
    if value:
        st.session_state.dialog = ("slot" if value in slots else "class", value)


def moved():
    value = (st.session_state.get(BOARD_KEY) or {}).get("move")
    if value and "|" in value:
        st.session_state.dialog = ("drop", value)


def drop(code, term):
    """A class dragged to another quarter: move it if nothing new breaks, else show why first."""
    here = state.planned_term(code)
    if not here or term == here or term not in TERMS or code in state.locks():
        return
    moved_plan = {t: [c for c in codes if c != code] for t, codes in plan["quarters"].items()}
    moved_plan[term] = moved_plan[term] + [code]
    added, fixed = preview(moved_plan)
    if added or offerings.problem(engine.CATALOG["courses"], code, term):
        st.session_state[f"w_move_to_{code}"] = term
        class_dialog(code)
        return
    extra = (" It also fixes " + words.join_and([f"{r['course']} in {r['term']}" for r in fixed]) + ".") if fixed else ""
    error = state.move_class(code, term)
    ui.show_message(error)
    if not error:
        # A toast is lost on the rerun that redraws the board, so say it at the top instead.
        st.session_state.flash_ok = f"Moved {code} to {term}. We checked prerequisites: nothing new to fix.{extra}"
    st.rerun()


def add_to():
    value = (st.session_state.get(BOARD_KEY) or {}).get("add")
    if value:
        st.session_state.dialog = ("add", value)


# ---- Route options (making or remaking the plan)

def options_view(locked):
    found = engine.make_routes(plan, profile, locked)
    # The GEs the planner picks become classes the student likes. Ones already in the plan stay when it only fills gaps.
    found = dict(found, routes=[likes.on_route(r, plan, profile, state.ge_likes(), locked, state.week()) for r in found["routes"]])
    if not found["routes"]:
        units.bar(counter, evaluation, profile["major"])
        st.warning("We couldn't build a plan with these goals. " + " ".join(found["messages"][:2]),
                   icon=":material/warning:")
        if not on_time.card(plan, profile, locked, state.locks()):
            st.caption("Try more units per quarter, allowing summer classes, or a later graduation quarter.")
        with st.container(horizontal=True, gap="small"):
            if done["quarters"] and st.button("Go back to my plan", icon=":material/arrow_back:"):
                st.session_state.pop("choosing", None)
                st.rerun()
            ui.goals_popover()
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
    line = labels[choice][1]
    late = finish and not route.get("meetsTarget")
    if finish and not late:
        line += f" You'd finish in **{finish}**, on time."
    elif finish:
        line += f" You'd finish in **{finish}**, after your goal of {profile['graduation']}."
    st.markdown(line)
    ui.over_note(route)
    new, why = state.with_route(route, found["start"])
    if late and not on_time.card(new, profile, locked, state.locks(), base=dict(route, reasons=why)):
        st.caption("Try more units per quarter or summer classes.")
    cols = st.container(horizontal=True)
    if cols.button("Use this plan", type="secondary" if late else "primary", icon=":material/check:"):
        error = state.apply_route(route, found["start"])
        if not error:
            st.session_state.pop("choosing", None)
        ui.show_message(error, "Your plan is ready.")
        st.rerun()
    if done["quarters"] and cols.button("Cancel"):
        st.session_state.pop("choosing", None)
        st.rerun()
    # Label the classes by what they'd count for in this new plan, not in the current one.
    after = engine.evaluate(new, profile)
    units.bar(counter, after, profile["major"], trial=True)
    counts = progress.roles(after)
    spots = route.get("slots", {})

    def new_kind(code):
        # A spot held for a GE is a GE, even when the audit fills that area with another class.
        return ("ge", "GE") if code in spots else kind(code, counts, why)

    rows, first = progress.timeline(plan, profile, new["quarters"])
    rows = [r for r in rows if not r["past"]]
    years, seasons = board_years(rows, first, interactive=False, kind=new_kind,
                                 apply_in=route["milestones"]["apply"]["term"] if profile.get("now") else None)
    pictures.board(years, seasons, key=f"route_{choice}", interactive=False,
                   legend=legend_for(years, ()))


def plan_for():
    """Before the first plan: which major it's for, and the way to change that first."""
    name = f"**{words.major_and_track(profile)}**"
    minor = f"the **{minors.name(profile['minor'])}**" if profile.get("minor") else "no minor"
    ask = f"You're still in {words.end(words.major_name(profile['now']))}" if profile.get("now") else (
        "Thinking of switching? Do that first.")
    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="plan_for"):
        st.markdown(f"This plan is for {name} with {minor}. {ask}")
        if st.button("Switch major", icon=":material/swap_horiz:", key="switch_first"):
            st.switch_page("app_pages/switch.py")


if not done["quarters"] and modeled:
    plan_for()
    st.header("Here's a plan that gets you there", anchor=False)
    st.caption("Pick a style you like, then press Use this plan. You can change any class after.")
    options_view(state.own_picks())
    st.stop()

if choosing:
    mode = st.session_state["choosing"]
    if mode == "fill":
        st.header("Fill the gaps", anchor=False)
        mine = state.own_picks()
        free = [c for codes in plan["quarters"].values() for c in codes if kind(c)[0] == "free"]
        locked, for_minor = engine.fill_locks(plan, profile, mine, free)
        if for_minor:
            st.caption("Adds what's still missing. Classes you added, moved or locked stay where they are. Others can "
                       "move or make room for your minor.")
        else:
            st.caption("Keeps every class in your plan and adds what's still missing.")
    else:
        st.header("Remake my plan", anchor=False)
        st.caption("Classes you added, moved or swapped yourself stay where they are.")
        locked = state.own_picks()
    options_view(locked)
    st.stop()


# ---- The plan, year by year

stale = [t for t in TERMS[:TERMS.index(start)] if plan["quarters"].get(t)]
if stale:
    st.info(f"You had classes planned for {', '.join(stale)}. Add how they went on My grades.",
            icon=":material/history_edu:")
    st.page_link("app_pages/grades.py", label="Go to My grades", icon=":material/arrow_forward:")

with st.container(horizontal=True, vertical_alignment="center", gap="small"):
    if st.button("Add a class", icon=":material/add:", type="primary"):
        st.session_state.dialog = ("add", start)
    if modeled and st.button("Remake my plan", icon=":material/refresh:",
                             help="Builds a new plan. Classes you added, moved or swapped yourself stay put."):
        st.session_state.choosing = "remake"
        st.rerun()
    if st.button("Clear my plan", icon=":material/delete:"):
        clear_dialog()
    ui.goals_popover()

if problems:
    st.markdown(f":red[:material/error:] **Fix {'this' if len(problems) == 1 else 'these'} first.** "
                "Moving the class to a later quarter usually works. Press it on the plan.")
    for row in problems:
        st.markdown(f"- **{row['course']}** in {row['term']}: {row['message']}")

look = view["outlook"]
if look["onTime"]:
    st.success(look["title"], icon=":material/check_circle:")
else:
    st.warning(f"**{look['title']}**\n\n" + "\n".join(f"- {r}" for r in look["reasons"]),
               icon=":material/schedule:")
    on_time.card(plan, profile, state.own_picks(), state.locks())
for note in look["notes"]:
    st.caption(f":material/info: {note}")

st.caption(":material/touch_app: Press a class to move, swap, lock or remove it. On a computer you can also drag it to another quarter.")
rows, _ = progress.timeline(plan, profile)
years, seasons = board_years(rows, start, problems, grid=view, holds=slots,
                             apply_in=switching_to and (switching_to["dates"].get("apply") or {}).get("term"))
pictures.board(years, seasons, key=BOARD_KEY, legend=legend_for(years, problems),
               on_pick=picked, on_add=add_to, on_move=moved, before=before_words(view))
if any(c.get("unsure") for y in years for q in y["quarters"].values() for c in q["classes"]):
    st.caption(":red[**?**] Not in that quarter's posted sections, so it may not be offered then. Check Schedule Builder.")
unposted = [t for t in view["running"] if t not in view["posted"] and plan["quarters"].get(t)]
if unposted:
    st.caption(f"Classes aren't posted yet for {unposted[0]} and later. Unless its department says otherwise, the "
               "plan assumes a class runs every Fall, Winter and Spring.")

if not done["complete"]:
    st.header("Still missing", anchor=False)
    for row in done["missing"][:6]:
        need = ", ".join(row.get("remaining", [])[:4])
        st.markdown(f"- {row['label']}" + (f": {need}" if need else ""))
    if done["units_left"]:
        st.markdown(f"- {done['units_left']:g} more units to reach 180")
    if modeled and st.button("Fill the gaps for me", type="primary", icon=":material/auto_fix_high:"):
        st.session_state.choosing = "fill"
        st.rerun()

if any(kind(c)[0] == "free" for codes in plan["quarters"].values() for c in codes):
    st.caption("**Free choice** classes only fill units so you reach 180. We picked ones with no prerequisites. "
               "Swap them for anything you like. Upper-division (numbered 100 and up) keeps your upper-division "
               "units on track.")

st.caption(look["note"])

skipped = profile.get("skipped") or []
if skipped:
    with st.expander(f"Classes you skipped ({len(skipped)})", icon=":material/block:", key="skipped_open"):
        st.caption("Your major or minor doesn't need these, so we leave them out when you remake your plan, fill gaps or pick "
                   "GEs. If you pick a major or minor that needs one, it comes back.")
        for code in skipped:
            with st.container(horizontal=True, vertical_alignment="center", gap="small"):
                st.markdown(f"**{code}** {words.course_title(code)} · {words.units(code):g} units" +
                            ("  \n:gray[Without a retake, your old grade stays in your GPA.]" if code in retakes else ""),
                            width="stretch")
                if st.button("Put it back", icon=":material/undo:", key=f"put_back_{code}"):
                    with st.spinner("Making room for it..."):
                        ui.show_message(state.put_back(code))
                    st.rerun()

checks = progress.double_checks(evaluation)
if checks:
    with st.expander(f"Double-check with an advisor ({len(checks)})", icon=":material/fact_check:"):
        st.caption("These usually work out. They depend on passing an earlier class or on registration rules.")
        for row in checks:
            st.markdown(f"- **{row['course']}** ({row['term']}): {row['message']}")
        st.page_link("app_pages/advisor.py", label="Put these on a sheet for your advisor",
                     icon=":material/support_agent:")

# Open a dialog requested by a click on the plan (dialogs must open during the script run).
request = st.session_state.pop("dialog", None)
if request:
    what, value = request
    if what == "class":
        class_dialog(value)
    elif what == "slot":
        ge_replace.dialog(value, more="Move, lock or remove it")
    elif what == "drop":
        drop(*value.split("|", 1))
    elif what == "add":
        add_dialog(value)
