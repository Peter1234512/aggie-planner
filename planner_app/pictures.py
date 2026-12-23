"""Two pictures drawn in the page (Streamlit v2 components, no iframe).

path(): Home's row of quarters from the first one to graduation.
board(): the graduation plan as a grid, school years down and quarters across.

Both build their HTML with textContent only, so nothing from a saved plan is
ever read as markup. Color is never the only signal: every class says its role
in words and every quarter says its state in words.
"""
from __future__ import annotations

import streamlit as st

# Role colors: the first three slots of the validated default palette (light, dark), and a plum for
# the minor that passes the same check against those three and the retake red (violet is too close to the blue).
# They sit beside a text label on every class, which is the relief for the
# light-mode slots that are under 3:1 on white.
ROLES = {
    "major": ("Major", "#257de0", "#338ced"),
    "minor": ("Minor", "#8e3a8c", "#c65fc0"),
    "ge": ("GE", "#f47230", "#e76624"),
    "writing": ("Writing", "#00b894", "#00a888"),
    "retake": ("Retake", "#D0372F", "#F0706A"),
    "free": ("Free choice", "#8A96A6", "#7D8A9C"),
}
GOLD = ("#D79A00", "#F2C14E")  # Next quarter. A shape, never text.
RED_TEXT = ("#A8231C", "#F4A19B")
LOW_GRADES = ("F", "NP", "D+", "D", "D-")

_SHARED_CSS = """
:host { display: block; }
.wrap {
  --ink: var(--st-text-color, #0F1B2D);
  --muted: color-mix(in srgb, var(--ink) 68%, var(--st-background-color, #fff));
  --line: color-mix(in srgb, var(--st-border-color, #DFE4EA) 85%, transparent);
  --soft: var(--st-secondary-background-color, #F3F5F8);
  font-family: var(--st-font, "DM Sans", system-ui, sans-serif);
  color: var(--ink);
  font-size: 0.875rem;
  line-height: 1.4;
  font-variant-numeric: tabular-nums;
}
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
"""

# ---------------------------------------------------------------- path picture

_PATH_HTML = """<div class="wrap"><div class="path"></div></div>"""

_PATH_CSS = _SHARED_CSS + """
.path { display: grid; gap: 0.55rem; padding: 0.25rem 4px 0.5rem 0; }
.years { display: flex; gap: 0.6rem; align-items: end; }
.year { display: grid; gap: 0.4rem; flex: var(--n) 1 0; min-width: 0; }
.year-label { font-size: 0.75rem; color: var(--muted); white-space: nowrap; }
.steps { display: flex; gap: 3px; }
.q {
  flex: 1 1 0; height: 14px; border-radius: 4px; position: relative;
  background: color-mix(in srgb, var(--plan) var(--mix), var(--st-background-color, #fff));
}
.q.done { background: var(--ink); }
.q.next { background: var(--gold); }
.q.empty { background: transparent; box-shadow: inset 0 0 0 1px var(--line); }
.q.late {
  background: repeating-linear-gradient(135deg, var(--late) 0 3px, transparent 3px 6px);
  box-shadow: inset 0 0 0 1px var(--late);
}
.q.goal::after {
  content: ""; position: absolute; right: -3px; top: -7px; bottom: -7px; width: 2px;
  border-radius: 1px; background: var(--ink);
}
.key { display: flex; flex-wrap: wrap; gap: 0.35rem 1.1rem; color: var(--muted); font-size: 0.8125rem; }
.key span { display: inline-flex; align-items: center; gap: 0.4rem; }
.key i { display: inline-block; width: 14px; height: 10px; border-radius: 3px; }
.key i.done { background: var(--ink); }
.key i.next { background: var(--gold); }
.key i.plan { background: color-mix(in srgb, var(--plan) var(--mix), var(--st-background-color, #fff)); }
.key i.goal { width: 2px; height: 14px; border-radius: 1px; background: var(--ink); }
.key i.late { background: repeating-linear-gradient(135deg, var(--late) 0 3px, transparent 3px 6px);
  box-shadow: inset 0 0 0 1px var(--late); }
"""

