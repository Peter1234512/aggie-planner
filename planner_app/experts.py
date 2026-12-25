"""Press a professor's name to see their title, papers and grants from Aggie Experts (backend/experts.py asks for them)."""
from __future__ import annotations

import datetime as dt
from html import escape

import streamlit as st

from backend import experts

from . import words

DAY = 24 * 60 * 60  # Every student shares one copy for a day. Papers change weekly there, and grants every three months.
VIEW = "expert_view"  # Whose profile the pop-up shows. The last one is open; the ones before it are for Back.
REVIEW = ":orange-badge[needs review]"
AUTHORS, AREAS, LINKS, ABOUT = 6, 8, 5, 600


@st.cache_data(ttl=DAY, max_entries=26, show_spinner=False)
def _people(letter):
    return experts.people(letter)


@st.cache_data(ttl=DAY, max_entries=1000, show_spinner=False)
def _profile(expert):
    return experts.profile(expert)


def button(name, subject, where, label=None):
    """The name as a button that looks like a link, or a plain button with a label of its own.

    subject: like "STA", the class they teach, to check it's the same person.
    """
    if st.button(label or name, key=f"expert_{where}_{subject}_{name}", type="secondary" if label else "tertiary", icon=":material/school:",
                 help=f"See {name}'s title, papers and grants"):
        st.session_state[VIEW] = [dict(name=name, subject=subject)]
        pop_up()


@st.dialog("Professor and research", width="large")
def pop_up():
    with st.container(key="expert_body"):
        body()


def _open(**view):
    st.session_state[VIEW] = [*st.session_state[VIEW], view]


def _back():
    st.session_state[VIEW] = st.session_state[VIEW][:-1]


def body():
    view = st.session_state[VIEW][-1]
    if len(st.session_state[VIEW]) > 1:
        st.button("Back", icon=":material/arrow_back:", type="tertiary", key="expert_back", on_click=_back)
    try:
        with st.spinner(f"Asking Aggie Experts about {view['name']}..."):
            found = dict(status="match", people=[view]) if view.get("id") else experts.match(
                view["name"], view["subject"], [p for letter in experts.letters(view["name"]) for p in _people(letter)])
            person = _profile(found["people"][0]["id"]) if found["status"] in ("match", "likely") else None
    except experts.Unreachable:
        st.warning(f"**We couldn't reach Aggie Experts**, so we can't show {view['name']}'s research right now. Try again in a minute.",
                   icon=":material/cloud_off:")
        st.button("Try again", icon=":material/refresh:", key="expert_again")
        return
    if found["status"] == "choose":
        _choose(view["name"], found["people"])
    elif found["status"] == "many":
        st.info(f"**We can't tell who {view['name']} is.** {len(found['people'])} people on Aggie Experts could have this name. Look for "
                "their department there.", icon=":material/person_search:")
        st.link_button("Open Aggie Experts", experts.SITE, icon=":material/open_in_new:")
    elif not person:
        _nobody(view["name"])
    else:
        if found["status"] == "likely":
            _likely(view["name"], found)
        _person(person)


# ---- When we can't be sure
def _nobody(name):
    st.info(f"**No Aggie Experts research profile found for {name}.** It lists UC Davis faculty and researchers, but "
            "not every lecturer or graduate student who teaches. That says nothing about their teaching.", icon=":material/person_search:")
    st.link_button("Open Aggie Experts", experts.SITE, icon=":material/open_in_new:")


def _likely(name, found):
    person = found["people"][0]
    if found["why"] == "name":
        why = f"The class list only says “{name}”, and this is the one person with that name in the department that teaches the class."
    elif person["department"]:
        why = f"The name is the same, but we couldn't confirm that their department there, {person['department']}, teaches this class."
    else:
        why = "The name is the same, but Aggie Experts doesn't say which department they're in."
    st.markdown(f"**Likely match, check it's them.** {REVIEW} {why}")


def _choose(name, people):
    st.markdown(f"**We're not sure who this is.** {REVIEW} We only have the name “{name}”, so check the department. "
                f"Is it {'this person' if len(people) == 1 else 'one of them'}?")
    for p in people:
        full = f"{p['given']} {p['family']}"
        with st.container(horizontal=True, vertical_alignment="center"):
            st.button(full, key=f"expert_pick_{p['id']}", icon=":material/person:", on_click=_open, kwargs=dict(id=p["id"], name=full))
            st.caption(" · ".join(x for x in (p["title"], p["department"]) if x))
    st.link_button("Look on Aggie Experts", experts.SITE, icon=":material/open_in_new:", type="tertiary")


