"""Ranked short lists (professors, majors, quarters): the same rules as web/app/search.ts ChoiceIndex.

The web tests in web/tests/combobox.test.mjs check the same cases, so the two
apps rank lists the same way.
"""
import unittest

from backend.find import Choices
from planner_app import engine


class ChoiceRanking(unittest.TestCase):
    def test_order_exact_prefix_word_inside_then_other_fields(self):
        rows = Choices([
            ("e", "Applied Statistics", "Statistics department", []),
            ("d", "Biostatistics", "", []),
            ("c", "Data and Statistics", "", []),
            ("b", "Statistics for Biology", "", []),
            ("a", "Statistics", "", []),
            ("f", "Economics", "Statistical methods", []),
        ])
        self.assertEqual(rows.ranked("statistics"), [("a", 0), ("b", 1), ("e", 2), ("c", 2), ("d", 3)])
        self.assertEqual(rows.ranked("statistical"), [("f", 4)])
        self.assertEqual(rows.search("xyz"), [])
        self.assertEqual(rows.search(""), ["e", "d", "c", "b", "a", "f"])

    def test_smi_finds_professors_by_name_before_department(self):
        # Fictional names: the section data has no one named Smith.
        people = Choices([
            ("Lee Park", "Lee Park", "Smithsonian Studies", ["HIS 010"]),
            ("Bo Osmith", "Bo Osmith", "History", ["HIS 017A"]),
            ("Jordan Smith", "Jordan Smith", "Statistics", ["STA 013"]),
            ("Ana Smithers", "Ana Smithers", "Mathematics", ["MAT 021A"]),
            ("Kim Chu", "Kim Chu", "Chemistry", ["CHE 002A"]),
        ])
        self.assertEqual(people.ranked("smi"),
                         [("Jordan Smith", 2), ("Ana Smithers", 2), ("Bo Osmith", 3), ("Lee Park", 4)])
        self.assertEqual(people.search("sta 13"), ["Jordan Smith"])

    def test_streamlit_professor_search(self):
        self.assertEqual(engine.search_professors("morr")[0], "Benjamin Morris")
        self.assertEqual(engine.search_professors("benjamin m")[0], "Benjamin Morris")
        # Department and classes they teach are searchable too.
        self.assertIn("Benjamin Morris", engine.search_professors("mathematics", limit=None))
        self.assertTrue(engine.search_professors("MAT 21B"))
        self.assertEqual(engine.search_professors("zzzz"), [])
        self.assertEqual(engine.search_professors("  "), [])


if __name__ == "__main__":
    unittest.main()
