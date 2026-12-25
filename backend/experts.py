"""A professor's title, department, papers and grants from Aggie Experts, UC Davis' public directory of its researchers.

It's asked only when a student presses a name, in two calls that need no key:

1. GET /api/expert/browse?p=T lists everyone whose last name starts with T. `match` finds the professor there by name
   and department. /api/search isn't used: it also returns the professor's co-authors, and the site's robots.txt asks
   programs to stay off it.
2. POST /api/expert/{id} returns one profile with the newest papers and grants. The body says how many and in what
   order; nothing is saved there.

Aggie Experts gets a letter and a profile's ID, never anything about the student. Its terms allow apps for personal and
scholarly use (https://experts.ucdavis.edu/termsofuse). Email addresses and abstracts are left out on purpose.
API description: https://experts.ucdavis.edu/api/ (read December 25, 2026).
"""
from __future__ import annotations

import html
import re
import unicodedata
from urllib.parse import quote, urlsplit

import httpx

from . import ratings

SITE = "https://experts.ucdavis.edu"
TIMEOUT = httpx.Timeout(8, connect=5)  # seconds
PAGE = 1000  # People in one answer. The biggest letter had 441 in December 2026.
ASK = 10  # Papers and grants to ask for. One grant can be listed once for each funder, so ask for more than we show.
SHOW = 5
MANY = 6  # With more people than this to choose from, a list doesn't help.
ID = re.compile(r"(?:expert/)?([A-Za-z0-9_-]{8})")

# How Aggie Experts writes the department that teaches each subject. A subject that isn't here can't confirm anyone.
DEPARTMENTS = {
    "AAS": r"african american", "AHI": r"art history", "AMS": r"^american st", "ANS": r"^animal science", "ANT": r"^anthropology",
    "ARE": r"^(ag|agricultural) (&|and) resource", "ART": r"^art\b", "ASA": r"^asian american", "AST": r"^physics", "ATM": r"^land,? air",
    "AVS": r"^animal science", "BIM": r"^biomedical eng",
    "BIS": r"^molecular (&|and) cell|^evolution (&|and) ecol|^neuro.*(phys|beh)|^plant bio|^microbio(logy|\b)|^college of biological",
    "CDM": r"^cinema", "CHE": r"^chemistry", "CHI": r"^chican[ao]", "CHN": r"^east asian", "CLA": r"^classics|^ancient med", "CMN": r"^communication$",
    "COM": r"^comp(arative)? lit", "CRD": r"^human ecology", "CTS": r"^cinema", "DES": r"design", "DRA": r"^theatre", "EAE": r"^mech.*aero",
    "EBS": r"^bio.* ag.* eng", "ECH": r"^chemical eng", "ECI": r"^civil", "ECN": r"^economics", "ECS": r"computer science", "EDU": r"^education\b|^school of education",
    "EEC": r"^elec.* comp.* eng", "EME": r"^mech.*aero", "EMS": r"^materials sci", "ENG": r"\b(engr|engineering)\b", "ENL": r"^english",
    "ENT": r"^entomology", "ESM": r"^land,? air", "ESP": r"^env.* science (&|and) policy", "ETX": r"^env.* toxicology", "EVE": r"^evolution (&|and) ecol",
    "FMS": r"^cinema", "FRE": r"^french", "FST": r"^food science", "GEL": r"earth (&|and) planetary", "GER": r"^german", "GRK": r"^classics|^ancient med",
    "GSW": r"^gender|women", "HDE": r"^human ecology", "HIS": r"^history", "HYD": r"^land,? air", "ITA": r"^french", "JPN": r"^east asian",
    "LAT": r"^classics|^ancient med", "LDA": r"^human ecology", "LIN": r"^linguistics", "MAE": r"^mech.*aero", "MAT": r"^mathematics", "MCB": r"^molecular (&|and) cell",
    "MGT": r"school of (management|mgmt)|^grad school of mgmt", "MIC": r"^microbio", "MSA": r"^middle east", "MUS": r"^music", "NAS": r"^native amer",
    "NEM": r"^entomology", "NPB": r"^neuro.*(phys|beh)", "NUT": r"^nutrition\b(?! policy)", "PHI": r"^philosophy", "PHY": r"^physics", "PLB": r"^plant bio",
    "PLP": r"^plant path", "PLS": r"^plant sci", "POL": r"^political sci", "POR": r"^spanish", "PSC": r"^psychology", "RST": r"^religious", "RUS": r"^german",
    "SOC": r"^sociology", "SPA": r"^spanish", "SSC": r"^land,? air", "STA": r"^statistics", "STS": r"^science (&|and) tech.* studies", "UWP": r"writing",
    "VEN": r"^viticulture", "WFC": r"^wild", "WMS": r"^gender|women",
}
# Class lists that use another last name. Checked December 25, 2026: their Aggie Experts profiles link to
# education.ucdavis.edu/faculty-profile/cynthia-carter-ching and .../yuuko-uchikoshi-tonkovich.
CHECKED = {("EDU", "Carter Ching"): "Ui2ACtuj", ("EDU", "Uchikoshi Tonkovich"): "FVzjsX8y"}
# Short forms in job titles, spelled out.
WORDS = {"acad": "Academic", "adj": "Adjunct", "admin": "Administrator", "assoc": "Associate", "asst": "Assistant", "clin": "Clinical", "coord": "Coordinator",
         "hs": "Health Sciences", "ii": "II", "iii": "III", "lect": "Lecturer", "prof": "Professor", "proj": "Project", "res": "Researcher", "soe": "SOE"}