# ---- The profile
def _person(p):
    st.header(p["name"], anchor=False)
    lines = [f"<p><b>{escape(title or 'Researcher')}</b>{f' · {escape(department)}' if department else ''}</p>" for title, department in p["roles"]]
    if p["pronouns"]:
        lines.append(f'<p class="expert-note">{escape(p["pronouns"])}</p>')
    if p["areas"]:
        lines.append(f"<p><b>Research areas:</b> {escape(', '.join(p['areas'][:AREAS]))}</p>")
    if p["about"]:
        short = p["about"] if len(p["about"]) <= ABOUT else p["about"][:ABOUT].rsplit(" ", 1)[0] + "…"
        lines.append(f"<p>{escape(short)}</p>")
    st.html(f'<div class="expert">{"".join(lines)}</div>')
    with st.container(horizontal=True, gap="small"):
        st.link_button("Full profile", p["url"], icon=":material/open_in_new:")
        for link in p["links"][:LINKS]:
            st.link_button(link["label"], link["url"], icon=":material/language:")
        if p["orcid"]:
            st.link_button("ORCID", f"https://orcid.org/{p['orcid']}", icon=":material/badge:")
        for number in p["scopus"][:1]:
            st.link_button("Scopus", f"https://www.scopus.com/authid/detail.uri?authorId={number}", icon=":material/badge:")
    _papers(p)
    _grants(p)
    ids = ", ".join(x for x in (f"ORCID iD {p['orcid']}" if p["orcid"] else "", f"UC Davis ARK ID `{p['ark']}`" if p["ark"] else "") if x)
    st.caption((f"{ids}. " if ids else "") + f"From [Aggie Experts ↗]({p['url']}){_updated(p['updated'])}. Computers match papers to people there, so there can "
               "be mistakes, and a title can be out of date. We leave out email addresses.")


def _updated(day):
    try:
        return f", updated {words.day_year(dt.date.fromisoformat(day).isoformat())}"
    except ValueError:
        return ""


def _count(shown, total, word):
    return f"The {shown} newest of {total}" if total > shown else words.plural(total, word)


def _papers(p):
    if not p["papers"]:
        return
    st.subheader("Papers and books", anchor=False)
    st.caption(_count(len(p["papers"]), p["papers_total"], "publication") + ".")
    st.html(f'<ul class="expert">{"".join(map(_paper, p["papers"]))}</ul>')
    if people := experts.colleagues(p):
        st.markdown("**UC Davis co-authors.** Press a name to see their research.")
        with st.container(horizontal=True, gap="small"):
            for expert, name in people:
                st.button(name, key=f"expert_with_{expert}", type="tertiary", icon=":material/school:", on_click=_open, kwargs=dict(id=expert, name=name))


def _paper(paper):
    title = escape(paper["title"])
    if paper["url"]:
        title = f'<a href="{escape(paper["url"])}" target="_blank" rel="noopener">{title} ↗</a>'
    facts = " · ".join(escape(x) for x in (paper["when"], paper["where"], paper["kind"]) if x)
    others = [a["name"] for a in paper["authors"] if not a["me"]]
    left = len(others) - AUTHORS
    names = others[:AUTHORS] + [words.plural(left, "other")] if left > 0 else others
    also = f'<p class="expert-note">With {escape(words.join_and(names))}</p>' if names else ""
    return f'<li><p>{title}</p><p class="expert-note">{facts}</p>{also}</li>'


def _grants(p):
    if not p["grants"]:
        return
    st.subheader("Research grants", anchor=False)
    active = (f"{'At least ' if p['more_active'] else ''}{p['active']} active now" if p["active"] else "None active right now")
    st.caption(f"{active}. {_count(len(p['grants']), p['grants_total'], 'grant')}.")
    st.html(f'<ul class="expert">{"".join(map(_grant, p["grants"]))}</ul>')
    if p["active"]:
        st.caption("An active grant means the work is funded now. If you'd like to join a lab, ask the professor.")


def _grant(grant):
    years = "–".join(dict.fromkeys(str(y) for y in (grant["start"], grant["end"]) if y))
    facts = " · ".join(escape(x) for x in (years, words.join_and(grant["funders"]), grant["role"]) if x)
    tag = '<span class="expert-active">Active</span> ' if grant["active"] else ""
    return f'<li><p>{tag}{escape(grant["title"])}</p><p class="expert-note">{facts}</p></li>'
