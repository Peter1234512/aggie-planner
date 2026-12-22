"""Streamlit front end for Aggie Course Planner, on the same engine as the API."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ("planner_app", "backend")


def code_stamp():
    """How many code and data files there are, and when the newest one changed."""
    files = [p for name in PACKAGES for p in (ROOT / name).glob("*.py")] + list((ROOT / "data").glob("*.json"))
    return len(files), max(p.stat().st_mtime_ns for p in files)


# The code this copy was loaded from. streamlit_app.py compares it with the files on disk.
LOADED = code_stamp()