SMALL = {"and", "at", "for", "in", "of", "on", "the"}
KINDS = {"article-journal": "Journal article", "paper-conference": "Conference paper", "chapter": "Book chapter", "book": "Book", "patent": "Patent"}
ROLES = {"PrincipalInvestigatorRole": "Principal investigator", "CoPrincipalInvestigatorRole": "Co-principal investigator"}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class Unreachable(Exception):
    """Aggie Experts didn't answer, or its answer made no sense."""


# ---- Asking
def _ask(method, path, transport=None, **kwargs):
    """The answer's JSON. None for a 404: nobody has that profile."""
    try:
        with httpx.Client(timeout=TIMEOUT, transport=transport) as client:
            answer = client.request(method, SITE + path, **kwargs)
            if answer.status_code == 404:
                return None
            answer.raise_for_status()
            return answer.json()
    except (httpx.HTTPError, ValueError) as error:
        raise Unreachable(type(error).__name__) from error


def people(letter, transport=None):
    """[{id, family, given, title, department}] for everyone whose last name starts with this letter."""
    found, page = [], 1
    while True:
        answer = _ask("GET", "/api/expert/browse", transport, params=dict(p=letter, size=PAGE, page=page))
        try:
            hits, total = answer["hits"], answer["total"]
            found += [p for h in hits if h.get("is-visible", True) and (p := _person(h))]
        except (AttributeError, KeyError, TypeError) as error:
            raise Unreachable("The list of names has changed.") from error
        if not hits or page * PAGE >= total:
            return found
        page += 1


def profile(expert, transport=None):
    """One professor's profile, ready to show. None when Aggie Experts no longer has it."""
    known = ID.fullmatch(expert or "")
    if not known:
        return None
    newest = dict(include=True, page=1, size=ASK)
    body = dict(expert=dict(include=True),
                works=dict(newest, sort=[dict(field="issued", sort="desc", type="date")]),
                grants=dict(newest, sort=[dict(field="dateTimeInterval.end.dateTime", sort="desc", type="date")]))
    answer = _ask("POST", f"/api/expert/{known[1]}", transport, json=body)
    if answer is None:
        return None
    try:
        return tidy(answer)
    except (AttributeError, KeyError, StopIteration, TypeError, ValueError) as error:
        raise Unreachable("The profile has changed.") from error


# ---- Finding the right person
def _plain(text):
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower().replace("-", " ")
    return " ".join(re.sub(r"[^a-z ]", "", text).split())


