"""The advisor prep sheet: one page to bring to an advising meeting.

It gathers what the planner already marks as needing review or an advisor's
confirmation, puts the most urgent first, and writes it as a print-ready HTML
page and as plain text to paste into an email. It adds no academic facts of
its own: every item keeps the planner's wording and its source link.

Order on the sheet: the meeting part, then the rest for reference.
1. Ask first: will the plan finish on time, failed or unfinished classes, and
   the student's own questions.
2. The next two quarters with classes: class checks and classes missing from
   posted sections.
3. The plan itself and room for notes.
4. For reference, in smaller print: exam credit that hasn't posted yet, degree
   rules the planner can't check, and later quarters. Then numbered sources.

Why it's worth bringing: in a randomized study, CUNY's ASAP program raised
three-year graduation from 22% to 40% (Scrivener et al., MDRC 2015). ASAP pairs
advising with tutoring, career help and money for school, so this shows that
support around advising can matter, not that a sheet can do that alone.
"""
import html
import re

MDRC = "https://www.mdrc.org/work/publications/doubling-graduation-rates"
SOON = 2  # The next two quarters with classes count as "coming up".
QUESTION_CHARS = 600
QUESTION_LINES = 8
DISCLAIMER = ("Made with Aggie Course Planner from the UC Davis catalog. This is not an official degree "
              "audit. Every item here needs review: confirm it with an advisor.")


def _tidy(text):
    """Collapse spaces and drop a sentence repeated right after itself."""
    out = []
    for sentence in re.split(r"(?<=\.)\s+", " ".join(str(text or "").split())):
        if sentence and (not out or sentence != out[-1]):
            out.append(sentence)
    return " ".join(out)


def _item(title, text, source=None):
    source = source if isinstance(source, str) and source.startswith("https://") else None
    return dict(title=title, text=_tidy(text), source=source)


def own_questions(text):
    """The student's own questions: one a line, blank lines dropped."""
    lines = [" ".join(line.split()) for line in str(text or "").splitlines()]
    return [line for line in lines if line][:QUESTION_LINES]


def check_questions(text):
    """None, or a plain message for questions this app won't save."""
    if not isinstance(text, str) or len(text) > QUESTION_CHARS:
        return f"Keep your questions under {QUESTION_CHARS} characters."
    if len([line for line in text.splitlines() if line.strip()]) > QUESTION_LINES:
        return f"Keep it to {QUESTION_LINES} questions. Your advisor can take more next time."
    return None


def _an(word):
    return "an" if word[:1] in "AEFHILMNORSX" else "a"


def timing(done, goal):
    """The first question: will this plan finish on time?"""
    if not done.get("complete"):
        missing = [row["label"] for row in done.get("missing", [])[:3]]
        if missing:
            what = ", ".join(missing) + (" and more" if len(done.get("missing", [])) > 3 else "")
            return f"My plan is still missing {what}. Which classes should fill those?"
        return "My plan isn't finished yet. What should I add to graduate?"
    if done.get("on_time"):
        return f"My plan finishes in {done['last']}, my goal. Does it look right to you?"
    return f"My plan finishes in {done['last']}, after my goal of {goal}. How can I finish on time?"


def gather(evaluation, trouble, offerings, done, *, goal, terms, own=()):
    """Every question for the sheet, soonest first.

    evaluation: engine.evaluate(...). trouble: gpa problems (backend/gpa.trouble).
    offerings: {term: {code: "posted" | "missing" | "unposted"}} from the four-year view.
    done: planner_app.progress.finish(...). terms: future quarters with classes, in order.
    """
    first = [_item("Graduating on time", timing(done, goal))]
    for row in trouble:
        if row["state"] in ("action", "planned"):
            first.append(_item(row["course"], f"I got {_an(row['grade'])} {row['grade']} in {row['term']}. "
                                              f"{row['detail']} Is that my best next step?"))
    minor = evaluation.get("minor") or {}
    if minor.get("slots"):
        shared = minor["shared"]
        first.append(_item(minor["name"], "I want to add this minor. Do my classes cover it"
                           + (f", and can {' and '.join(shared)} count for both my major and the minor?" if shared else "?"),
                           minor["source"]))
    first += [_item("My question", q) for q in own]

    by_term = {}
    for check in evaluation["checks"]:
        if check["status"] == "review":
            by_term.setdefault(check["term"], {})[check["course"]] = _item(
                check["course"], check["message"], check.get("source"))
    for term, codes in offerings.items():
        for code, mark in codes.items():
            if mark == "missing":
                note = f"Not in the posted {term} sections. Is it offered then, or should I move it?"
                found = by_term.setdefault(term, {}).get(code)
                if found:
                    found["text"] += " " + note
                else:
                    by_term[term][code] = _item(code, note)
    order = {t: i for i, t in enumerate(terms)}
    soon_terms = set(terms[:SOON])
    groups = [(term, list(by_term[term].values())) for term in sorted(by_term, key=lambda t: order.get(t, -1))]
    soon = [g for g in groups if g[0] in soon_terms or g[0] not in order]
    later = [g for g in groups if g[0] in order and g[0] not in soon_terms]

    credit = [_item(f"AP {e.get('name', 'exam')}" + (f", score {e['score']}" if e.get("score") else ""),
                    e.get("detail", ""), e.get("source"))
              for e in evaluation["ledger"]["entries"]
              if e.get("category") == "exam" and e.get("status") in ("expected", "review")]

    rules, seen = [], set()
    for row in evaluation["requirements"] + evaluation.get("breadth", {}).get("rows", []):
        if row.get("status") == "review" and row["id"] not in seen:
            seen.add(row["id"])
            rules.append(_item(row["label"], row.get("detail", ""), row.get("source")))
    return dict(first=first, soon=soon, credit=credit, rules=rules, later=later)


