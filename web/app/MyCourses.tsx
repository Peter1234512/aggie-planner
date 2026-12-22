"use client";
import { useState } from "react";
import {
  Award,
  BookOpen,
  CalendarDays,
  Check,
  CheckCircle2,
  GraduationCap,
  LockKeyhole,
  PencilLine,
  Plus,
  Route,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { CoursePicker, Modal } from "./Shared";
import { CreditTable } from "./ExamCredit";
import AcademicRecord, { grades, terms } from "./AcademicRecord";
import { Eligibility, Progress, repeatable } from "./Progress";
import {
  type Catalog,
  type Draft,
  type HistoryEntry,
  type Plan,
  type PlannerProps,
  type Update,
  unitsText,
} from "./model";

function date(term?: string | null) {
  if (!term) return 0;
  const [season, year] = term.split(" ");
  return +year * 4 + ["Winter", "Spring", "Summer", "Fall"].indexOf(season);
}
export function RecordEditor({
  catalog,
  draft,
  change,
  close,
  initial,
  index,
}: {
  catalog: Catalog;
  draft: Draft;
  change: Update;
  close: () => void;
  initial?: string;
  index?: number;
}) {
  const { plan } = draft;
  const position = index ?? plan.history.findIndex((h) => h.course === initial);
  const record = plan.history[position];
  const make = (course: string): HistoryEntry => ({
    course,
    status: "completed",
    grade: null,
    units: catalog.courses[course].variableUnits ? null : catalog.courses[course].units,
    term: null,
  });
  const [entries, setEntries] = useState<HistoryEntry[]>(
    initial ? [record ? { ...record, units: record.units ?? make(initial).units } : make(initial)] : [],
  );
  const [error, setError] = useState("");
  const [status, setStatus] = useState<HistoryEntry["status"]>("completed");
  const [term, setTerm] = useState<string>("");

  const planned = Object.values(plan.quarters).flat();
  const locked = Object.entries(plan.quarters).flatMap(([t, ids]) =>
    draft.settings?.lockedTerms.includes(t)
      ? ids
      : ids.filter((c) => draft.settings?.lockedCourses.includes(c)),
  );
  const edit = (course: string, patch: Partial<HistoryEntry>) => {
    setEntries((rows) => rows.map((row) => (row.course === course ? { ...row, ...patch } : row)));
    setError("");
  };
  function save() {
    for (const h of entries) {
      if (
        plan.history.some(
          (r, j) => j !== position && r.course === h.course && (r.term || null) === (h.term || null),
        )
      )
        return setError("Choose a different term for each attempt at " + h.course + ".");
      if (h.gradePostedTerm && (!h.term || date(h.gradePostedTerm) < date(h.term)))
        return setError("The grade cannot post before the course term.");
      if (locked.includes(h.course) && !repeatable(h))
        return setError("Unlock " + h.course + " in Degree Routes before moving it to your record.");
      const info = catalog.courses[h.course];
      if (
        h.units != null &&
        (h.units < 0 ||
          h.units > 40 ||
          (info.variableUnits && (h.units < info.units || h.units > (info.maxUnits ?? 40))))
      )
        return setError("Enter valid units for " + h.course + " (" + unitsText(info) + ").");
    }
    const saved = entries.map((e) => ({ ...e, id: e.id || crypto.randomUUID() }));
    const history = record
      ? plan.history.map((h, j) => (j === position ? saved[0] : h))
      : [...saved, ...plan.history];
    const codes = saved
      .map((e) => e.course)
      .filter((c) => {
        const latest = history
          .filter((h) => h.course === c)
          .sort((a, b) => date(b.term) - date(a.term))[0];
        return !repeatable(latest);
      });
    const quarters = Object.fromEntries(
      Object.entries(plan.quarters).map(([t, list]) => [t, list.filter((c) => !codes.includes(c))]),
    );
    change(
      { plan: { ...plan, history, quarters }, confirmed: true, option: 0 },
      record
        ? "Course updated."
        : entries.length + " course" + (entries.length === 1 ? "" : "s") + " added.",
    );
    close();
  }
  return (
    <Modal title={record ? "Edit " + initial : "Add courses"} onClose={close}>
      <div className="record-form">
        {!record && (
          <>
            <p className="muted">
              Search by code or title and save several courses together. To record a repeat, select the
              same course again with a different term.
            </p>
            <div className="entry-defaults">
              <label>
                Default status
                <select
                  value={status}
                  onChange={(e) => setStatus(e.target.value as HistoryEntry["status"])}
                >
                  <option value="completed">Completed</option>
                  <option value="in_progress">In progress</option>
                </select>
              </label>
              <label>
                Default term
                <select value={term} onChange={(e) => setTerm(e.target.value)}>
                  <option value="">Unspecified</option>
                  {terms.map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </select>
              </label>
            </div>
            <CoursePicker
              multiple
              catalog={catalog}
              exclude={entries.map((h) => h.course)}
              onChoose={(course) => {
                setEntries((rows) => [{ ...make(course), status, term: term || null }, ...rows]);
                setError("");
              }}
            />
          </>
        )}
        {!!entries.length && (
          <div className="entries">
            {entries.map((h) => {
              const info = catalog.courses[h.course];
              return (
                <section key={h.course} className="entry">
                  <div className="flex-between">
                    <div>
                      <strong>{h.course}</strong> <small>{info.title}</small>
                    </div>
                    {!record && (
                      <button
                        className="icon"
                        aria-label={"Remove " + h.course + " from selection"}
                        onClick={() => setEntries(entries.filter((r) => r !== h))}
                      >
                        <X size={16} />
                      </button>
                    )}
                  </div>
                  <div className="entry-fields">
                    <label>
                      Status
                      <select
                        aria-label={h.course + " status"}
                        value={h.status}
                        onChange={(e) =>
                          edit(h.course, {
                            status: e.target.value as HistoryEntry["status"],
                            grade: null,
                            gradePostedTerm: null,
                          })
                        }
                      >
                        <option value="completed">Completed</option>
                        <option value="in_progress">In progress</option>
                      </select>
                    </label>
                    <label>
                      Term
                      <select
                        aria-label={h.course + " term"}
                        value={h.term ?? ""}
                        onChange={(e) =>
                          edit(h.course, { term: e.target.value || null, gradePostedTerm: null })
                        }
                      >
                        <option value="">Unspecified</option>
                        {terms.map((t) => (
                          <option key={t}>{t}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Grade
                      <select
                        aria-label={h.course + " grade"}
                        value={h.grade ?? ""}
                        disabled={h.status === "in_progress"}
                        onChange={(e) => edit(h.course, { grade: e.target.value || null })}
                      >
                        <option value="">{h.status === "in_progress" ? "Pending" : "Optional"}</option>
                        {grades.map((g) => (
                          <option key={g}>{g}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Units
                      <input
                        aria-label={h.course + " units"}
                        type="number"
                        min="0"
                        max="40"
                        step="any"
                        placeholder={info.unitsText || String(info.units)}
                        value={h.units ?? ""}
                        onChange={(e) =>
                          edit(h.course, {
                            units: e.target.value === "" ? null : Number(e.target.value),
                          })
                        }
                      />
                    </label>
                  </div>
                  {h.status === "completed" && h.term && (
                    <label>
                      Grade posted
                      <select
                        aria-label={h.course + " grade posted"}
                        value={h.gradePostedTerm || ""}
                        onChange={(e) => edit(h.course, { gradePostedTerm: e.target.value || null })}
                      >
                        <option value="">End of {h.term}</option>
                        {terms
                          .filter((t) => date(t) > date(h.term))
                          .map((t) => (
                            <option key={t}>{t}</option>
                          ))}
                      </select>
                    </label>
                  )}
                  {planned.includes(h.course) && !repeatable(h) && (
                    <p className="flag">Saving moves this course from the plan into your history.</p>
                  )}
                  {(info.variableUnits || h.units !== info.units) && (
                    <p className="flag">
                      {unitsText(info)} in the catalog.{" "}
                      {h.units == null
                        ? "Blank units use the catalog minimum."
                        : "Confirm credit for any difference."}
                    </p>
                  )}
                </section>
              );
            })}
          </div>
        )}
        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
        <div className="actions">
          <button className="secondary" onClick={close}>
            Cancel
          </button>
          <button className="primary" disabled={!entries.length} onClick={save}>
            <Check size={17} />
            {record
              ? "Save changes"
              : "Save courses" + (entries.length ? " (" + entries.length + ")" : "")}
          </button>
        </div>
      </div>
    </Modal>
  );
}

function Exceptions({ plan, update }: { plan: Plan; update: (plan: Plan) => void }) {
  const [note, setNote] = useState("");
  const items = plan.exceptions || [];
  return (
    <details className="dp-exceptions exceptions">
      <summary>Advising notes ({items.length})</summary>
      <p className="muted">
        Keep notes on substitutions and overlapping credit for your advisor. Notes do not count as units.
      </p>
      {items.map((item, i) => (
        <div key={i}>
          {item}
          <button
            className="icon"
            aria-label={"Delete exception " + (i + 1)}
            onClick={() => update({ ...plan, exceptions: items.filter((_, j) => j !== i) })}
          >
            <X size={16} />
          </button>
        </div>
      ))}
      {items.length < 12 && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (note.trim()) {
              update({ ...plan, exceptions: [...items, note.trim()] });
              setNote("");
            }
          }}
        >
          <input
            aria-label="Exception note"
            placeholder="Transfer or substitution…"
            maxLength={300}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
          <button className="secondary" disabled={!note.trim()}>
            Add note
          </button>
        </form>
      )}
    </details>
  );
}

export default function MyCourses({
  catalog,
  draft,
  evaluation,
  change,
  demo,
  openEditor,
  openExams,
}: {
  demo: () => void;
  openEditor: (code?: string, index?: number) => void;
  openExams: () => void;
} & PlannerProps) {
  const { plan, confirmed } = draft;
  const { history } = plan;
  const examRows = evaluation.ledger.entries.filter((e) => e.category === "exam");
  const apButton = (
    <button className="secondary" onClick={openExams}>
      <Award size={17} /> {plan.exams.length ? "Edit AP credit" : "Add AP exam credit"}
    </button>
  );
  const [remove, setRemove] = useState(-1);
  const steps = [
    [BookOpen, "Record your courses", "Include completed classes and anything you’re taking now."],
    [
      Route,
      "Compare degree routes",
      "See what carries over if you change majors and choose a quarter plan.",
    ],
    [CalendarDays, "Build your schedule", "Compare sections and instructors for your next quarter."],
  ] as const;
  const startRoutes = () => change({ screen: "degree" });
  const add = (
    <button className="primary history-add" onClick={() => openEditor()}>
      <Plus size={20} />
      Add courses
    </button>
  );
  return (
    <div className="my-layout">
      <div>
        {confirmed && (
          <Progress evaluation={evaluation} major={draft.selected?.major || draft.settings?.current} />
        )}
        {!history.length ? (
          <section className="card welcome">
            <div className="book-art" aria-hidden="true" />
            <h2>{confirmed ? "Plan your first courses" : "Start your course history"}</h2>
            <p>
              {confirmed
                ? "Choose your major and goals or add more coursework to your record."
                : "Add the courses you’ve taken or are taking now. You can enter several at once and add grades later."}
            </p>
            {confirmed ? (
              <>
                <button className="primary history-add" onClick={startRoutes}>
                  <GraduationCap />
                  Explore degree routes
                </button>
                <button className="link" onClick={() => openEditor()}>
                  Add courses
                </button>
              </>
            ) : (
              <>
                {add}
                <button
                  className="link no-courses"
                  onClick={() => change({ confirmed: true }, "Empty course history confirmed.")}
                >
                  I haven’t taken any courses yet
                </button>
              </>
            )}
            <p className="muted">Took AP exams in high school? A good score can skip classes like MAT 21A.</p>
            {apButton}
          </section>
        ) : (
          <section className="card history-card">
            <div className="flex-between">
              <h2>
                Course history <span className="count">{history.length}</span>
              </h2>
              <div className="flex">
                {apButton}
                {add}
              </div>
            </div>
            <div className="history-summary">
              <span>
                <b>{evaluation.ledger.ucd}</b> UC Davis units
              </span>
              <span>
                <b>{evaluation.units.in_progress}</b> units in progress
              </span>
            </div>
            <div className="history-table">
              {history.map((h, i) => (
                <div key={h.id || h.course + i} className="history-line">
                  <button className="history-course" onClick={() => openEditor(h.course, i)}>
                    <strong>{h.course}</strong>
                    <small>{catalog.courses[h.course].title}</small>
                  </button>
                  <span
                    className={
                      "tag " +
                      (h.status === "in_progress"
                        ? "blue"
                        : ["I", "W", "NP", "F"].includes(h.grade || "")
                          ? ""
                          : "good")
                    }
                  >
                    {h.status === "in_progress"
                      ? "In progress"
                      : h.grade === "I"
                        ? "Incomplete"
                        : h.grade === "W"
                          ? "Withdrawn"
                          : h.grade === "NP" || h.grade === "F"
                            ? "No credit"
                            : "Completed"}
                  </span>
                  <span>
                    {h.term || "No term"}
                    {h.gradePostedTerm && <small> · Grade posted {h.gradePostedTerm}</small>}
                  </span>
                  <span>{h.units ?? catalog.courses[h.course].units} units</span>
                  <span>{h.grade || "—"}</span>
                  <div className="mini-actions">
                    <button
                      className="icon"
                      aria-label={"Edit " + h.course}
                      onClick={() => openEditor(h.course, i)}
                    >
                      <PencilLine size={16} />
                    </button>
                    <button
                      className="icon"
                      aria-label={"Remove " + h.course}
                      onClick={() => setRemove(i)}
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
            {evaluation.issues
              .filter(
                (i) => i.term === "History" && (i.course || i.message.includes("overlapping credit")),
              )
              .map((i, k) => (
                <p className="notice" key={k}>
                  {i.course && i.course + " · "}
                  {i.message}
                </p>
              ))}
            <Exceptions plan={plan} update={(plan) => change({ plan })} />
          </section>
        )}
        {examRows.length > 0 && (
          <section className="card">
            <div className="flex-between">
              <h2>AP exam credit</h2>
              {apButton}
            </div>
            <CreditTable
              rows={examRows.map((e) => ({ ...e, name: e.name ?? e.label, score: e.score ?? 0 }))}
              source={examRows[0].source}
            />
          </section>
        )}
        {confirmed && !history.length && (
          <div className="card notes-card">
            <Exceptions plan={plan} update={(plan) => change({ plan })} />
          </div>
        )}
        {confirmed && <Eligibility catalog={catalog} draft={draft} change={change} />}
        <p className="privacy">
          <LockKeyhole size={15} />
          Your record is stored on this computer. No campus login required.
        </p>
      </div>
      <aside className="next-side">
        {confirmed && <AcademicRecord catalog={catalog} draft={draft} change={change} />}
        <section className="card next-card">
          <h2>{confirmed ? "Next steps" : "How it works"}</h2>
          {!confirmed &&
            steps.map(([Icon, title, body], i) => (
              <div className="step" key={title}>
                <span className={"step-icon step-" + i}>
                  {confirmed && i === 0 ? <CheckCircle2 /> : <Icon />}
                </span>
                <div>
                  <h3>{title}</h3>
                  <p>{body}</p>
                </div>
              </div>
            ))}
          {confirmed && (
            <button className="primary" onClick={startRoutes}>
              <Route size={18} />
              Explore degree routes
            </button>
          )}
        </section>
        {!confirmed && <AcademicRecord catalog={catalog} draft={draft} change={change} />}
        {!draft.demo && (
          <section className="try-card">
            <Sparkles size={21} />
            <div>
              <h3>Curious how it looks?</h3>
              <p>Explore Jamie’s fictional plan in a separate workspace.</p>
              <button className="link" onClick={demo}>
                Try the demo
              </button>
            </div>
          </section>
        )}
      </aside>
      {remove >= 0 && history[remove] && (
        <Modal
          title={"Remove " + history[remove].course + " · " + (history[remove].term || "undated") + "?"}
          onClose={() => setRemove(-1)}
        >
          <p className="muted">
            This removes the entry from course history. Prerequisite checks and unit totals will update.{" "}
            {history.length === 1 &&
              "Removing your last course confirms an empty history. Your plan will stay in place."}
          </p>
          <div className="actions">
            <button className="secondary" onClick={() => setRemove(-1)}>
              Cancel
            </button>
            <button
              className="primary"
              onClick={() => {
                const history = plan.history.filter((_, i) => i !== remove);
                change({ plan: { ...plan, history }, option: 0, confirmed: true });
                setRemove(-1);
              }}
            >
              Remove course
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}
