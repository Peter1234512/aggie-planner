"""Small building blocks shared by every page."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from backend import minors, ontime
from backend.sections import CLASS_SEARCH, SAVED

from . import account, device, engine, sharing, state, words
from .engine import TERMS

STATE_BADGES = {
    "done": ("Done", "green", ":material/check_circle:"),
    "in_progress": ("Taking now", "blue", ":material/pending:"),
    "planned": ("Planned", "blue", ":material/event:"),
    "low": ("Needs a retake", "red", ":material/error:"),
    "needed": ("Still needed", "orange", ":material/radio_button_unchecked:"),
}


def show_message(error, success=None):
    """Errors stay on screen; successes are a short toast."""
    if error:
        st.session_state.flash = error
    elif success:
        st.toast(success, icon=":material/check:")


def flash():
    message = st.session_state.pop("flash", None)
    if message:
        st.error(message, icon=":material/error:")
    note = st.session_state.pop("flash_info", None)
    if note:
        st.info(note, icon=":material/info:")
    done = st.session_state.pop("flash_ok", None)
    if done:
        st.success(done, icon=":material/check_circle:")


def begin():
    """The top of a page: the phone styles (phone.css), then any message left from the last run.

    Messages get their own box, so one showing up doesn't move the rest of the page. When it did, open
    menus and forms closed. They also pop up for a moment, because the student may be far down the page.
    """
    st.html(Path(__file__).parent / "phone.css")
    waiting = [(st.session_state.get(kind), icon) for kind, icon in
               (("flash", ":material/error:"), ("flash_info", ":material/info:"), ("flash_ok", ":material/check:"))]
    with st.container(key="messages"):
        flash()
    for message, icon in waiting:
        if message:
            st.toast(message, icon=icon, duration="long")


def badge(kind):
    label, color, icon = STATE_BADGES[kind]
    st.badge(label, color=color, icon=icon)


def graduation_options():
    return [t for t in TERMS if t.startswith("Spring") or t.startswith("Winter") or t.startswith("Fall")
            or t.startswith("Summer")]


SWITCHING = {True: "No, I'm staying", False: "Yes or maybe"}  # state.profile()["decided"]


def _picked_major():
    """During setup: whether the student picked a major. The saved one starts as Data Science, which they didn't choose."""
    return st.session_state.get("major_picked", False) or state.profile()["major"] != state.DEFAULT_PROFILE["major"]