def count(sheet):
    return (len(sheet["first"]) + len(sheet["credit"]) + len(sheet["rules"])
            + sum(len(items) for _, items in sheet["soon"] + sheet["later"]))


def _sections(sheet, part=None):
    """(heading, [(subheading or None, items)]) in sheet order, empty ones left out.
    part: "meeting" (asked in the meeting), "reference" (the rest) or None for both."""
    soon_names = " and ".join(term for term, _ in sheet["soon"])
    found = [("meeting", "Ask first", [(None, sheet["first"])]),
             ("meeting", f"Coming up: {soon_names}", sheet["soon"]),
             ("reference", "Exam credit to confirm", [(None, sheet["credit"])]),
             ("reference", "Degree rules the app can't check", [(None, sheet["rules"])]),
             ("reference", "Later quarters", sheet["later"])]
    return [(head, [(sub, items) for sub, items in groups if items])
            for where, head, groups in found if part in (None, where) and any(items for _, items in groups)]


def _numbered(sheet):
    """Each source link once, numbered in the order the sheet first uses it."""
    numbers = {}
    for _, groups in _sections(sheet, "meeting") + _sections(sheet, "reference"):
        for _, items in groups:
            for item in items:
                if item["source"] and item["source"] not in numbers:
                    numbers[item["source"]] = len(numbers) + 1
    return numbers


def text(sheet, facts, plan_rows, *, made):
    """Plain text to paste into an email or an appointment note."""
    numbers = _numbered(sheet)
    lines = [f"Questions for my advising meeting ({made})", ""]
    lines += [f"{label}: {value}" for label, value in facts]
    for head, groups in _sections(sheet, "meeting") + _sections(sheet, "reference"):
        lines += ["", head.upper()]
        for sub, items in groups:
            if sub:
                lines.append(sub)
            for item in items:
                ref = f" [{numbers[item['source']]}]" if item["source"] else ""
                lines.append(f"- {item['title']}: {item['text']}{ref}")
    lines += ["", "MY PLAN"] + [f"{term} ({status}): {', '.join(classes)}" for term, status, classes in plan_rows]
    if numbers:
        lines += ["", "SOURCES"] + [f"[{n}] {url}" for url, n in numbers.items()]
    return "\n".join(lines + ["", DISCLAIMER]) + "\n"


