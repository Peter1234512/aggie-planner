"""Plan B checks that need the degree rules: stand-in classes and moving a class.

A stand-in counts for the same thing in your plan (the plan's own swap list, or
another class in the same GE area for a GE spot), isn't missing from its
department's posted schedule that quarter (backend/planb.offered), and swapping
it in adds no prerequisite problems and doesn't make the plan finish later. Moving a class tries the next quarter it can
be offered and says what else would have to wait. Every check runs the planner's
own evaluation on a copy of the plan, like the Graduation plan page's previews.
"""
import copy

import streamlit as st

from backend.degree import term_rank
from backend.planb import backups, offered, reshuffle

from . import engine, progress, words
from .engine import CATALOG, TERMS

TRIES = 8  # stand-ins checked for each class
SHOW = 3


# How much a class's prerequisite check worries the planner. A change "adds a problem" when a
# class's check rises to review or missing, like MAT 021C once MAT 021B moves into the same quarter.
SEVERITY = {"met": 0, "conditional": 1, "review": 2, "missing": 3}


def _status(plan, profile):
    evaluation = engine.evaluate(plan, profile)
    checks = {c["course"]: c for c in evaluation["checks"]}
    return checks, progress.finish(plan, profile, evaluation)


def _worse(before, after):
    """Does `after` finish later than `before`, or stop finishing at all?"""
    if before["complete"] and not after["complete"]:
        return True
    if before["on_time"] and not after["on_time"]:
        return True
    return bool(before["complete"] and after["complete"] and term_rank(after["last"]) > term_rank(before["last"]))


def _compare(plan, profile, trial, renamed=None):
    """(classes whose check gets worse, as (course, term), and whether the plan finishes later).
    renamed: {stand-in: the class it replaces}, so a stand-in is compared with that class."""
    checks, done = _status(plan, profile)
    trial_checks, trial_done = _status(trial, profile)
    added = []
    for course, row in trial_checks.items():
        old = checks.get((renamed or {}).get(course, course))
        level = SEVERITY.get(row["status"], 2)
        if level >= 2 and level > (SEVERITY.get(old["status"], 2) if old else 0):
            added.append((course, row["term"]))
    return sorted(added, key=lambda p: (term_rank(p[1]), p[0])), _worse(done, trial_done)


def retake(plan, code):
    """Is `code` planned again after a failed or low grade?"""
    from backend.gpa import LOW
    return any(h["course"] == code and h.get("grade") in LOW for h in plan["history"])


def candidates(plan, profile, meta, code, term):
    """Classes that count for the same thing as `code`, best first."""
    planned = {c for codes in plan["quarters"].values() for c in codes}
    done = {h["course"] for h in plan["history"] if h.get("grade") not in (None, "F", "NP", "W", "I")}
    done.update(profile.get("skipped") or ())
    found = list(meta.get("swaps", {}).get(code, []))
    for area in meta.get("slots", {}).get(code, []):
        options = engine.ge_options(plan, profile, area, term).get("options", [])
        found += [o["course"] for o in sorted(options, key=lambda o: not o.get("offered")) if o.get("addable", True)]
    return [c for c in dict.fromkeys(found) if c != code and c not in planned and c not in done]


def stand_ins(plan, profile, meta, code, term):
    """Up to SHOW stand-ins that keep the plan working, each with "posted" (in this quarter's
    posted sections) or not (that quarter isn't posted yet), and how many were checked."""
    keep, checked = [], 0
    for other in candidates(plan, profile, meta, code, term):
        if checked >= TRIES or len(keep) >= SHOW:
            break
        where = offered(CATALOG.get("available", {}), other, term)
        if where == "missing":
            continue
        checked += 1
        trial = copy.deepcopy(plan)
        trial["quarters"][term] = [other if c == code else c for c in trial["quarters"][term]]
        added, worse = _compare(plan, profile, trial, {other: code})
        if not added and not worse:
            keep.append(dict(course=other, posted=where == "posted"))
    return keep, checked


def move(plan, profile, code, term):
    """Taking `code` in the next quarter it can be offered instead: dict(term, added, worse), or None.
    added: the (class, quarter) pairs that would then need it first."""
    summers = profile.get("summers")
    later = [t for t in TERMS[TERMS.index(term) + 1:] if summers or not t.startswith("Summer")]
    target = next((t for t in later if offered(CATALOG.get("available", {}), code, t) != "missing"), None)
    if target is None:
        return None
    trial = copy.deepcopy(plan)
    trial["quarters"][term] = [c for c in trial["quarters"][term] if c != code]
    trial["quarters"][target] = trial["quarters"].get(target, []) + [code]
    added, worse = _compare(plan, profile, trial)
    return dict(term=target, added=added, worse=worse)


# ---- The Plan B card on Weekly schedule

def _some(names, most=3):
    names = list(names)
    return words.join_and(names) if len(names) <= most else ", ".join(names[:most]) + f" and {len(names) - most} more"


def _meeting(m):
    return f"{m.get('kind', '')} {words.days_text(m['days'])} {words.minutes_text(m['start'])}"


def section_text(found, current):
    """**A02** (CRN 27945): same lecture, Discussion Tue 5:10pm."""
    crn = f" (CRN {found['crn']})" if found["crn"] else ""
    if found["same_lecture"]:
        what = "same lecture, " + ", ".join(_meeting(m) for m in found["changed"]) if found["changed"] else "same times"
    else:
        what = ", ".join(_meeting(m) for m in found["changed"]) or "same times"
    if found["instructor"] != "TBA" and not found["same_professor"] and current:
        what += f", with {found['instructor']}"
    return f"**{found['id']}**{crn}: {what}"


