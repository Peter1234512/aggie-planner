"""Course ratings students choose to share: how hard each class was, kept in one small Postgres table.

A row is a class, a rating, the quarter it was taken and a code for the browser it came from. No name, email,
grade, major, plan, address or time is ever stored. The browser keeps a random ID, and the table keeps only a
one-way code made from it, so nobody who sees the table can change a student's ratings.

listed: the student agreed that everyone can see this rating by itself, on Everyone's ratings. Ratings shared before
that page existed aren't listed. Those students were told others only see averages, so theirs count only there.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict

from .course_ratings import SCALE, UNFINISHED, classes
from .degree import term_rank

ENOUGH = 5  # students who must rate a class before anyone sees its average
MOST = 100  # classes one browser can share
TIMEOUT = 10  # seconds. A sleeping Neon database can take a few seconds to wake up.
TABLE = """CREATE TABLE IF NOT EXISTS shared_course_ratings (
    browser TEXT NOT NULL,
    course TEXT NOT NULL,
    score SMALLINT NOT NULL CHECK (score BETWEEN 1 AND 5),
    term TEXT NOT NULL,
    listed BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (browser, course)
)"""
LISTED = "ALTER TABLE shared_course_ratings ADD COLUMN IF NOT EXISTS listed BOOLEAN NOT NULL DEFAULT FALSE"  # For older tables.
_TERM = re.compile(r"(Fall|Winter|Spring|Summer) 20\d\d")
_ID = re.compile(r"[A-Za-z0-9_-]{16,64}")


# ---- The database

def address(text):
    """The connection string in what the owner pasted, or "". Neon also shows it inside a psql command."""
    found = re.search(r"postgres(?:ql)?://[^\s'\"]+", text or "")
    return found.group() if found else ""


def connect(url):
    """A new connection each time. A sleeping database drops the ones left open."""
    import psycopg
    from psycopg.conninfo import conninfo_to_dict
    parts = conninfo_to_dict(url)
    if parts.get("host") not in ("localhost", "127.0.0.1", "::1"):
        parts.setdefault("sslmode", "require")
    return psycopg.connect(**{"connect_timeout": TIMEOUT, "tcp_user_timeout": TIMEOUT * 1000, **parts}, prepare_threshold=None)


def set_up(con):
    con.execute(TABLE)
    con.commit()
    try:  # Changing a table locks it, even when there's nothing to change. So look first.
        con.execute("SELECT listed FROM shared_course_ratings LIMIT 0")
    except Exception:
        con.rollback()
        con.execute(LISTED)
    con.commit()


def save(con, browser, ratings, listed=False):
    """Make a browser's shared ratings exactly these: {class: [rating, quarter]}. None left deletes every row."""
    who = _code(browser)
    con.execute("DELETE FROM shared_course_ratings WHERE browser = %s", (who,))
    for course, (score, term) in ratings.items():
        con.execute("INSERT INTO shared_course_ratings (browser, course, score, term, listed) VALUES (%s, %s, %s, %s, %s) "
                    "ON CONFLICT (browser, course) DO UPDATE SET score = excluded.score, term = excluded.term, listed = excluded.listed",
                    (who, course, score, term, bool(listed)))
    con.commit()


def everyone(con):
    """[(class, quarter, rating, listed, how many)]: every rating, counted, so nothing says which ones came from the same student."""
    rows = con.execute("SELECT course, term, score, listed, COUNT(*) FROM shared_course_ratings "
                       "GROUP BY course, term, score, listed ORDER BY course, term, score, listed").fetchall()
    return [(course, term, int(score), bool(listed), int(many)) for course, term, score, listed, many in rows]


def _code(browser):
    return hashlib.sha256(f"aggie-course-planner:{browser}".encode()).hexdigest()


# ---- What everyone said

def averages(rows):
    """{class: (average, how many ratings)}, only for classes enough students rated. Listed or not, every rating counts."""
    scores = defaultdict(list)
    for course, _, score, _, many in rows:
        scores[course] += [score] * many
    return {course: (sum(found) / len(found), len(found)) for course, found in scores.items() if len(found) >= ENOUGH}


def by_class(rows):
    """The listed ratings: [dict(course, average, count, ratings)], most rated first.

    ratings: [(quarter, rating, how many)], newest quarter first.
    """
    found = defaultdict(list)
    for course, term, score, listed, many in rows:
        if listed:
            found[course].append((term, score, many))
    classes = []
    for course, ratings in found.items():
        count = sum(many for *_, many in ratings)
        classes.append(dict(course=course, count=count, average=sum(score * many for _, score, many in ratings) / count,
                            ratings=sorted(ratings, key=lambda r: (-term_rank(r[0]), -r[1]))))
    return sorted(classes, key=lambda c: (-c["count"], c["course"]))


# ---- What a student shares

def to_share(history, ratings, known):
    """{class: [rating, quarter]} for finished, rated classes in the catalog, newest first."""
    over = [h for h in history if h.get("status") != "in_progress" and h.get("grade") not in UNFINISHED]
    rows = [r for r in classes(over) if r["course"] in ratings and r["course"] in known
            and _TERM.fullmatch(r["term"] or "")]
    return {r["course"]: [ratings[r["course"]]["score"], r["term"]] for r in rows[:MOST]}


def read(raw):
    """What the browser kept about sharing, checked, or None when it's missing or damaged.

    dict(id, on, sent, open, listed). open: the student agreed to have each rating listed. listed: the table knows.
    """
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not _ID.fullmatch(raw["id"]) or type(raw.get("on")) is not bool:
        return None
    sent = raw.get("sent")
    if not isinstance(sent, dict) or len(sent) > MOST or any(
            not isinstance(item, list) or len(item) != 2 or type(item[0]) is not int or item[0] not in SCALE or not isinstance(item[1], str)
            for item in sent.values()):
        return None
    return dict(id=raw["id"], on=raw["on"], sent=sent, open=raw.get("open") is True, listed=raw.get("listed") is True)


# ---- Easiest first

MIDDLE = 3  # Medium


def ease(rated, code):
    """Sorts classes easiest first, from {class: average}: rated easier than Medium, then unrated, then the rest."""
    average = rated.get(code)
    return (1, 0) if average is None else (0 if average < MIDDLE else 2, average)


def easy(rated):
    """Classes rated easier than Medium, easiest first."""
    return sorted((c for c, average in rated.items() if average < MIDDLE), key=lambda c: (rated[c], c))


# ---- Words

def label(average):
    """3.4 -> "3.4 Medium". The word goes with the number shown, so every 3.5 says Hard."""
    shown = f"{average:.1f}"
    return f"{shown} {SCALE[int(float(shown) + 0.5)]}"