CSS = """
:root { --ink: #142b49; --soft: #586a81; --line: #c9d5e3; --wash: #eef3f9; --link: #164e93; }
* { box-sizing: border-box; }
body { margin: 0; background: #f6f8fb; color: var(--ink);
       font: 15px/1.45 "DM Sans", system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif; }
main { max-width: 780px; margin: 24px auto; background: #fff; padding: 36px 44px;
       border: 1px solid var(--line); border-radius: 12px; }
h1 { font: 700 26px/1.15 "Source Serif 4", Georgia, serif; margin: 0 0 4px; letter-spacing: -.02em; }
h2 { font-size: 16px; margin: 22px 0 6px; padding-bottom: 3px; border-bottom: 2px solid var(--ink); }
h3 { font-size: 14px; margin: 10px 0 2px; color: var(--soft); }
p.lead, .made, .fine { color: var(--soft); }
.made { margin: 0 0 14px; }
.blanks { display: flex; gap: 18px; margin: 10px 0 14px; color: var(--soft); }
.blanks span { flex: 1; border-bottom: 1px solid var(--line); padding-bottom: 2px; }
dl.facts { display: grid; grid-template-columns: max-content 1fr; gap: 2px 14px; margin: 0;
           background: var(--wash); padding: 10px 14px; border-radius: 8px; }
dl.facts dt { font-weight: 700; } dl.facts dd { margin: 0; }
ul.ask { list-style: none; padding: 0; margin: 0; }
ul.ask li { display: flex; gap: 8px; padding: 4px 0; break-inside: avoid; }
.box { flex: none; width: 13px; height: 13px; margin-top: 4px; border: 1.5px solid var(--ink); border-radius: 2px; }
sup a { color: var(--link); text-decoration: none; font-weight: 700; }
table.plan { width: 100%; border-collapse: collapse; font-size: 13.5px; }
table.plan th, table.plan td { text-align: left; vertical-align: top; padding: 3px 8px 3px 0;
                               border-bottom: 1px solid var(--line); }
table.plan th { white-space: nowrap; }
.notes div { height: 30px; border-bottom: 1px solid var(--line); }
.reference { font-size: 13px; margin-top: 26px; }
.reference > h2:first-child { font-size: 17px; border: 0; color: var(--soft); margin-bottom: 0; }
.reference h2 { font-size: 14px; border-bottom-width: 1px; }
ol.sources { font-size: 12px; color: var(--soft); padding-left: 22px; word-break: break-all; }
ol.sources a { color: var(--link); }
.fine { font-size: 12px; margin-top: 16px; }
button.print { float: right; font: 600 14px system-ui, sans-serif; color: #fff; background: #123664;
               border: 0; border-radius: 8px; padding: 8px 14px; cursor: pointer; }
@page { size: letter; margin: 0.55in; }
@media print {
  body { background: #fff; font-size: 10.5pt; }
  .reference { font-size: 9pt; break-before: page; margin-top: 0; }
  main { margin: 0; padding: 0; border: 0; max-width: none; }
  button.print { display: none; }
  h2 { break-after: avoid; }
  a { color: inherit; }
}
"""


def page(sheet, facts, plan_rows, *, made, title="Advisor meeting prep"):
    """A print-ready HTML page: questions, the plan, room for notes and numbered sources."""
    e = html.escape
    numbers = _numbered(sheet)
    out = ["<!DOCTYPE html>", '<html lang="en"><head><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           f"<title>{e(title)}</title><style>{CSS}</style></head><body><main>",
           '<button class="print" type="button" onclick="window.print()">Print or save as PDF</button>',
           f"<h1>{e(title)}</h1>", f'<p class="made">Made {e(made)} with Aggie Course Planner</p>',
           '<div class="blanks"><span>Advisor</span><span>Meeting date</span></div>',
           '<dl class="facts">'] + [f"<dt>{e(k)}</dt><dd>{e(v)}</dd>" for k, v in facts] + ["</dl>"]
    def section(head, groups):
        out.append(f"<h2>{e(head)}</h2>")
        for sub, items in groups:
            if sub:
                out.append(f"<h3>{e(sub)}</h3>")
            out.append('<ul class="ask">')
            for item in items:
                ref = (f'<sup><a href="#source-{numbers[item["source"]]}">[{numbers[item["source"]]}]</a></sup>'
                       if item["source"] else "")
                out.append(f'<li><span class="box" aria-hidden="true"></span><span><strong>{e(item["title"])}'
                           f'</strong>: {e(item["text"])}{ref}</span></li>')
            out.append("</ul>")

    for head, groups in _sections(sheet, "meeting"):
        section(head, groups)
    out += ["<h2>My plan</h2>", '<table class="plan"><tbody>']
    out += [f"<tr><th scope=\"row\">{e(term)}</th><td>{e(status)}</td><td>{e(', '.join(classes))}</td></tr>"
            for term, status, classes in plan_rows]
    out += ["</tbody></table>", "<h2>Notes and next steps</h2>", '<div class="notes">' + "<div></div>" * 6 + "</div>"]
    reference = _sections(sheet, "reference")
    if reference:
        out += ['<section class="reference">', "<h2>For reference: more to confirm when there's time</h2>"]
        for head, groups in reference:
            section(head, groups)
        out.append("</section>")
    if numbers:
        out += ["<h2>Sources</h2>", '<ol class="sources">']
        out += [f'<li id="source-{n}"><a href="{e(url)}">{e(url)}</a></li>' for url, n in numbers.items()]
        out.append("</ol>")
    out += [f'<p class="fine">{e(DISCLAIMER)}</p>', "</main></body></html>"]
    return "\n".join(out) + "\n"