def review_class(plan, profile, meta, term, code, chosen, sections, blocked, preferences, pins):
    """Everything Plan B says about one class: lines for the page and for the copied list."""
    current = next((b for b in chosen if b["course"] == code), None)
    page, copied, keep = [], [], []
    if current:
        top, fit, total = backups(code, chosen, sections.get(code, []), blocked)
        if top:
            page.append(f"**Other sections that fit your week** ({'all ' if fit == total else ''}{fit}"
                        + ("" if fit == total else f" of {total}") + "): "
                        + "; ".join(section_text(f, current) for f in top) + ".")
            copied.append("Backup sections: " + "; ".join(f"{f['id']}" + (f" CRN {f['crn']}" if f["crn"] else "")
                                                          for f in top))
        elif total:
            moves = reshuffle(code, chosen, sections, blocked, preferences, pins)
            if moves:
                text = "; ".join(f"{c} {old} → {section_text(new, None)}" for c, old, new in moves)
                page.append(f"**No other section fits as is.** This reshuffle works: {text}.")
                copied.append("Reshuffle: " + "; ".join(f"{c} {new['id']}" + (f" CRN {new['crn']}" if new["crn"] else "")
                                                       for c, _, new in moves))
            else:
                page.append(f"**None of its {total} other sections fit** with your other classes and busy times.")
        else:
            page.append("It has only this one section.")
    elif code in sections:
        page.append("Backup sections show once your classes fit together in a schedule.")
    else:
        page.append("No section times yet, so we can't list backup sections. Add them below if you have them.")

    if retake(plan, code):
        page.append("**It's a retake**, so we don't suggest other classes.")
    else:
        keep, checked = stand_ins(plan, profile, meta, code, term)
        if keep:
            page.append("**Stand-ins that keep your plan working:** "
                        + ", ".join(f"{k['course']}" + (f" (posted for {term})" if k["posted"] else "") for k in keep)
                        + ".")
            copied.append("Stand-ins: " + ", ".join(k["course"] for k in keep))
        elif checked:
            page.append(f"No stand-in: none of the {words.plural(checked, 'class', 'classes')} that count the "
                        "same keeps your plan on time.")
        else:
            page.append("No stand-in: nothing else counts the same way in your plan.")

    later = move(plan, profile, code, term)
    urgent = bool(later and (later["added"] or later["worse"]))
    if later is None:
        page.append("**If you can't get in:** we can't find a later quarter for it in your plan.")
    elif urgent:
        held = _some(c for c, _ in later["added"])
        why = [f"hold up {held}"] if held else []
        if later["worse"]:
            why.append("make your plan finish later")
        cost = f"waiting until {later['term']} would " + " and ".join(why)
        page.append(f"**If you can't get in:** {cost}. Try hardest for this one.")
        copied.append(f"If you can't get in: {cost}")
    else:
        page.append(f"**If you can't get in:** take it in {later['term']} instead. Your plan still works.")
        copied.append(f"If you can't get in: {later['term']}")
    return dict(code=code, current=current, urgent=urgent, page=page, copied=copied,
                stand_ins=[k["course"] for k in keep], later=later["term"] if later else None)


def card(plan, profile, meta, term, courses, chosen, sections, blocked, preferences, pins):
    """Plan B for one quarter: backups, stand-ins and what waiting would cost, class by class.
    Returns what it found for each class, for the watch list."""
    found = [review_class(plan, profile, meta, term, code, chosen, sections, blocked, preferences, pins)
             for code in courses]
    urgent = [f["code"] for f in found if f["urgent"]]
    with st.container(border=True, key="card_planb"):
        st.subheader("Plan B: if a class is full", anchor=False)
        st.caption("Have backups ready before your registration time, so a full class doesn't cost you a "
                   "quarter. We don't know which seats are open: check them in Schedule Builder.")
        if urgent:
            st.markdown(f":material/priority_high: **Get these first:** {words.join_and(urgent)}. "
                        "Other classes in your plan wait on them.")
        for f in found:
            mine = (f" · your section **{f['current']['id']}**" + (f" (CRN {f['current']['crn']})"
                    if f["current"].get("crn") else "")) if f["current"] else ""
            st.markdown(f"**{f['code']}** {words.course_title(f['code'])}{mine}  \n"
                        + "\n".join(f"- {line}" for line in f["page"]))
        with st.popover("Copy my Plan B", icon=":material/content_copy:"):
            st.caption("Keep it handy for your registration time.")
            st.code(copy_text(term, found, urgent), language=None, wrap_lines=True)
        sources = sorted({b.get("source") for b in chosen if str(b.get("source", "")).startswith("https://")})
        st.caption("Stand-ins count for the same thing in your plan, and the app's own check says swapping one "
                   "in adds no prerequisite problems and doesn't make you finish later. Waiting a quarter is "
                   "checked the same way. Confirm big changes with an advisor. A class counts as not offered "
                   "only when its department's full schedule is posted without it."
                   + (" Sections and CRNs: " + ", ".join(f"[posted schedule ↗]({s})" for s in sources) + "."
                      if sources else ""))
    return found


def copy_text(term, found, urgent):
    lines = [f"{term} registration: Plan B"]
    if urgent:
        lines.append("Get these first: " + ", ".join(urgent))
    for f in found:
        mine = f" section {f['current']['id']}" + (f", CRN {f['current']['crn']}" if f["current"].get("crn") else "") \
            if f["current"] else ""
        lines += ["", f"{f['code']}{mine}"] + [f"  {line}" for line in f["copied"]]
    return "\n".join(lines) + "\n"