def goals_form(where, submit=None):
    """Major, track, minor, graduation quarter, units per quarter and summers.

    Each answer saves as soon as it changes, so the track list always matches
    the major. `submit` adds a button that marks setup as finished. Setup also starts
    with no major picked, and asks whether the student is thinking of switching.
    """
    p = state.profile()
    picked = not submit or _picked_major()
    keys = {name: f"w_goal_{name}_{where}" for name in ("major", "minor", "graduation", "load", "summers")}
    state.bind(keys["major"], p["major"] if picked else None)
    state.bind(keys["graduation"], p["graduation"])
    state.bind(keys["load"], min(max(p["load"], state.LOADS[0]), state.LOADS[-1]))
    state.bind(keys["summers"], p["summers"])

    def save(**changes):
        ui_error = state.set_profile(**changes)
        show_message(ui_error)

    def save_major():
        major = st.session_state[keys["major"]]
        tracks = dict(state.profile().get("tracks") or {})
        choices = engine.tracks_for(major)
        if choices and tracks.get(major) not in choices:
            tracks[major] = next(iter(choices))
        st.session_state.major_picked = True
        save(major=major, tracks=tracks)

    now = p.get("now")
    major = st.selectbox("Which major is your plan for?" if now else "What's your major?", words.major_ids(), key=keys["major"], on_change=save_major,
                         format_func=words.major_name, index=0 if picked else None, placeholder="Type or pick your major",
                         help=f"You're in {words.major_name(now)} until you say you're in the new major." if now else
                         "Pick the major you're in now. You can explore other majors on the Switch major page.")
    if not picked:
        st.button("Pick your major first", type="primary", icon=":material/check:", disabled=True, key=f"goals_wait_{where}")
        return
    choices = engine.tracks_for(major)
    if len(choices) > 1:
        track_key = f"w_goal_track_{where}_{major}"
        current = (p.get("tracks") or {}).get(major)
        state.bind(track_key, current if current in choices else next(iter(choices)))

        def save_track():
            tracks = dict(state.profile().get("tracks") or {})
            tracks[major] = st.session_state[track_key]
            save(tracks=tracks)

        st.segmented_control("Which track?", list(choices), format_func=choices.get, required=True,
                             key=track_key, on_change=save_track)
    if submit:
        key = f"w_goal_decided_{where}"
        state.bind(key, p.get("decided"))
        st.segmented_control("Are you thinking of switching majors?", list(SWITCHING), format_func=SWITCHING.get, key=key,
                             on_change=lambda: save(decided=st.session_state[key]),
                             help="Your plan is built from your major, so it's easier to decide first. You can change your mind later.")
    allowed = [None, *engine.minor_ids(major)]
    state.bind(keys["minor"], p.get("minor") if p.get("minor") in allowed else None)
    st.selectbox("Do you want a minor?", allowed, key=keys["minor"], format_func=lambda m: minors.name(m) if m else "No minor", placeholder="No minor",
                 on_change=lambda: save(minor=st.session_state[keys["minor"]]),
                 help="A minor is a smaller set of classes in another subject. Type to search. You can compare them on the Switch "
                      "major page.")
    out = list(dict.fromkeys(minors.name(m).split(" (")[0].removesuffix(" minor") for m in minors.ids() if m not in allowed))
    if out:
        st.caption(f"Not listed: {words.join_and(out)}. Students in your major can't add {'it' if len(out) == 1 else 'them'}. "
                   "Switch major says why.")
    st.selectbox("When do you want to graduate?", graduation_options(), key=keys["graduation"],
                 on_change=lambda: save(graduation=st.session_state[keys["graduation"]]),
                 help="Most students finish in the Spring of their fourth year.")
    st.select_slider("How many units would you like each quarter?", options=list(state.LOADS),
                     key=keys["load"], on_change=lambda: save(load=int(st.session_state[keys["load"]])),
                     help="Full time is 12 or more. 15 units every quarter finishes 180 units in 4 years.")
    st.caption("This is what you'd prefer, not a hard limit. If you need more to graduate on time, your plan goes over it in as few places "
               "as it can and tells you where.")
    st.toggle("I'm okay taking summer classes", key=keys["summers"],
              on_change=lambda: save(summers=bool(st.session_state[keys["summers"]])))
    if not submit:
        _heavier(p, f"w_goal_heavier_{where}", save)
        return
    waiting = p.get("decided") is None
    if st.button("Say if you might switch first" if waiting else submit, type="primary", icon=":material/check:", disabled=waiting,
                 key=f"goals_done_{where}"):
        show_message(state.set_profile(ready=True))
        if not state.decided():
            st.switch_page("app_pages/switch.py")
        st.rerun()


def _heavier(p, key, save):
    """The quarters the student allowed more units in, so they can take that back."""
    heavier = {t: n for t, n in (p.get("heavier") or {}).items() if n > p["load"]}
    if not heavier:
        return
    state.bind(key, list(heavier))
    st.multiselect("Quarters with more units", list(heavier), key=key, format_func=lambda t: f"{t}: up to {heavier[t]:g}",
                   on_change=lambda: save(heavier={t: n for t, n in heavier.items() if t in st.session_state[key]}),
                   help="You picked these to graduate on time. Remove one and your next new plan tries to stay at your usual units there.")


def goal_line():
    p = state.profile()
    parts = [words.plan_major(p)]
    track = engine.profile_tracks(p).get(p["major"])
    if track and len(engine.tracks_for(p["major"])) > 1:
        parts.append(engine.tracks_for(p["major"])[track])
    if p.get("minor"):
        parts.append(minors.name(p["minor"]))
    parts += [f"graduate by {p['graduation']}", f"{p['load']} units a quarter",
              "summers okay" if p["summers"] else "no summer classes"]
    return " · ".join(parts)


def goals_popover():
    with st.popover("Change my goals", icon=":material/tune:"):
        goals_form("popover")
        st.caption("Changes save right away.")


