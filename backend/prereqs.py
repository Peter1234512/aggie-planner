"""Prerequisites and credit limits as the UC Davis catalog prints them, read into rules.

The catalog writes most prerequisites one way: ";" means and, "or" means or, a comma inside
parentheses means and, and "C- or better" is a minimum grade. This reads those. Any other
wording stays a {"review": the catalog's words} rule, so the app says to check it and never
guesses. scripts/import_prereqs.py saves the result in data/prereqs.v1.json.gz, with one
entry per dated version of a class.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import gzip
import json
import re

PATH = Path(__file__).resolve().parents[1] / "data/prereqs.v1.json.gz"
CODE = r"[A-Z]{3} \d{3}[A-Z]{0,2}"
GRADE = r"(?:A|B|C|D)[+-]?"
TOKEN = re.compile(rf"\s*(?:(?P<code>{CODE})|(?P<grade>(?:with a |with |grade of )*{GRADE}(?: or (?:better|higher)|(?=\s*(?:$|[);,]))))|"
                   r"(?P<together>\((?:can|may) be (?:taken )?concurrent(?:ly)?\))|(?P<open>\()|(?P<close>\))|(?P<comma>,)|(?P<semi>;)|"
                   r"(?P<or>or\b)|(?P<and>and\b)|(?P<same>(?:the |an )?equivalent(?: course)?\b)|"
                   r"(?P<exam>placement exam\b)|(?P<consent>consent of (?:the )?[iI]nstructor\b))")
ADVICE = re.compile(r"\b(recommended|encouraged|desirable|preferred|helpful|suggested)\b", re.I)
STANDING = re.compile(r"(?:(upper division|junior|senior) (?:standing|status)(?: only)?(?: or consent of instructor)?|completion of (?:at least )?(\d+) units)", re.I)
# Entry-level and upper-division writing has its own rules (placement, exams, other colleges'
# credit) in breadth.py and eligibility.py, so those classes aren't read from the catalog here.
WRITING = re.compile(r"UWP (001|007|101|102|104)|ENL 003")
UNITS = {"upper division": 90, "junior": 90, "senior": 135}


class _Unread(ValueError):
    pass


def _tokens(text):
    text, spot, found = text.strip().rstrip("."), 0, []
    while spot < len(text):
        match = TOKEN.match(text, spot)
        if not match:
            raise _Unread(text)
        found.append((match.lastgroup, match.group(match.lastgroup)))
        spot = match.end()
        while spot < len(text) and text[spot] == " ":
            spot += 1
    return found


def _join(kind, parts):
    flat = []
    for part in parts:
        flat += part[kind] if kind in part else [part]
    unique = [p for i, p in enumerate(flat) if p not in flat[:i]]
    return unique[0] if len(unique) == 1 else {kind: unique}


def _read(tokens, inside=False):
    """One level of a clause. Outside parentheses a comma could mean either, so it isn't guessed."""
    parts, joins, before = [], [], []
    while tokens and tokens[0][0] != "close":
        kind, text = tokens.pop(0)
        if kind == "open":
            parts.append(_read(tokens, True))
            if not tokens or tokens.pop(0)[0] != "close":
                raise _Unread("parentheses")
        elif kind == "code":
            leaf = {"course": text}
            if tokens and tokens[0][0] == "grade":
                leaf["min_grade"] = re.search(rf"({GRADE})(?: or \w+)?$", tokens.pop(0)[1])[1]
            if tokens and tokens[0][0] == "together":
                tokens.pop(0)
                leaf["concurrent"] = True
            parts.append(leaf)
        elif kind == "same":
            parts.append({"review": "Ask the department about an equivalent class."})
        elif kind == "exam":
            parts.append({"review": "Or place into it with a placement exam."})
        elif kind == "consent":
            parts.append({"review": "Or get the instructor's consent."})
        else:
            raise _Unread(text)
        if inside and tokens and tokens[0][0] == "semi":
            tokens.pop(0)
            before.append(_level(parts, joins, inside))
            parts, joins = [], []
        elif tokens and tokens[0][0] in ("comma", "or", "and"):
            joint = tokens.pop(0)[0]
            if joint == "comma" and tokens and tokens[0][0] in ("or", "and"):
                joint = "list-" + tokens.pop(0)[0]
            joins.append(joint)
            if not tokens or tokens[0][0] == "close":
                raise _Unread("ends early")
        elif tokens and tokens[0][0] != "close":
            raise _Unread("missing word")
    last = _level(parts, joins, inside)
    return _join("all", [*before, last]) if before else last


def _level(parts, joins, inside):
    if not parts:
        raise _Unread("empty")
    used = set(joins)
    if used <= {"or"}:
        return _join("any", parts)
    if used <= {"and"} or used == {"comma"} or used <= {"comma", "list-and"} and "list-and" in used:
        return _join("all", parts)
    if used == {"comma", "list-or"} or used == {"list-or"}:
        return _join("any", parts)
    raise _Unread("mixed")


