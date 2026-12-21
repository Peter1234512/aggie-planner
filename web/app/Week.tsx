import { Clock3, Coffee, MapPin, LockKeyhole } from "lucide-react";
import type { Block, Option, Times } from "./model";

export const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];
export function dayText(days: number[]) {
  return days.length === 5 ? "Mon–Fri" : days.map((d) => weekdays[d].slice(0, 3)).join(", ");
}
export function clock(value: number, noSuffix = false) {
  const h = Math.floor(value / 60),
    m = value % 60;
  return (
    (h % 12 || 12) +
    ":" +
    String(m).padStart(2, "0") +
    (noSuffix ? "" : h < 12 || h === 24 ? " AM" : " PM")
  );
}
export function duration(value: number) {
  const hours = Math.floor(value / 60),
    minutes = value % 60;
  return (
    (hours ? hours + "h" : "") + (hours && minutes ? " " : "") + (minutes || !hours ? minutes + "m" : "")
  );
}
function range(start: number, end: number) {
  return clock(start, Math.floor(start / 720) === Math.floor(end / 720)) + "–" + clock(end);
}

type Entry = Times & {
  label: string;
  tone: string;
  sub: string;
  room: string;
  instructor?: string;
  crn?: string;
  open: () => void;
};
type Props = {
  option: Option;
  blocks: Block[];
  list: boolean;
  openCourse: (course: string) => void;
  editBlock: (i: number) => void;
};

export default function Week({ option, blocks, list, openCourse, editBlock }: Props) {
  const entries: Entry[] = [
    ...option.bundles.flatMap((bundle, index) =>
      bundle.meetings.map((m) => ({
        ...m,
        label: bundle.course,
        sub: m.kind + " " + m.section,
        room: m.location,
        instructor: bundle.instructor === "TBA" ? "Instructor TBA" : bundle.instructor,
        crn: bundle.crn,
        tone: "tone-" + index,
        open: () => openCourse(bundle.course),
      })),
    ),
    ...blocks.map((b, index) => ({
      ...b,
      sub: "Blocked time",
      room: "",
      tone: "blocked",
      open: () => editBlock(index),
    })),
  ];
  const dayEntries = weekdays.map((_, index) =>
    entries.filter((m) => m.days.includes(index)).sort((a, b) => a.start - b.start),
  );
  // Keep one quiet hour before later starts, including any personal blocks.
  const earliest = Math.floor(Math.min(...entries.map((e) => e.start)) / 60);
  const first = earliest > 8 ? earliest - 1 : earliest;
  const last = Math.min(24, Math.max(first + 5, Math.ceil(Math.max(...entries.map((e) => e.end)) / 60)));
  const n = last - first;
  if (list)
    return (
      <div className="list-view">
        {dayEntries.map((day, i) => (
          <section key={i}>
            <h3>{weekdays[i]}</h3>
            {day.length === 0 && <p>No meetings</p>}
            {day.map((m, j) => (
              <button className={"list-row " + m.tone} key={j} onClick={m.open}>
                <span>{range(m.start, m.end)}</span>
                <span>
                  <strong>{m.label}</strong> · {m.sub}
                  {m.instructor && (
                    <small className="meeting-instructor">
                      {m.instructor}
                      {m.crn && !m.sub.includes(m.crn) ? " · CRN " + m.crn : ""}
                    </small>
                  )}
                </span>
                {m.room && (
                  <span>
                    <MapPin size={15} />
                    {m.room}
                  </span>
                )}
              </button>
            ))}
          </section>
        ))}
      </div>
    );
  return (
    <div
      className="week-scroll"
      tabIndex={0}
      role="region"
      aria-label="Weekly calendar, Monday through Friday"
    >
      <div className="week">
        <div className="week-head">
          <div>
            <Clock3 size={16} />
          </div>
          {weekdays.map((day) => (
            <div key={day}>{day.slice(0, 3)}</div>
          ))}
        </div>
        <div className="week-body" style={{ height: "calc(var(--hour) * " + n + ")" }}>
          <div className="axis">
            {Array.from({ length: n }, (_, i) => (
              <span key={i} style={{ top: (i / n) * 100 + "%" }}>
                {clock((i + first) * 60).replace(":00", "")}
              </span>
            ))}
          </div>
          {dayEntries.map((day, i) => (
            <div className="day" key={i}>
              {day.map((m, j) => {
                const time = range(m.start, m.end);
                const desc = [
                  weekdays[i],
                  m.label,
                  m.sub,
                  time,
                  m.room,
                  m.instructor,
                  m.crn && !m.sub.includes(m.crn) ? "CRN " + m.crn : "",
                ]
                  .filter(Boolean)
                  .join(", ");
                return (
                  <button
                    key={j}
                    className={"event " + m.tone + (m.end - m.start < 42 ? " short" : "")}
                    title={desc}
                    aria-label={desc}
                    onClick={m.open}
                    style={{
                      top: ((m.start - first * 60) / (n * 60)) * 100 + "%",
                      height: "calc(" + ((m.end - m.start) / (n * 60)) * 100 + "% - 3px)",
                    }}
                  >
                    {m.tone === "blocked" ? (
                      <span>
                        {m.label.toLowerCase().includes("lunch") ? (
                          <Coffee size={15} />
                        ) : (
                          <LockKeyhole size={15} />
                        )}
                        <span>{m.label}</span>
                      </span>
                    ) : (
                      <>
                        <strong>{m.label}</strong>
                        <span>{time}</span>
                        <span className="mobile-start">{clock(m.start, true)}</span>
                        {m.end - m.start >= 75 && <small>{m.sub}</small>}
                        {m.end - m.start >= 100 && m.instructor && (
                          <small className="event-instructor">{m.instructor}</small>
                        )}
                      </>
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