def _person(hit):
    """A row of the A–Z list, like "Polonik, Wolfgang § Professor, Statistics"."""
    known = ID.fullmatch(hit["@id"])
    name, _, job = hit["name"].partition(" § ")
    family, comma, given = name.partition(", ")
    title, _, department = job.partition(", ")
    return dict(id=known[1], family=family.strip(), given=given.strip(), title=plain_title(title), department=plain_department(department)) if known and comma else None


def _readings(name):
    """[(first names, last name)]: the ways to read a name. "Ana Lopez Campos" can end in Campos or in Lopez Campos.

    Some class lists give last names only, so "Lopez Campos" can also be a last name with no first name.
    """
    first, last = ratings._split(name)
    ways = [(first, last)] + [(first[:n], [*first[n:], *last]) for n in range(len(first) - 1, -1, -1) if "," not in name]
    return [(_plain(" ".join(f)), _plain(" ".join(x))) for f, x in ways if x]


def letters(name):
    """The letters of the A–Z list to look under."""
    return sorted({last[0].upper() for _, last in _readings(name) if last})


def _same_first(first, given):
    """Whether the class list's first name can be theirs. An initial or nothing fits more people."""
    return given.startswith(first) if len(first) < 2 else first.split()[0] == given.split(" ")[0]


def match(name, subject, listed):
    """Who this is on Aggie Experts: dict(status, why, people).

    status: "match" for the one person with this first and last name in the department that teaches `subject`.
      "likely" for one person when something isn't confirmed. why is "name" (the class list gives only a last name or an
      initial) or "department" (theirs isn't the one teaching the class, or we don't know which one does).
      "choose" for a few people it could be, "many" for too many to list, or "none".
    """
    checked = [p for p in listed if p["id"] == CHECKED.get((subject, name))]
    if checked:
        return dict(status="match", why=None, people=checked)
    rule, partial, pool = DEPARTMENTS.get(subject or ""), ratings.surname_only(name), {}
    for first, last in _readings(name):
        for p in listed:
            if _plain(p["family"]) == last and _same_first(first, _plain(p["given"])):
                pool.setdefault(p["id"], p)
                partial = partial or not first
    pool = list(pool.values())
    here = [p for p in pool if rule and re.search(rule, p["department"], re.IGNORECASE)]
    if len(here) == 1:
        return dict(status="likely" if partial else "match", why="name" if partial else None, people=here)
    if not here and len(pool) == 1 and not partial:
        return dict(status="likely", why="department", people=pool)
    some = here or pool
    return dict(status="none" if not some else "choose" if len(some) <= MANY else "many", why=None, people=some)


# ---- Tidying
def _list(value):
    """The site gives one thing by itself and several as a list."""
    return [] if value is None else value if isinstance(value, list) else [value]


def _one(value):
    """The first of them, as a dict."""
    return next((v for v in _list(value) if isinstance(v, dict)), {})


def _text(value):
    """Plain text: no tags, no codes like &amp;, one space between words."""
    value = " ".join(str(v) for v in _list(value)[:1])
    return " ".join(html.unescape(re.sub(r"</?[A-Za-z][^<>]*>", "", value)).split())


def _calm(text):
    """STATISTICS → Statistics. Text that isn't all capitals stays as it is."""
    if text != text.upper():
        return text
    words = re.sub(r"\([A-Z]{2,5}\)|[A-Za-z']+", lambda m: m[0] if m[0][0] == "(" else m[0].lower() if m[0].lower() in SMALL else m[0].capitalize(), text)
    return words[:1].upper() + words[1:]


def plain_title(title):
    """The payroll system's short job titles, spelled out: "ASSOC PROF-AY-B/E/E" → "Associate Professor"."""
    title = _text(title)
    if re.match(r"ASSOC IN\b", title):
        return "Associate In"  # The university's own name for a graduate student who teaches a class.
    if title.upper() == "LECT IN SUMMER SESSION":
        return "Lecturer (summer session)"
    continuing = "CONTINUING" in title.upper() and "LECT" in title.upper()
    title = _calm(re.sub(r"\s*-\s*(AY|FY)\b.*$", "", title))
    title = re.sub(r"([A-Za-z]+)\.?", lambda m: WORDS.get(m[1].lower(), m[0]), re.sub(r"^jr\.? ", "Junior ", title, flags=re.IGNORECASE))
    return "Continuing Lecturer" if continuing else title