_PATH_JS = """
function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text) node.textContent = text
  return node
}

export default function (component) {
  const { data, parentElement } = component
  const root = parentElement.querySelector(".path")
  if (!root || !data) return
  root.style.setProperty("--gold", data.gold)
  root.style.setProperty("--plan", data.plan)
  root.style.setProperty("--mix", data.mix)
  root.style.setProperty("--late", data.late)
  root.setAttribute("role", "img")
  root.setAttribute("aria-label", data.label)
  const years = el("div", "years")
  for (const year of data.years) {
    const box = el("div", "year")
    box.style.setProperty("--n", String(year.quarters.length))
    box.append(el("span", "year-label", year.label))
    const steps = el("div", "steps")
    for (const q of year.quarters) {
      const step = el("span", "q " + q.state + (q.goal ? " goal" : ""))
      step.title = q.title
      steps.append(step)
    }
    box.append(steps)
    years.append(box)
  }
  const key = el("div", "key")
  key.setAttribute("aria-hidden", "true")
  for (const [cls, text] of data.key) {
    const item = el("span")
    item.append(el("i", cls), document.createTextNode(text))
    key.append(item)
  }
  root.replaceChildren(years, key)
}
"""

_PATH = st.components.v2.component("aggie_path", html=_PATH_HTML, css=_PATH_CSS, js=_PATH_JS)


def path(quarters, *, label, dark=False, key="path"):
    """quarters: dicts with term, state (done/next/plan/empty/late), goal (bool), title."""
    years, seen = [], {}
    for q in quarters:
        season, year = q["term"].split()
        fall = int(year) - (season != "Fall")
        if fall not in seen:
            seen[fall] = dict(label=f"{fall}–{str(fall + 1)[-2:]}", quarters=[])
            years.append(seen[fall])
        seen[fall]["quarters"].append(q)
    states = {q["state"] for q in quarters}
    legend = [(c, t) for c, t in (("done", "Done"), ("next", "Next up"), ("plan", "Planned"),
                                  ("late", "After your goal")) if c in states]
    legend.append(("goal", "Your goal"))
    i = 1 if dark else 0
    _PATH(key=key, data=dict(years=years, label=label, key=legend, gold=GOLD[i],
                             plan=ROLES["major"][1 + i], late=ROLES["retake"][1 + i],
                             mix="45%" if dark else "24%"))


# ---------------------------------------------------------------- plan board

_BOARD_HTML = """<div class="wrap"><div class="board"></div></div>"""

