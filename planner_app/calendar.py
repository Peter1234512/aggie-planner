"""A read-only weekly calendar (FullCalendar, MIT) as a Streamlit v2 component.

FullCalendar's standard bundle is stored in vendor/ (no CDN needed) and runs
inside the component's shadow root. Every block is labeled with its class
name, so color is never the only way to tell classes apart, and the page
always shows the same meetings as a table too.
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st

_LIB = (Path(__file__).parent / "vendor" / "fullcalendar.global.min.js").read_text(encoding="utf-8")
WEEK_OF = "2027-01-04"  # Any Monday works: the calendar shows weekdays only.
# The original app's class colors, fixed order: (fill, edge, text) for light, then dark.
# Text on its fill is at least 5.7:1 in both.
COLORS = [(("#dfebff", "#4d88ec", "#204f97"), ("#21375a", "#4d88ec", "#b9d3ff")),
          (("#eee6ff", "#9867e4", "#643ca1"), ("#332f58", "#9867e4", "#d5c2ff")),
          (("#d8f2e9", "#31ac85", "#12624e"), ("#1a3f41", "#31ac85", "#9fe6cb")),
          (("#ffead9", "#ef904a", "#954712"), ("#483933", "#ef904a", "#ffc79c")),
          (("#fce0ec", "#e36297", "#8b285b"), ("#452e46", "#e36297", "#ffb6d3")),
          (("#d6f1f9", "#3d9fc6", "#125574"), ("#1d3c51", "#3d9fc6", "#a3dcf2")),
          (("#fff2c2", "#d4a324", "#795b08"), ("#413d2a", "#d4a324", "#f5d77f")),
          (("#e2efd0", "#83af43", "#416418"), ("#2e4032", "#83af43", "#c7e59a"))]
BUSY = (("#eef2f6", "#8a96a6", "#3e4d60"), ("#1a2433", "#7d8a9c", "#c9d2de"))

_HTML = """<div class="frame"><div class="cal" role="region" aria-label="Weekly class calendar"></div></div>"""

_CSS = """
.frame {
  container-type: inline-size;
  background: var(--st-secondary-background-color);
  border: 1px solid var(--st-border-color);
  border-radius: 12px;
  overflow: hidden;
  color: var(--st-text-color);
  font-family: var(--st-font);
  font-size: 0.8rem;
}
.cal {
  --fc-border-color: var(--st-border-color);
  --fc-page-bg-color: var(--st-secondary-background-color);
  --fc-neutral-bg-color: var(--st-secondary-background-color);
  --fc-today-bg-color: transparent;
}
.fc .fc-col-header-cell-cushion,
.fc .fc-timegrid-slot-label-cushion {
  color: var(--st-text-color);
  text-decoration: none;
}
.fc .fc-timegrid-slot { height: 2.5em; }
.fc .fc-timegrid-event {
  background: var(--fill);
  border: 0;
  border-left: 4px solid var(--edge);
  border-radius: 5px;
  box-shadow: none;
}
.fc .fc-event-main { color: var(--ink); padding: 3px 6px; overflow: hidden; }
.fc .busy {
  background: repeating-linear-gradient(135deg, var(--fill) 0 5px, transparent 5px 7px);
  border-left-style: dashed;
}
/* Review blocks: the class's own color as a dashed outline, so they read as study time, not class. */
.fc .review {
  background: var(--fc-page-bg-color);
  border: 1px dashed var(--edge);
  border-left: 4px dashed var(--edge);
}
.block-title { font-weight: 700; line-height: 1.2; }
.block-line { line-height: 1.2; opacity: 0.85; }
/* On phones the blocks are narrow: keep the class name, drop the extra lines. */
@container (max-width: 560px) {
  .frame { font-size: 0.7rem; }
  .block-line { display: none; }
  .fc .fc-event-main { padding: 1px 2px; }
}
"""

_JS = _LIB + """

const calendars = new WeakMap()

