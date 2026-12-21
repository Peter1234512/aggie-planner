"""Side-by-side, one-time v1 migration. Keep the original table as a backup."""
from copy import deepcopy
import json
import sqlite3

from .seed import DEMO, empty_draft

PERSONAL = "personal"
DEMO_SPACE = "demo"
LEGACY = "legacy"


def upgraded(source, *, sample):
    data = deepcopy(source)
    data["demo"] = sample
    data["confirmed"] = bool(data["plan"]["history"])
    data["screen"] = "courses"
    if not sample or not data["confirmed"]:
        # The old solver used fictional sections. Keep the selections and blocks,
        # but never present the old combination as an actual registration option.
        data.update(option=0, generated=False)
    return data


def initial(db):
    old = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='draft_v1'").fetchone()
    row = db.execute("SELECT revision,body FROM draft_v1 WHERE id=1").fetchone() if old else None
    personal = empty_draft()
    revision = 0
    if row:
        previous = json.loads(row[1])
        if not previous["demo"]:
            personal = upgraded(previous, sample=False)
            revision = row[0]
        else:
            # v1 kept demo=true after edits. Preserve even an ambiguous record,
            # without silently attributing Jamie's credit to the student.
            plan = deepcopy(previous["plan"])
            if not plan.get("exceptions"):
                plan.pop("exceptions", None)
            if plan != DEMO["draft"]["plan"] or previous["schedule"] != DEMO["draft"]["schedule"]:
                yield LEGACY, row[0], upgraded(previous, sample=True)
    yield PERSONAL, revision, personal


def connect(path):
    db = sqlite3.connect(path, timeout=5)
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS draft_v2 (
                workspace TEXT PRIMARY KEY, revision INTEGER NOT NULL, body TEXT NOT NULL
            )""")
            if not db.execute("SELECT 1 FROM draft_v2 WHERE workspace='personal'").fetchone():
                for name, revision, draft in initial(db):
                    db.execute("INSERT OR IGNORE INTO draft_v2 VALUES(?,?,?)",
                               (name, revision, json.dumps(draft)))
        return db
    except Exception:
        db.close()
        raise


def read(db, workspace):
    if workspace == DEMO_SPACE:
        with db:
            db.execute("INSERT OR IGNORE INTO draft_v2 VALUES('demo',0,?)",
                       (json.dumps(upgraded(DEMO["draft"], sample=True)),))
    return db.execute("SELECT revision,body FROM draft_v2 WHERE workspace=?", (workspace,)).fetchone()


def write(db, workspace, revision, body):
    with db:
        change = db.execute("""UPDATE draft_v2 SET revision = revision + 1, body = ?
                               WHERE workspace = ? AND revision = ?""",
                            (body, workspace, revision))
        return change.rowcount == 1