def plain_department(name):
    name = _calm(_text(name))
    swap = re.fullmatch(r"(.+), ((?:school|department|college) of)", name, re.IGNORECASE)
    if swap:
        name = f"{swap[2].capitalize().replace('Of', 'of')} {_calm(swap[1])}"
    return name


def _web(url):
    """The address when it's an ordinary web link, else None."""
    url = str(url or "").strip()
    parts = urlsplit(url)
    return url if parts.scheme in ("http", "https") and parts.hostname and not re.search(r"[\s<>\"]", url) else None


def _day(value):
    """A date in the site's forms ("2026-08-01", "2025-06", "2023"), as (year, month or None)."""
    found = re.match(r"(\d{4})(?:-(\d{2}))?", str(value or ""))
    month = int(found[2]) if found and found[2] else None
    return (int(found[1]), month if month and 1 <= month <= 12 else None) if found else (None, None)


def _when(value):
    """"Aug 2026", or "2026" when only the year is known. The site writes a bare year as January 1."""
    year, month = _day(value)
    return "" if not year else str(year) if not month or str(value).endswith("-01-01") else f"{MONTHS[month - 1]} {year}"


def _visible(row):
    return row.get("is-visible") is not False


def _experts(relation):
    rows = _list(relation.get("relates")) + _list(relation.get("inheres_in"))
    return [known[1] for r in rows if str(r).startswith("expert/") and (known := ID.fullmatch(str(r)))]


def _rank(row):
    """Where an author is in the list, from 1. 0 when the site doesn't say."""
    return next((r for r in _list(row.get("rank")) if isinstance(r, int)), 0)


def _authors(work, me, own):
    """[{name, id, me}] in order. id: their profile, when they're at UC Davis and show this paper. own: the professor's (first, last)."""
    linked, out = {_rank(r): e for r in _list(work.get("relatedBy")) if _visible(r) for e in _experts(r)}, []
    for a in sorted(_list(work.get("author")), key=_rank):
        given, last = _list(a.get("given")), _list(a.get("family"))
        for n in range(max(len(given), len(last))):  # Now and then two authors share one entry. Then we can't tell whose profile it is.
            name = " ".join(x for x in (_text(given[n:n + 1]), _text(last[n:n + 1])) if x)
            known = linked.get(_rank(a)) if _rank(a) and len(last) < 2 else None
            if name:
                same = _plain(_text(last[n:n + 1])) == own[1] and _plain(_text(given[n:n + 1]))[:1] == own[0][:1]
                out.append(dict(name=name, id=known, me=known == me, same=not known and same))
    linked_here = any(a["me"] for a in out)
    return [dict(name=a["name"], id=a["id"], me=a["me"] or not linked_here and a["same"]) for a in out]


def _paper(work, me, own):
    doi = _text(work.get("DOI"))
    return dict(title=_text(work.get("title")), kind=KINDS.get(_text(work.get("type")), "Publication"), where=_text(work.get("container-title")),
                when=_when(_text(work.get("issued"))), url=f"https://doi.org/{quote(doi, safe='/')}" if doi.startswith("10.") else None,
                authors=_authors(work, me, own))


def _grant(grant, me):
    span = _one(grant.get("dateTimeInterval"))
    start, end = (_day(_text(_one(span.get(k)).get("dateTime")))[0] for k in ("start", "end"))
    roles = [t for r in _list(grant.get("relatedBy")) if me in _experts(r) for t in _list(r.get("@type"))]
    return dict(title=_text(_text(grant.get("name")).split(" § ")[0]), active=_text(grant.get("status")) == "Active", start=start, end=end,
                funders=[f for x in _list(grant.get("assignedBy")) if isinstance(x, dict) and (f := _text(x.get("name")))],
                role=next((ROLES[t] for t in ROLES if t in roles), None))


