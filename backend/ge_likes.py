"""What a student likes, for picking GE classes: topics, their own words, easy classes, and two filters.

Topics are searches, not lists of classes. Each one asks backend/find.py, the search every class picker uses,
for its words in class names and for its subject codes, so nobody types in which classes are "music".
"""
from __future__ import annotations

import re

from . import breadth, ge_picker, shared_ratings

# id: (label, words to look for in class names, subject codes)
TOPICS = {
    "music": ("Music", ("music",), ("MUS",)),
    "film": ("Film", ("film", "cinema", "movie"), ("CDM",)),
    "food": ("Food", ("food", "wine", "nutrition", "beverage"), ("FST", "VEN")),
    "art": ("Art", ("art", "painting", "photography", "architecture"), ("ART", "AHI")),
    "stage": ("Theater & dance", ("theatre", "dance", "drama"), ("DRA",)),
    "animals": ("Animals", ("animal", "wildlife", "insect", "birds"), ("ANS", "WFC", "ENT")),
    "nature": ("Nature & climate", ("environment", "climate", "nature", "water"), ("ATM",)),
    "history": ("History", ("history",), ("HIS",)),
    "stories": ("Stories & poetry", ("literature", "literary", "poetry", "novel", "fiction"), ("ENL", "COM")),
    "beliefs": ("Religion & myths", ("religion", "myth", "magic"), ("RST",)),
    "health": ("Health & the mind", ("health", "medicine", "psychology"), ("PSC",)),
    "politics": ("Politics & law", ("politics", "political", "law", "justice"), ("POL",)),
    "gender": ("Gender & identity", ("gender", "women", "sexuality", "identity"), ("GSW",)),
    "tech": ("Technology", ("technology", "computing", "digital"), ()),
    "japan": ("Japan", ("japan", "japanese"), ("JPN",)),
    "sports": ("Sports", ("sport",), ()),
}
# easy: only classes with no prerequisites. intro: only classes numbered under 100.
# easiest: the classes students rate easiest come first (backend/shared_ratings.py). On its own, it's a like too.
DEFAULT = dict(topics=[], words=[], intro=False, easy=True, easiest=False)
EASIEST = "easiest"  # What a class matches when it's only there because students rate it easy.
WORDS, LENGTH = 10, 40


def check(likes):
    """None when saved likes are fine, else one plain sentence."""
    if not isinstance(likes, dict) or set(likes) - set(DEFAULT):
        return "That saved plan has GE likes this app doesn't understand."
    topics, words = likes.get("topics", []), likes.get("words", [])
    if (not isinstance(topics, list) or any(not isinstance(t, str) or t not in TOPICS for t in topics)
            or not isinstance(words, list) or any(not isinstance(w, str) for w in words)
            or any(not isinstance(likes.get(k, False), bool) for k in ("intro", "easy", "easiest"))):
        return "That saved plan has GE likes this app doesn't understand."
    if len(words) > WORDS or any(not w.strip() or len(w) > LENGTH for w in words):
        return f"Use up to {WORDS} words or short phrases, {LENGTH} letters each."
    return None


def split(text):
    """What a student typed, as separate likes: "dance, Vietnam war" is two."""
    return list(dict.fromkeys(w for part in (text or "").split(",") if (w := " ".join(part.split()))))


def _named(likes):
    return [*likes.get("topics", ()), *likes.get("words", ())]


def active(likes, rated=None):
    """True when there's something to look for. Easiest first alone needs a class students rated easy."""
    return bool(likes and (_named(likes) or likes.get("easiest") and shared_ratings.easy(rated or {})))


def label(topic):
    return TOPICS[topic][0] if topic in TOPICS else topic


def _lower(code):
    return not breadth._upper(code)


def base(code, courses):
    """MUS 010V -> MUS 010: the online version of a class is the same class."""
    plain = re.sub(r"(?<=[0-9A-Z])[VY]$", "", code)
    return plain if plain in courses else code


_FITS = ("variableUnits", "creditLimit", "aliases", "unavailableFrom", "aliasReview")
# GE classes that need another class first, and nothing else: no major-only, credit or date rules.
NEEDS_FIRST = tuple(c for c, row in breadth.COURSES.items() if "until" not in row and len(row["versions"]) == 1
                    and set(row["versions"][0]) == {"ge", "prerequisite"} and row["versions"][0]["ge"]
                    and not ge_picker.SPECIAL.search(c))


def pool(catalog, plan, likes, term=None):
    """GE classes a student could add: 3 to 5 units, no credit limits, not taken, planned or skipped.

    With `easy` (the default) also no prerequisites. Without it, the plan check decides if they're met.
    """
    likes, courses = {**DEFAULT, **(likes or {})}, catalog["courses"]
    used, easy = breadth._pool(catalog, plan, breadth.OPEN)
    codes = [code for code, *_ in easy]
    if not likes["easy"]:
        skipped = set(plan.get("skipped", ()))
        codes += [c for c in NEEDS_FIRST if (r := courses.get(c)) and c not in used and c not in skipped
                  and r.get("units") in (3, 4, 5) and not any(r.get(k) for k in _FITS)]
    have = {base(c, courses) for c in used if c}
    return [c for c in codes if courses[c].get("undergraduate") is not False and base(c, courses) not in have
            and (not likes["intro"] or _lower(c)) and (not term or breadth.designations(c, term))]


def _found(catalog, query, subject=False):
    """Search results, best first. For a subject code, only its own classes."""
    ranked = ge_picker._index(catalog).ranked(query)
    if subject:
        return [c for _, c in ranked if c.split()[0] == query]
    return [c for tier, c in ranked if tier <= 2] or [c for _, c in ranked]


def matches(catalog, topic):
    """Every GE class for one topic, or for a word the student typed, best match first."""
    if topic not in TOPICS:
        return _found(catalog, topic)
    _, words, subjects = TOPICS[topic]
    return list(dict.fromkeys(c for q in words for c in _found(catalog, q)) | dict.fromkeys(
        c for s in subjects for c in _found(catalog, s, True)))


def liked(catalog, likes, rated=None):
    """{class: the like it matches}, whatever else is in the plan. rated: {class: average rating}."""
    found = {}
    for topic in _named(likes):
        for code in matches(catalog, topic):
            found.setdefault(code, topic)
    if not _named(likes) and likes.get("easiest"):
        found = dict.fromkeys(shared_ratings.easy(rated or {}), EASIEST)
    return found


def chosen(catalog, likes, open_to, rated=None):
    """{class: the topic it matches} for every like, taking turns so no topic crowds out the others.

    With Easiest first, classes students rate easy come before the rest.
    """
    allowed = set(open_to)
    if not _named(likes):
        return {c: t for c, t in liked(catalog, likes, rated).items() if c in allowed}
    lists = [[(c, t) for c in matches(catalog, t) if c in allowed] for t in _named(likes)]
    found = {}
    for i in range(max(map(len, lists), default=0)):
        for row in lists:
            if i < len(row):
                found.setdefault(*row[i])
    if likes.get("easiest"):
        found = {c: found[c] for c in sorted(found, key=lambda c: shared_ratings.ease(rated or {}, c))}
    return found


def counts(catalog, plan, likes):
    """({topic: how many classes match}, {typed word: how many}) with the two filters on."""
    open_to = set(pool(catalog, plan, likes))
    size = lambda t: sum(c in open_to for c in matches(catalog, t))  # noqa: E731
    return {t: size(t) for t in TOPICS}, {w: size(w) for w in (likes or {}).get("words", ())}