def _tidy(text):
    """The same sentence with the catalog's small slips fixed."""
    text = re.sub(r"\s+", " ", text or "").strip().rstrip(".: ")
    text = re.sub(r"\b([A-Z]{3} \d{3}[A-Z]?)([vy])\b", lambda m: m[1] + m[2].upper(), text)
    text = re.sub(r"\b([A-Z]{3}) (\d{3}[A-Z]{0,2}) or (?=\d{3}[A-Z]{0,2}\b)", r"\1 \2 or \1 ", text)
    text = re.sub(r"(consent of (?:the )?instructor)\. (?=[A-Z])", r"\1; ", text, flags=re.I)  # A new sentence is a new part.
    text = re.sub(r"[({] ?(can be concurrent) ?[)}]", r"(\1)", text)
    return text.replace("or better or better", "or better").replace(" or or ", " or ")


def _split(text):
    """Clauses between semicolons that aren't inside parentheses."""
    depth, clause, found = 0, "", []
    for letter in text:
        depth += (letter == "(") - (letter == ")")
        if letter == ";" and depth <= 0:
            found.append(clause)
            clause, depth = "", 0
        else:
            clause += letter
    if depth > 0:  # A parenthesis that never closes.
        return text.split(";")
    return [*found, clause]


def parse(text):
    """(rule or None, units needed first) for one prerequisite sentence from the catalog."""
    rule, units = None, 0
    for clause in _split(_tidy(text)):
        clause = re.sub(r"^and\b\s*", "", clause.strip(" .:"), flags=re.I)
        if not clause:
            continue
        either = re.match(r"or\b\s*", clause, re.I)
        body = clause[either.end():] if either else clause
        if ADVICE.search(body) and (not re.search(r"\brequired\b", body) or "not required" in body):
            continue
        standing = STANDING.fullmatch(body)
        if standing and not either:
            units = max(units, int(standing[2] or 0) or UNITS[standing[1].lower()])
            continue
        beside = re.fullmatch(rf"(?:must be taken concurrently with |concurrent enrollment in )?({CODE})(?: required concurrently)?",
                              body, re.I)
        if beside and beside[0] != beside[1]:
            body = beside[1] + " (can be concurrent)"
        body = re.sub(rf"^completion of (?={CODE})", "", body, flags=re.I)
        try:
            if body.count("(") != body.count(")"):
                if "," in body or re.search(r"\band\b|;", body):
                    raise _Unread(body)
                # Only "or" in between, so the stray parenthesis can't change what it means.
                body = re.sub(rf"\((?!can be|may be)|(?<!concurrent)(?<!concurrently)\)", "", body)
            tokens = _tokens(body)
            part = _read(tokens)
            if tokens:
                raise _Unread(body)
        except _Unread:
            part = {"review": body[0].upper() + body[1:] + "."}
        if either and rule is None and units and part == {"review": "Or get the instructor's consent."}:
            continue  # "Upper division standing; or consent of instructor": the standing is enough.
        rule = part if rule is None else _join("any" if either else "all", [rule, part])
    return rule, units


def credit_limits(text, own=""):
    """{units still earned: classes taken before}, from the catalog's credit limitation."""
    found = {}
    for clause in re.split(r";\s*|\.\s+(?=[A-Z(])", text or ""):
        if re.search(r"\bformer|concurrent|prior to|same academic|more than|combination", clause, re.I):
            continue
        head = re.match(r"(?:(?:not? open (?:for credit )?(?:to|for)|not open|no credit|not credit)\b|"
                        r"only (\d+(?:\.\d+)?) units?\b)(.*)", clause.strip(), re.I)
        if not head or not re.search(r"\b(taken|completed|passed|received)\b", head[2]):
            continue
        codes = [c for c in re.findall(CODE, head[2]) if c != own]
        if codes:
            key = f"{float(head[1] or 0):g}"
            found[key] = list(dict.fromkeys(found.get(key, []) + codes))
    return found


@lru_cache(maxsize=1)
def _file():
    return json.loads(gzip.decompress(PATH.read_bytes()))


def data():
    return _file()["courses"]


@lru_cache(maxsize=1)
def first():
    """Classes some students can sign up for before everyone else (Pass One is limited)."""
    return frozenset(_file().get("first", ()))


def versions(code):
    """[(first quarter or None, rule or None, units needed first)], oldest first."""
    return [] if WRITING.match(code) else (data().get(code) or {}).get("needs", [])


@lru_cache(maxsize=None)
def at(code, term):
    """(rule, units) for the version that applies in that quarter, or None when the file has none."""
    from .degree import term_rank
    now = [v for v in versions(code) if v[0] is None or term_rank(v[0]) <= term_rank(term)]
    return (now[-1][1], now[-1][2]) if now else None


def standing(code, term):
    """Units the catalog asks for first, like 90 for upper-division standing."""
    return (at(code, term) or (None, 0))[1]


@lru_cache(maxsize=None)
def latest(code):
    rows = versions(code)
    return rows[-1][1] if rows else None