_BOARD_CSS = _SHARED_CSS + """
.board { container-type: inline-size; }
.grid {
  display: grid;
  grid-template-columns: 5.5rem repeat(var(--cols), minmax(0, 1fr));
  border-top: 1px solid var(--line);
}
.year {
  padding: 0.85rem 0.75rem 0.85rem 0;
  border-bottom: 1px solid var(--line);
  display: grid; align-content: start; gap: 0.1rem;
}
.year b { font-weight: 600; }
.year span { color: var(--muted); font-size: 0.8125rem; }
.cell {
  padding: 0.7rem 0.7rem 0.85rem;
  border-bottom: 1px solid var(--line);
  border-left: 1px solid var(--line);
  min-height: 5.5rem;
  display: grid; align-content: start; gap: 0.4rem;
  position: relative;
}
.cell.none { background: transparent; }
.cell.next::before, .cell.late::before {
  content: ""; position: absolute; left: -1px; right: 0; top: -1px; height: 3px;
}
.cell.next::before { background: var(--gold); }
.cell.late::before { background: repeating-linear-gradient(135deg, var(--late) 0 4px, transparent 4px 8px); }
.cell.empty { background: repeating-linear-gradient(135deg, transparent 0 7px,
  color-mix(in srgb, var(--line) 55%, transparent) 7px 8px); }
.head { display: flex; align-items: baseline; gap: 0.5rem; flex-wrap: wrap; min-height: 1.6rem; }
.term { font-weight: 600; }
.units { color: var(--muted); font-size: 0.8125rem; }
.mark { font-size: 0.75rem; font-weight: 600; }
.mark.warn { color: var(--red); }
.add {
  all: unset; box-sizing: border-box; margin-left: auto; cursor: pointer;
  width: 1.6rem; height: 1.6rem; border-radius: 7px; display: grid; place-items: center;
  color: var(--muted); font-size: 1.1rem; line-height: 1;
}
.add:hover { background: var(--soft); color: var(--ink); }
.add:focus-visible, .chip:focus-visible { outline: 2px solid var(--st-primary-color, #17396A); outline-offset: 2px; }
ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.35rem; }
.chip {
  all: unset; box-sizing: border-box; width: 100%; position: relative;
  display: grid; grid-template-columns: minmax(0, 1fr) auto; column-gap: 0.5rem;
  padding: 0.4rem 0.55rem 0.45rem 0.8rem; border-radius: 8px;
  background: var(--soft);
}
button.chip { cursor: pointer; }
button.chip:hover { background: color-mix(in srgb, var(--soft), var(--ink) 7%); }
.chip::before {
  content: ""; position: absolute; left: 0.3rem; top: 0.45rem; bottom: 0.45rem; width: 3px;
  border-radius: 2px; background: var(--role);
}
.chip.retake::before { background: repeating-linear-gradient(180deg, var(--role) 0 4px, transparent 4px 6px); }
.chip.past { background: transparent; box-shadow: inset 0 0 0 1px var(--line); }
.chip.past::before { display: none; }
.chip.past { padding-left: 0.55rem; }
.chip.problem { box-shadow: inset 0 0 0 1.5px var(--red); }
.chip.slot { background: transparent; outline: 1.5px dashed var(--role); outline-offset: -1.5px; }
.chip.slot .side { color: var(--ink); font-weight: 600; }
.chip[draggable="true"] { cursor: grab; -webkit-user-drag: element; user-select: none; }
.chip.dragging { opacity: 0.45; }
.cell.over { background: color-mix(in srgb, var(--gold) 16%, transparent); }
.lock { display: inline-flex; align-items: center; gap: 0.2rem; }
.lock svg { width: 0.75rem; height: 0.75rem; }
.unsure { color: var(--red); font-weight: 700; margin-left: 0.25rem; }
.total { color: var(--muted); font-size: 0.75rem; margin-left: auto; white-space: nowrap; }
.total + .add { margin-left: 0; }
.before { color: var(--muted); font-size: 0.8125rem; padding: 0 0 0.6rem; }
.before b { color: var(--ink); font-weight: 600; }

.code { font-weight: 600; white-space: nowrap; }
.side { font-size: 0.75rem; color: var(--muted); text-align: right; white-space: nowrap; align-self: baseline; }
.grade { font-weight: 600; color: var(--ink); font-size: 0.8125rem; }
.grade.low { color: var(--red); }
.name { grid-column: 1 / -1; color: var(--muted); font-size: 0.8125rem; line-height: 1.3; }
.why { grid-column: 1 / -1; color: var(--red); font-size: 0.8125rem; font-weight: 600; line-height: 1.3; }
.nothing { color: var(--muted); font-size: 0.8125rem; }
.legend {
  display: flex; flex-wrap: wrap; gap: 0.35rem 1.2rem; padding-top: 0.75rem;
  color: var(--muted); font-size: 0.8125rem;
}
.legend span { display: inline-flex; align-items: center; gap: 0.45rem; }
.legend i { display: inline-block; width: 3px; height: 0.9rem; border-radius: 2px; }
.legend i.box { width: 0.9rem; height: 0.7rem; border-radius: 3px; background: transparent !important; }
@container (max-width: 640px) {
  .grid { grid-template-columns: minmax(0, 1fr); border-top: 0; }
  .year { padding: 1.1rem 0 0.4rem; border-bottom: 0; grid-auto-flow: column; justify-content: start;
    gap: 0.6rem; align-items: baseline; }
  .cell { border-left: 0; border-top: 1px solid var(--line); border-bottom: 0; min-height: 0; padding: 0.7rem 0 0.8rem; }
  .cell.none { display: none; }
  .cell.empty { background: none; }
  .cell.next::before, .cell.late::before { left: 0; }
}
"""