def _alike(one, other):
    short, long = sorted((one.lower(), other.lower()), key=len)
    return short == long or len(short) > 60 and long.startswith(short)


def _merged(grants):
    """One entry for a grant that's listed once for each funder. One of them can have its title cut short."""
    found = []
    for g in grants:
        same = next((f for f in found if all(f[k] == g[k] for k in ("start", "end", "active")) and _alike(f["title"], g["title"])), None)
        if same:
            same.update(title=max(same["title"], g["title"], key=len), role=same["role"] or g["role"],
                        funders=list(dict.fromkeys(same["funders"] + g["funders"])))
        else:
            found.append(g)
    return sorted(found, key=lambda g: not g["active"])  # Active ones first. Otherwise as the site sorted them.


def tidy(answer):
    """The parts of a profile the app shows, in plain words."""
    graph, me = _list(answer["@graph"]), ID.fullmatch(answer["@id"])[1]
    who = next(g for g in graph if "Expert" in _list(g.get("@type")))
    name, cards = _one(who.get("hasName")), sorted(_list(who.get("contactInfo")), key=lambda c: _rank(c) or 99)
    roles, links = [], {}
    for card in cards:
        title = _one(card.get("hasTitle"))
        role = (plain_title(title.get("prefLabel") or title.get("name")), plain_department(_one(card.get("hasOrganizationalUnit")).get("name")))
        if any(role) and role not in roles:
            roles.append(role)
        for row in _list(card.get("hasURL")):
            if url := _web(row.get("url")):
                host = urlsplit(url).hostname.removeprefix("www.")
                kind = "Lab" if any("laboratory" in str(t) for t in _list(row.get("@type"))) else "Google Scholar" if host.startswith("scholar.google.") else None
                short = re.sub(r"^https?://(www\.)?|/$", "", url)
                label = f"{kind}: {host}" if kind == "Lab" else kind or host
                if any(x["label"] == label for x in links.values()):  # Two pages on one site: show which is which.
                    label = short if len(short) <= 40 else short[:39] + "…"
                links.setdefault(short, dict(label=label, url=url))
    orcid = re.fullmatch(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]", _text(who.get("orcidId")))
    scopus = [s for x in _list(who.get("scopusId")) if (s := str(x)).isdigit()]
    own = _plain(_text(name.get("given"))), _plain(_text(name.get("family")))
    works = [_paper(g, me, own) for g in graph if "Work" in _list(g.get("@type")) and _visible(g)]
    listed = [_grant(g, me) for g in graph if "Grant" in _list(g.get("@type")) and _visible(g)]
    grants = _merged(listed)
    totals = answer.get("totals") or {}
    total = totals.get("grants") or 0  # Counts a grant once for each funder, so it's only used when there are more than we asked for.
    return dict(
        id=me, url=f"{SITE}/expert/{me}", name=" ".join(x for x in (_text(name.get("given")), _text(name.get("family"))) if x) or _text(who.get("label")),
        pronouns=_text(name.get("pronouns")), roles=roles, about=_text(who.get("overview")), areas=[a for x in _list(who.get("hasResearchArea")) if (a := _text(x.get("prefLabel")))],
        links=list(links.values()), orcid=orcid[0] if orcid else None, scopus=scopus,
        ark=next((i for i in _list(who.get("identifier")) if re.fullmatch(r"ark:/87287/d7c08j/user/\w+", str(i))), None),
        papers=[w for w in works if w["title"]][:SHOW], papers_total=totals.get("works") or len(works),
        grants=[g for g in grants if g["title"]][:SHOW], grants_total=total if total > len(listed) else len(grants),
        active=sum(g["active"] for g in grants), more_active=len(listed) >= ASK and all(g["active"] for g in listed),
        updated=str(answer.get("modified-date") or "")[:10])


def colleagues(profile):
    """[(id, name)] of the UC Davis people who wrote the papers shown with this professor."""
    found = {}
    for paper in profile["papers"]:
        for a in paper["authors"]:
            if a["id"] and not a["me"]:
                found.setdefault(a["id"], a["name"])
    return list(found.items())