def save_controls(where):
    """Save to a file, open a file, or start over."""
    st.download_button("Save my plan", state.export_text(), file_name="my-aggie-plan.json",
                       mime="application/json", icon=":material/download:", on_click="ignore",
                       key=f"save_{where}", width="stretch",
                       help="Downloads a small file. Open it here later to pick up where you left off.")
    if st.session_state.get("unopened"):
        st.download_button("Get the plan we couldn't open", st.session_state.unopened, file_name="my-old-aggie-plan.json",
                           mime="application/json", icon=":material/download:", key=f"unopened_{where}", width="stretch",
                           help="Your browser remembered this plan, but the app can't open it. The file still lists your classes and grades.")
    upload = st.file_uploader("Open a saved plan", type=["json"], key=f"open_{where}_{st.session_state.revision}",
                              help="Pick a file you saved with Save my plan.")
    if upload is not None:
        error = state.import_text(upload.getvalue().decode("utf-8", errors="replace"))
        show_message(error, "Opened your saved plan.")
        st.rerun()


@st.dialog("Start over?")
def start_over():
    st.write("This clears your classes, grades and plan from this tab and this device" + (", and from your account" if account.me() else "")
             + ". Save your plan first if you might want it back.")
    if sharing.mine()["sent"]:
        st.write("It also deletes the ratings you shared with other students.")
    cols = st.container(horizontal=True)
    if cols.button("Yes, start over", type="primary", icon=":material/delete:"):
        sharing.turn(False)
        st.session_state.unopened = None
        state.reset()
        st.rerun()
    if cols.button("Keep my plan"):
        st.rerun()


@st.dialog("Try a sample student?")
def sample_dialog():
    st.write("This shows a made-up Data Science student who failed one class, so you can see how "
             "everything works. It replaces what's in this tab now.")
    cols = st.container(horizontal=True)
    if cols.button("Show the sample", type="primary", icon=":material/person:"):
        state.load_sample()
        st.rerun()
    if cols.button("Cancel"):
        st.rerun()


def try_sample(where, label="Try a sample student"):
    if st.button(label, icon=":material/person:", key=f"sample_{where}", width="stretch"):
        if state.has_data():
            sample_dialog()
        else:
            state.load_sample()
            st.rerun()


def page_head(title, line=None, tools=None):
    """Every page starts the same way: a banner with the answer first, then the plan menu.

    The banner has the UC Davis drawing at the right (theme.css, .st-key-page_banner).
    `tools` draws extra controls (like Change my goals) next to the menu.
    """
    with st.container(key="page_banner", gap="small"):
        st.title(title, anchor=False)
        if line:
            st.markdown(line)
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            if tools:
                with st.container(key="banner_tools", width="content"):
                    tools()
            plan_menu()
            device.remember()


def plan_menu():
    """Save, open, sample and start over, kept out of the way until needed."""
    with st.popover("Your plan", icon=":material/folder_open:", key="plan_menu"):
        st.caption(device.status())
        save_controls("menu")
        try_sample("menu")
        if account.me() and state.is_sample():
            if st.button("Back to my plan", icon=":material/undo:", key="back_to_mine", width="stretch"):
                show_message(account.reopen(), "This is your own plan again.")
                st.rerun()
        elif st.button("Start over", icon=":material/restart_alt:", key="start_over_menu", width="stretch"):
            start_over()


