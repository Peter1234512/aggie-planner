"""Rate My Professors numbers for UC Davis instructors, cached and optional.

Ratings come from the public Rate My Professors GraphQL endpoint that its own
website uses. A professor is only matched when we are sure it is the same
person:

1. A curated profile id from data/professors.v2.json (checked by hand), or
2. exactly one UC Davis profile whose first and last name match exactly.

Names on the "uncertain" list, or with several same-name profiles, are never
guessed. The student gets a search link instead.

Results are cached on disk for a week (a day for "not found"), so the app
works offline once a name has been seen. Set AGGIE_RATINGS=off to turn
lookups off entirely. Nothing about the student is ever sent: only the
professor's name.
"""
from __future__ import annotations

import base64
import json
import os
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import httpx

ROOT = Path(__file__).resolve().parents[1]
URL = "https://www.ratemyprofessors.com/graphql"
SCHOOL_LEGACY_ID = 1073  # University of California Davis
SCHOOL_ID = base64.b64encode(f"School-{SCHOOL_LEGACY_ID}".encode()).decode()
# The website's own public, anonymous credentials (not a secret).
HEADERS = {"Authorization": "Basic dGVzdDp0ZXN0", "Content-Type": "application/json",
           "User-Agent": "aggie-course-planner/1.0"}
FOUND_TTL = 7 * 24 * 3600
MISSING_TTL = 24 * 3600
OFFLINE_BACKOFF = 10 * 60
TIMEOUT = 6.0

FIELDS = """legacyId firstName lastName department avgRating avgDifficulty numRatings
wouldTakeAgainPercent school { id name }"""
BY_ID = "query Teacher($id: ID!) { node(id: $id) { ... on Teacher { " + FIELDS + " } } }"
SEARCH = ("query Search($text: String!, $school: ID!) { newSearch { teachers(query: "
          "{text: $text, schoolID: $school}, first: 8) { edges { node { " + FIELDS + " } } } } }")

_lock = threading.Lock()
_offline_until = 0.0


def enabled():
    return os.getenv("AGGIE_RATINGS", "on").strip().lower() not in ("0", "off", "false", "no")


def cache_path():
    return Path(os.getenv("AGGIE_CACHE", ROOT / ".cache")) / "ratings.json"


def _index():
    data = json.loads((ROOT / "data" / "professors.v2.json").read_text(encoding="utf-8"))
    known = {**data.get("profileIds", {}), **data.get("engineeringIds", {})}
    return known, set(data.get("uncertain", []))


KNOWN, UNCERTAIN = _index()


def _plain(name):
    text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    return " ".join(text.lower().replace(".", " ").replace("-", " ").split())


def search_url(name):
    return f"https://www.ratemyprofessors.com/search/professors/{SCHOOL_LEGACY_ID}?q={quote(name)}"


def profile_url(legacy_id):
    return f"https://www.ratemyprofessors.com/professor/{legacy_id}"


def _empty(name, status, note):
    return dict(name=name, status=status, note=note, rating=None, difficulty=None, count=0,
                again=None, department=None, url=search_url(name))


def _result(name, node, how):
    count = int(node.get("numRatings") or 0)
    again = node.get("wouldTakeAgainPercent")
    if again is not None and again < 0:  # The site uses -1 for "no answers yet".
        again = None
    return dict(name=name, status="found", note=how,
                rating=round(float(node["avgRating"]), 1) if count else None,
                difficulty=round(float(node["avgDifficulty"]), 1) if count else None,
                count=count, again=round(float(again)) if again is not None else None,
                department=node.get("department"), url=profile_url(node["legacyId"]))


def _ask(client, query, variables):
    response = client.post(URL, json={"query": query, "variables": variables}, headers=HEADERS,
                           timeout=TIMEOUT)
    response.raise_for_status()
    body = response.json()
    if body.get("errors") and not body.get("data"):
        raise ValueError("Rate My Professors returned an error.")
    return body.get("data") or {}


def _fetch(name, client):
    if name in UNCERTAIN:
        return _empty(name, "uncertain", "More than one professor could have this name. Search to check.")
    if name in KNOWN:
        node_id = base64.b64encode(f"Teacher-{KNOWN[name]}".encode()).decode()
        node = _ask(client, BY_ID, {"id": node_id}).get("node")
        if node and node.get("legacyId"):
            return _result(name, node, "Profile checked by hand.")
        return _empty(name, "not_found", "The saved profile is gone. Search to check.")
    data = _ask(client, SEARCH, {"text": name, "school": SCHOOL_ID})
    edges = (((data.get("newSearch") or {}).get("teachers") or {}).get("edges")) or []
    wanted = _plain(name)
    same = [e["node"] for e in edges if e.get("node")
            and (e["node"].get("school") or {}).get("id") == SCHOOL_ID
            and _plain(f"{e['node'].get('firstName', '')} {e['node'].get('lastName', '')}") == wanted]
    if len(same) == 1:
        return _result(name, same[0], "Exact name match at UC Davis.")
    if len(same) > 1:
        return _empty(name, "uncertain", "Several UC Davis profiles share this name. Search to check.")
    return _empty(name, "not_found", "No UC Davis profile with this exact name.")


def _read_cache(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_cache(path, data):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass  # A read-only disk only means no cache.


def lookup(names, *, client=None, now=None, path=None):
    """Ratings for each name: {name: result}. Never raises for network trouble."""
    global _offline_until
    names = [n for n in dict.fromkeys(n.strip() for n in names if n and n.strip())
             if n.upper() not in ("TBA", "STAFF")]
    if not names:
        return {}
    if not enabled():
        return {n: _empty(n, "off", "Ratings are turned off on this server.") for n in names}
    now = time.time() if now is None else now
    path = path or cache_path()
    with _lock:
        cache = _read_cache(path)
    out, todo = {}, []
    for name in names:
        hit = cache.get(name)
        ttl = FOUND_TTL if hit and hit["data"]["status"] == "found" else MISSING_TTL
        if hit and now - hit["at"] < ttl:
            out[name] = hit["data"]
        else:
            todo.append(name)
    if todo and now < _offline_until:
        for name in todo:
            out[name] = (cache.get(name) or {}).get("data") or _empty(
                name, "offline", "Ratings can't be reached right now. Search to check.")
        return out
    if todo:
        own = client is None
        client = client or httpx.Client(follow_redirects=True)
        failed = False

        def one(name):
            try:
                return name, _fetch(name, client)
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                return name, None

        try:
            with ThreadPoolExecutor(max_workers=min(6, len(todo))) as pool:
                results = list(pool.map(one, todo))
        finally:
            if own:
                client.close()
        fresh = {}
        for name, result in results:
            if result is None:
                failed = True
                # Keep showing an old answer rather than nothing.
                out[name] = (cache.get(name) or {}).get("data") or _empty(
                    name, "offline", "Ratings can't be reached right now. Search to check.")
            else:
                out[name] = result
                fresh[name] = dict(at=now, data=result)
        if failed and not fresh:
            _offline_until = now + OFFLINE_BACKOFF
        if fresh:
            with _lock:
                cache = _read_cache(path)
                cache.update(fresh)
                _write_cache(path, cache)
    return {n: out[n] for n in names}


def reset_backoff():
    global _offline_until
    _offline_until = 0.0
