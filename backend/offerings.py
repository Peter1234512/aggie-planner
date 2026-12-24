"""The quarters a department says it teaches a class in, from its own list (data/rules.v2.json "quarters").

A list covers one school year. The planner assumes later years match, says so, and keeps each class it
places in a listed quarter. A class the student puts somewhere else stays there, with a note to check.
"""
from pathlib import Path
import json

LISTS = json.loads((Path(__file__).resolve().parents[1] / "data/rules.v2.json").read_text())["quarters"]
CLASSES = {code: spec for spec in LISTS.values() for code in spec["classes"]}
SCHOOL_YEAR = ("Fall", "Winter", "Spring")


def _named(courses, code):
    """The name this class has on a department's list. BIS 027A is MAT 027A there."""
    return next((c for c in (code, *courses.get(code, {}).get("aliases", ())) if c in CLASSES), None)


def quarters(courses, code):
    """The quarters it's limited to, like ("Fall", "Winter"). () when it runs all year or there's no list."""
    name = _named(courses, code)
    found = CLASSES[name]["classes"][name] if name else ()
    return () if len(found) == len(SCHOOL_YEAR) else tuple(found)


def fits(courses, code, term):
    """False when a department's list has the class, but not in this quarter. The lists leave out summer,
    so only a class that runs all year can be planned then."""
    limit = quarters(courses, code)
    return not limit or term.split()[0] in limit


def unlisted(courses, code):
    """True for an undergraduate class its department's full list leaves out this year, like MAT 116."""
    subject = next((s for s in LISTS.values() if s.get("subject") == code.split()[0]), None)
    return bool(subject) and _named(courses, code) is None and code.split()[1][0] in "01"


def whole(courses, code):
    """True when the list this class is on covers its whole department, not just a few classes."""
    name = _named(courses, code)
    return bool(name) and "subject" in CLASSES[name]


def only(courses, code):
    """The one quarter a class is planned in, or None when there's more than one."""
    limit = quarters(courses, code)
    return limit[0] if len(limit) == 1 else None


def _spec(courses, code):
    name = _named(courses, code)
    return CLASSES[name] if name else next(s for s in LISTS.values() if s.get("subject") == code.split()[0])


def said(courses, *codes):
    """"The Math department lists MAT 150A in Fall and Winter only, and MAT 150B in Winter only.", for classes with a limit."""
    out = []
    for name in dict.fromkeys(_spec(courses, c)["department"] for c in codes):
        parts = [f"{c} in {' and '.join(quarters(courses, c))} only" for c in codes if _spec(courses, c)["department"] == name]
        out.append(f"The {name} department lists {', '.join(parts[:-1])}{', and ' if parts[1:] else ''}{parts[-1]}.")
    return " ".join(out)


def problem(courses, code, term):
    """What to check about a class in this quarter, or None."""
    if unlisted(courses, code):
        spec = _spec(courses, code)
        return f"{code} isn't on the {spec['department']} department's {spec['year']} list. Ask when it runs next."
    if not fits(courses, code, term):
        return f"{said(courses, code)} That's its {_spec(courses, code)['year']} list. Move the class, or ask the department about {term}."
    return None


def misplaced(courses, plan, terms):
    """What to check for each planned class that sits outside its department's quarters."""
    found = [(c, t, problem(courses, c, t)) for t in terms for c in plan["quarters"].get(t, ()) if c in courses]
    return [f"{c} is in {t}. {said}" for c, t, said in found if said]


def note(courses, codes):
    """One sentence for a plan with classes that are kept to their department's quarters, or None."""
    specs = {s["department"]: s for s in (_spec(courses, c) for c in codes if quarters(courses, c))}
    if not specs:
        return None
    who = " and ".join(f"the {name} department's {spec['year']} list" for name, spec in sorted(specs.items()))
    return f"Some classes are only taught in certain quarters. This follows {who}, and assumes later years match."