def undo_bar():
    """After a major switch or a new minor: say what changed and offer the way back."""
    before = st.session_state.before
    if not before:
        return
    major, minor, old = state.profile()["major"], state.profile().get("minor"), before.get("minor")
    if change := before.get("change"):
        kind, code, *rest = [*change, ""][:max(2, len(change))]
        said = {"swap": f"**You swapped {code} for {rest[0] if rest else 'another class'}**" + (f" and added {rest[1]}" if rest[1:] else ""),
                "add": f"**You added {code}**", "remove": f"**You removed {code}**",
                "on_time": f"**You changed this plan to graduate by {state.profile()['graduation']}**"}[kind] + "."
        what, undo = "plan", "Undo the swap" if kind == "swap" else "Undo it"
    elif major == before["major"] and before.get("now") and not state.profile().get("now"):
        said, what, undo = f"**You said you're in {words.major_name(major)} now.**", "answer", "Undo it"
    elif major != before["major"]:
        said = f"**You switched majors in this plan:** {words.major_name(before['major'])} → {words.major_name(major)}"
        what, undo = "major", "Undo the switch"
    elif minor and minor != old:
        said, what, undo = f"**You added a minor to this plan:** {minors.name(minor)}", "minor", "Undo the minor"
    elif old and not minor:
        said, what, undo = f"**You dropped a minor from this plan:** {minors.name(old)}", "minor", "Undo it"
    elif len(state.profile().get("skipped") or ()) >= len(before.get("skipped") or ()):
        said, what, undo = "**You updated this plan.**", "plan", "Undo it"
    else:
        said, what, undo = "**You put back a class you had skipped.**", "list of skipped classes", "Undo it"
    with st.container(border=True, key="card_undo", horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown(f":material/swap_horiz: {said}")
        if st.button(undo, icon=":material/undo:",
                     help=f"Puts back your old {'plan' if what == 'plan' else what + ' and plan'}, without changes you made "
                          "since. Grades you added stay."):
            error = state.undo_switch()
            show_message(error, "Your old plan is back.")
            if not error:
                state.forget_widgets()
            st.rerun()
        if st.button("Keep it", type="tertiary"):
            state.forget_undo()
            st.rerun()


def class_search_note(sections):
    """Say where Class Search times came from and when. `sections` is {quarter: [section]}."""
    used = [(term, b) for term, rows in sections.items() for b in rows if b.get("source") == CLASS_SEARCH]
    if used:
        first = min(b.get("copied") or SAVED[term][b["course"].split()[0]] for term, b in used)
        how = "copied" if any(b.get("copied") for _, b in used) else "saved"
        st.caption(f"Some of these times are from UC Davis [Class Search]({CLASS_SEARCH}), {how} {words.day_year(first)}. "
                   "Its list leaves out rooms, and times and teachers can change: check there before you register.")


def need_setup():
    """Stop a page politely until the student has set goals."""
    if state.profile().get("ready"):
        return False
    st.info("First, tell us your major and when you want to graduate.", icon=":material/flag:")
    st.page_link("app_pages/home.py", label="Go to Home to get started", icon=":material/arrow_forward:")
    return True


def unit_change(term, before, after):
    """Say the quarter's new unit total before a class goes in, and warn when it's over the student's limit."""
    unit_line(term, sum(words.units(c) for c in before), sum(words.units(c) for c in after))


def unit_line(term, now, then):
    limit = engine.limit(state.profile(), term)
    st.caption(f"{term} stays at {now:g} units." if now == then else f"{term} goes from {now:g} to {then:g} units.")
    if then > limit and then > now:
        st.warning(f"That's more than the {limit} units a quarter you'd like.", icon=":material/warning:")


def over_note(route):
    """Say which quarters of a new plan have more units than the student would like, and why."""
    p = state.profile()
    note = words.over_note(route.get("over"), p["load"], p["graduation"])
    if note:
        most = max(route["over"].values())
        st.info(note + (f" {pass_note(most)}" if most > ontime.PASS_ONE else ""), icon=":material/stacks:")


def pass_note(most):
    """How UC Davis sign-up works for a quarter with this many units."""
    return (f"UC Davis lets you sign up for {ontime.PASS_ONE} units in Pass One and {ontime.PASS_TWO} in Pass Two"
            + (f". To go over {ontime.PASS_TWO}, add the last class in Schedule Adjustment, if it still has room" if most > ontime.PASS_TWO else "")
            + f" ([catalog ↗]({ontime.SOURCE})). Ask an advisor before a heavy quarter.")


def times_words(term, codes, code, week):
    """Whether a planned class fits the week. Never says it fits when its times aren't posted."""
    if engine.times_fit(term, codes, code, week):
        return "posted times fit your week"
    return "times are posted, but they clash" if engine.has_times(term, code, week) else "no times yet"


def course_label(code):
    """VEN 003 · Introduction to Winemaking · GE: Science & Engineering, Social Sciences."""
    areas = engine.ge_areas(code)
    return words.course_label(code) + (" · GE: " + ", ".join(map(words.area_name, areas)) if areas else "")


def course_picker(label, key, placeholder="Type a class like STA 35A or a word like statistics"):
    """Search box + list of matches. Returns a course code or None."""
    query = st.text_input(label, key=f"{key}_query", placeholder=placeholder, type="search")
    matches = engine.search_courses(query) if query.strip() else []
    if query.strip() and not matches:
        st.caption(f"No classes match “{query.strip()}”. Try the subject and number, like MAT 21A, "
                   "or one word from the name, like wine.")
    if not matches:
        return None
    return st.selectbox("Matching classes", matches, key=f"{key}_pick_{query}", format_func=course_label,
                        label_visibility="collapsed")