_BOARD_JS = """
const senders = new WeakMap()

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text) node.textContent = text
  return node
}

const LOCK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true">' +
  '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>'

function chip(item, interactive) {
  const clickable = interactive && !item.past
  const node = el(clickable ? "button" : "div", "chip")
  if (clickable) {
    node.type = "button"
    node.dataset.action = "pick"
    node.dataset.value = item.code
    if (!item.locked) {
      node.draggable = true
      node.dataset.code = item.code
    }
  }
  if (item.past) node.classList.add("past")
  if (item.kind === "retake") node.classList.add("retake")
  if (item.problem) node.classList.add("problem")
  if (item.slot) node.classList.add("slot")
  node.style.setProperty("--role", item.color || "transparent")
  const code = el("span", "code", item.slot || item.code)
  if (item.unsure) {
    const mark = el("span", "unsure", "?")
    mark.title = item.unsure
    code.append(mark)
  }
  node.append(code)
  if (item.past) {
    const grade = el("span", "side grade" + (item.low ? " low" : ""), item.grade)
    node.append(grade)
  } else {
    const side = el("span", "side" + (item.locked ? " lock" : ""), item.tag)
    if (item.locked) side.insertAdjacentHTML("afterbegin", LOCK)
    node.append(side)
  }
  if (item.title) node.append(el("span", "name", item.title))
  if (item.problem) node.append(el("span", "why", item.problem))
  // The visible text is the name; this only adds what pressing it does.
  if (item.unsure) node.append(el("span", "sr", ". " + item.unsure))
  if (clickable) node.append(el("span", "sr", item.slot ? ". Press to pick a class for this GE." :
    item.locked ? ". Locked. Press to unlock, swap or remove it." : ". Press or drag to move, swap or remove it."))
  const li = el("li")
  li.append(node)
  return li
}

function cell(q, interactive) {
  if (!q) {
    const blank = el("div", "cell none")
    blank.setAttribute("aria-hidden", "true")
    return blank
  }
  const box = el("section", "cell " + q.state)
  box.setAttribute("aria-label", q.label)
  const head = el("div", "head")
  head.append(el("span", "term", q.term))
  if (q.units) head.append(el("span", "units", q.units))
  for (const mark of q.marks) head.append(el("span", "mark" + (mark.warn ? " warn" : ""), mark.text))
  if (q.total) {
    const total = el("span", "total", q.total)
    total.title = "Units toward the 180 you need to graduate, counting this quarter"
    head.append(total)
  }
  if (interactive && q.canAdd) {
    box.dataset.drop = q.term
    const add = el("button", "add", "+")
    add.type = "button"
    add.dataset.action = "add"
    add.dataset.value = q.term
    add.setAttribute("aria-label", "Add a class to " + q.term)
    add.title = "Add a class to " + q.term
    head.append(add)
  }
  box.append(head)
  if (q.classes.length) {
    const list = el("ul")
    for (const item of q.classes) list.append(chip(item, interactive))
    box.append(list)
  } else {
    box.append(el("span", "nothing", q.empty))
  }
  return box
}

export default function (component) {
  const { data, parentElement, setTriggerValue } = component
  const root = parentElement.querySelector(".board")
  if (!root || !data) return
  senders.set(parentElement, setTriggerValue)
  if (!root.dataset.wired) {
    root.dataset.wired = "1"
    root.addEventListener("click", (event) => {
      const target = event.target.closest("[data-action]")
      if (!target) return
      const send = senders.get(parentElement)
      if (send) send(target.dataset.action, target.dataset.value)
    })
    // Drag a class to another quarter. The app rechecks prerequisites before it moves.
    let dragged = null
    root.addEventListener("dragstart", (event) => {
      const node = event.target.closest && event.target.closest("[data-code]")
      if (!node) return
      dragged = node.dataset.code
      node.classList.add("dragging")
      event.dataTransfer.effectAllowed = "move"
      event.dataTransfer.setData("text/plain", dragged)
    })
    root.addEventListener("dragend", (event) => {
      dragged = null
      root.querySelectorAll(".dragging, .over").forEach((n) => n.classList.remove("dragging", "over"))
    })
    root.addEventListener("dragover", (event) => {
      const cell = dragged && event.target.closest("[data-drop]")
      if (!cell) return
      event.preventDefault()
      event.dataTransfer.dropEffect = "move"
      root.querySelectorAll(".over").forEach((n) => n !== cell && n.classList.remove("over"))
      cell.classList.add("over")
    })
    root.addEventListener("drop", (event) => {
      const cell = dragged && event.target.closest("[data-drop]")
      if (!cell) return
      event.preventDefault()
      const send = senders.get(parentElement)
      if (send) send("move", dragged + "|" + cell.dataset.drop)
      dragged = null
    })
  }
  root.style.setProperty("--gold", data.gold)
  root.style.setProperty("--late", data.late)
  root.style.setProperty("--red", data.red)
  const before = el("div", "before")
  if (data.before) {
    before.append(el("b", "", data.before[0]), document.createTextNode(" " + data.before[1]))
  }
  const grid = el("div", "grid")
  grid.style.setProperty("--cols", String(data.seasons.length))
  for (const year of data.years) {
    const label = el("div", "year")
    label.append(el("b", "", year.label), el("span", "", year.sub))
    grid.append(label)
    for (const season of data.seasons) grid.append(cell(year.quarters[season], data.interactive))
  }
  const legend = el("div", "legend")
  legend.setAttribute("aria-hidden", "true")
  for (const [color, text, box] of data.legend) {
    const item = el("span")
    const swatch = el("i", box ? "box" : "")
    if (box === "dashed") swatch.style.outline = "1.5px dashed " + color
    else if (box) swatch.style.boxShadow = "inset 0 0 0 1.5px " + color
    else swatch.style.background = color
    item.append(swatch, document.createTextNode(text))
    legend.append(item)
  }
  root.replaceChildren(...(data.before ? [before] : []), grid, legend)
}
"""

_BOARD = st.components.v2.component("aggie_plan_board", html=_BOARD_HTML, css=_BOARD_CSS, js=_BOARD_JS)


def role_color(kind, dark=False):
    return ROLES[kind][2 if dark else 1]


def board(years, seasons, *, key, dark=False, interactive=True, legend=(), on_pick=None, on_add=None,
          on_move=None, before=None):
    """years: dicts with label, sub and quarters {season: quarter}. See app_pages/plan.py.

    `before`: (bold, rest) words for credit that comes before the first quarter.
    """
    i = 1 if dark else 0
    data = dict(years=years, seasons=seasons, interactive=interactive, gold=GOLD[i], before=before,
                late=ROLES["retake"][1 + i], red=RED_TEXT[i],
                legend=[[role_color("ge" if k == "slot" else k, dark) if k in ROLES or k == "slot" else RED_TEXT[i], text,
                         "dashed" if k == "slot" else k == "problem"] for k, text in legend])
    callbacks = {}
    if interactive:
        callbacks = dict(on_pick_change=on_pick or (lambda: None), on_add_change=on_add or (lambda: None),
                         on_move_change=on_move or (lambda: None))
    return _BOARD(key=key, data=data, **callbacks)
