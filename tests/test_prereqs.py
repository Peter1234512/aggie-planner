"""Reading prerequisites and credit limits from the catalog's own wording."""
import json
import unittest

from backend import eligibility, prereqs, routes
from backend.seed import CATALOG


def leaves(rule):
    if not rule or "review" in rule:
        return set()
    if "course" in rule:
        return {(rule["course"], rule.get("min_grade"), rule.get("concurrent", False))}
    return set().union(*(leaves(p) for p in next(iter(rule.values()))))


def met(rule, have):
    """True when classes in `have` meet the rule. A part the app can't read counts as not met."""
    if "course" in rule:
        return rule["course"] in have
    if "review" in rule:
        return False
    return (any if "any" in rule else all)(met(p, have) for p in next(iter(rule.values())))


class ParseTest(unittest.TestCase):
    def test_and_or_grades_and_together(self):
        rule, units = prereqs.parse("(ECN 001A C- or better or ECN 001AY C- or better); STA 103; MAT 022B (can be concurrent).")
        self.assertEqual(rule, {"all": [{"any": [{"course": "ECN 001A", "min_grade": "C-"}, {"course": "ECN 001AY", "min_grade": "C-"}]},
                                        {"course": "STA 103"}, {"course": "MAT 022B", "concurrent": True}]})
        self.assertEqual(units, 0)
        rule, _ = prereqs.parse("(BIS 001A, BIS 001B) or (BIS 002A, BIS 002B).")
        self.assertTrue(met(rule, {"BIS 002A", "BIS 002B"}))
        self.assertFalse(met(rule, {"BIS 001A", "BIS 002B"}))
        rule, _ = prereqs.parse("DES 001; (DES 014 or DES 021); or consent of instructor.")
        self.assertFalse(met(rule, {"DES 001"}))
        self.assertTrue(met(rule, {"DES 001", "DES 021"}))
        self.assertIn("consent", json.dumps(rule))

    def test_advice_standing_and_unclear_words(self):
        self.assertEqual(prereqs.parse("BIS 002B; statistics recommended."), ({"course": "BIS 002B"}, 0))
        self.assertEqual(prereqs.parse("Upper division standing; completion of 84 units."), (None, 90))
        self.assertEqual(prereqs.parse("Senior standing."), (None, 135))
        for text in ("Four upper division courses in Human Development (HDE).", "SOC 001, SOC 002 and one more or MAT 021A."):
            self.assertEqual(prereqs.parse(text)[0], {"review": text})

    def test_credit_limits(self):
        self.assertEqual(prereqs.credit_limits(
            "Only 2 units of credit to students who have completed ECS 032A or ECS 032AV; "
            "no credit to students who have completed ECS 032B, ECS 034 or ECS 060."),
            {"2": ["ECS 032A", "ECS 032AV"], "0": ["ECS 032B", "ECS 034", "ECS 060"]})
        self.assertEqual(prereqs.credit_limits("Pass One open to Statistics majors only."), {})


class DataTest(unittest.TestCase):
    def test_matches_the_rules_checked_by_hand(self):
        """The importer never saw these 170 rules. Every class it read for one is there, or is another version of one that is."""
        hand = {**routes.structured_prereqs(), **eligibility.RULES}
        checked = 0
        for code, rule in hand.items():
            read = prereqs.latest(code)
            if not read or "review" in read or not leaves(read) or not leaves(rule):
                continue
            checked += 1
            mine, theirs = {c for c, *_ in leaves(rule)}, {c for c, *_ in leaves(read)}
            for wanted, grade, together in leaves(rule) & leaves(read):
                self.assertIn((wanted, grade, together), leaves(read))
            self.assertTrue(mine & theirs, code)
            if met(read, mine):
                continue
            self.assertIn("review", json.dumps(read), code)
        self.assertGreater(checked, 140)

    def test_dated_versions(self):
        """MGT 160 changes in Winter 2027, so each quarter uses its own version."""
        before, after = (eligibility.expression("MGT 160", CATALOG["courses"]["MGT 160"], t) for t in ("Fall 2026", "Winter 2027"))
        self.assertFalse(met(after, {"MGT 011A", "ECN 001A", "ECN 001B", "STA 103"}))
        self.assertTrue(met(before, {"MGT 011A", "ECN 001A", "ECN 001B", "STA 103"}))
        self.assertTrue(met(after, {"MGT 011A", "MGT 011B", "ECN 001A", "ECN 001B", "STA 103"}))

    def test_names_only_classes_in_the_catalog(self):
        for code, row in prereqs.data().items():
            self.assertIn(code, CATALOG["courses"])
            for _, rule, _ in row.get("needs", ()):
                self.assertLessEqual({c for c, *_ in leaves(rule)}, CATALOG["courses"].keys(), code)


if __name__ == "__main__":
    unittest.main()
