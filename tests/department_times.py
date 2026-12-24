"""Test helper: only the times departments post themselves, without the ones from Class Search.

The sample student's Statistics, Computer Science and writing classes then have no times, which the
tests of "no times yet" need. More subjects can be added to the app without changing those tests.
"""
from unittest import mock

import streamlit as st

from backend.sections import CLASS_SEARCH, REAL_OFFERINGS


def only():
    """{quarter: {course: [section]}} from the departments' own lists."""
    kept = {term: {c: [b for b in rows if b["source"] != CLASS_SEARCH] for c, rows in courses.items()}
            for term, courses in REAL_OFFERINGS.items()}
    return {term: {c: rows for c, rows in courses.items() if rows} for term, courses in kept.items()}


def use(test):
    """The whole app uses only those times until `test` ends."""
    patch = mock.patch.dict(REAL_OFFERINGS, only())
    patch.start()
    st.cache_data.clear()  # Schedules are remembered, so forget the ones made with other times.
    test.addCleanup(st.cache_data.clear)
    test.addCleanup(patch.stop)