function blockContent(arg) {
  const props = arg.event.extendedProps || {}
  const nodes = []
  const title = document.createElement("div")
  title.className = "block-title"
  title.textContent = arg.event.title
  nodes.push(title)
  for (const text of [props.line1, props.line2]) {
    if (!text) continue
    const line = document.createElement("div")
    line.className = "block-line"
    line.textContent = text
    nodes.push(line)
  }
  return { domNodes: nodes }
}

export default function (component) {
  const { data, parentElement } = component
  const host = parentElement.querySelector(".cal")
  if (!host) return
  let calendar = calendars.get(parentElement)
  if (!calendar) {
    calendar = new FullCalendar.Calendar(host, {
      initialView: "timeGridWeek",
      initialDate: data.weekOf,
      headerToolbar: false,
      weekends: false,
      allDaySlot: false,
      nowIndicator: false,
      editable: false,
      height: "auto",
      expandRows: false,
      slotMinTime: data.min,
      slotMaxTime: data.max,
      slotDuration: "00:30:00",
      slotLabelInterval: "01:00",
      dayHeaderFormat: { weekday: parentElement.clientWidth < 640 ? "short" : "long" },
      eventContent: blockContent,
      eventDidMount: (info) => {
        const p = info.event.extendedProps || {}
        info.el.setAttribute("aria-label", [info.event.title, p.when, p.line1, p.line2].filter(Boolean).join(", "))
        if (p.busy) info.el.classList.add("busy")
        if (p.review) info.el.classList.add("review")
        info.el.style.setProperty("--fill", p.fill)
        info.el.style.setProperty("--edge", p.edge)
        info.el.style.setProperty("--ink", p.ink)
      },
    })
    calendars.set(parentElement, calendar)
    calendar.render()
  }
  calendar.setOption("slotMinTime", data.min)
  calendar.setOption("slotMaxTime", data.max)
  calendar.removeAllEvents()
  for (const event of data.events || []) calendar.addEvent(event)
  return () => {
    const existing = calendars.get(parentElement)
    if (existing) existing.destroy()
    calendars.delete(parentElement)
  }
}
"""

_CALENDAR = st.components.v2.component("aggie_week_calendar", html=_HTML, css=_CSS, js=_JS)


def _time(minutes):
    hour, minute = divmod(int(minutes), 60)
    return f"{hour:02d}:{minute:02d}:00"


def _date(day):
    return f"2027-01-{4 + int(day):02d}"


def events(meetings, busy, dark=False):
    """meetings: dicts with course, slot, day, start, end, kind, room, who, when, and review=True for a
    review block (backend/review.py)."""
    rows = []
    for m in meetings:
        fill, edge, ink = COLORS[m["slot"] % len(COLORS)][1 if dark else 0]
        title = f"{m['course']} review" if m.get("review") else m["course"]  # Short blocks show only the title.
        rows.append(dict(title=title, start=f"{_date(m['day'])}T{_time(m['start'])}",
                         end=f"{_date(m['day'])}T{_time(m['end'])}", borderColor=edge,
                         extendedProps=dict(line1=m.get("kind", ""), line2=m.get("room", ""),
                                            when=m.get("when", ""), fill=fill, edge=edge, ink=ink,
                                            review=bool(m.get("review")))))
    for b in busy:
        fill, edge, ink = BUSY[1 if dark else 0]
        for day in b["days"]:
            rows.append(dict(title=b["label"], start=f"{_date(day)}T{_time(b['start'])}",
                             end=f"{_date(day)}T{_time(b['end'])}", borderColor=edge,
                             extendedProps=dict(line1="Busy", busy=True, when="", fill=fill, edge=edge,
                                                ink=ink)))
    return rows


def week_calendar(meetings, busy, *, key, dark=False):
    starts = [m["start"] for m in meetings] + [b["start"] for b in busy]
    ends = [m["end"] for m in meetings] + [b["end"] for b in busy]
    # Show the hours that have something in them, so the classes are on screen right away.
    low = min(starts) // 60 if starts else 8
    high = max(-(-max(ends) // 60) if ends else 17, low + 4)
    _CALENDAR(key=key, data={"weekOf": WEEK_OF, "events": events(meetings, busy, dark),
                             "min": f"{low:02d}:00:00", "max": f"{min(high, 24):02d}:00:00"})
