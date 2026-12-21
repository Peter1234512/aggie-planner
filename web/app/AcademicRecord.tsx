"use client";
import { useState } from "react";
import {
  BookOpen as BookIcon,
  Award,
  ChevronRight,
  ClipboardCheck,
  FileCheck2,
  Plus,
  X,
} from "lucide-react";
import { CoursePicker, Modal } from "./Shared";
import { type Exam, type External, type Plan, type Approval, type PlannerProps } from "./model";

export const grades = "A+ A A- B+ B B- C+ C C- D+ D D- F P NP I W".split(" ");
export const terms = Array.from({ length: 83 }, (_, i) => 2026 - i)
  .concat([2027, 2028, 2029, 2030, 2031, 2032])
  .flatMap((y) => ["Fall", "Summer", "Spring", "Winter"].map((s) => s + " " + y));
const quarterOptions = terms.map((t) => <option key={t}>{t}</option>);
const sections = [
  "AP exams",
  "Transfer & other credit",
  "Admission & requirements",
  "Approved exceptions",
];
function Field({
  label,
  checked,
  update,
}: {
  label: string;
  checked: boolean;
  update: (b: boolean) => void;
}) {
  return (
    <label className="tick">
      <input type="checkbox" checked={checked} onChange={(e) => update(e.target.checked)} />
      {label}
    </label>
  );
}
function Remove({ label, remove }: { label: string; remove: () => void }) {
  return (
    <button type="button" className="icon" aria-label={"Remove " + label} onClick={remove}>
      <X size={16} />
    </button>
  );
}
type RecordProps = Pick<PlannerProps, "catalog" | "draft" | "change">;
function RecordDialog({
  tab,
  close,
  catalog,
  draft,
  change,
}: RecordProps & { tab: number; close: () => void }) {
  const [p, set] = useState(draft.plan);
  function patch(q: Partial<Plan>) {
    set({ ...p, ...q });
  }
  const { exams, external, approvals } = p;
  const updateExam = (i: number, q: Partial<Exam>) =>
    patch({ exams: exams.map((x, j) => (j === i ? { ...x, ...q } : x)) });
  const updateExternal = (i: number, q: Partial<External>) =>
    patch({ external: external.map((x, j) => (j === i ? { ...x, ...q } : x)) });
  const updateApproval = (i: number, q: Partial<Approval>) =>
    patch({ approvals: approvals.map((x, j) => (j === i ? { ...x, ...q } : x)) });
  const evidence = exams.length + external.length > 0;
  const invalid =
    (!draft.confirmed && !evidence) ||
    approvals.some((a) => !a.course || !a.note.trim()) ||
    external.some((x) => !x.label.trim() || (x.approved && !x.course) || x.units < 0 || x.units > 300) ||
    exams.some((x) => !x.name);
  function courseField(course: string | null, choose: (c: string) => void, required = false) {
    return course ? (
      <div className="flex-between">
        <b>
          {course} · {catalog.courses[course].title}
        </b>
        <Remove label={course} remove={() => choose("")} />
      </div>
    ) : (
      <div>
        <p>{required ? "Course you have permission to enter" : "UC Davis equivalent, if any"}</p>
        <CoursePicker catalog={catalog} exclude={[]} onChoose={choose} />
      </div>
    );
  }
  return (
    <Modal title={sections[tab]} onClose={close}>
      <div className="record-form credit-editor">
        {tab === 0 && (
          <>
            <p>
              Use the year you took the exam. Only posted UC Davis credit enters the tally. The chart
              covers {Math.min(...catalog.examYears)}–{Math.max(...catalog.examYears)}. Other years need
              review.
            </p>
            {exams.map((x, i) => (
              <section key={i} className="entry">
                <div className="flex-between">
                  <b>Exam {i + 1}</b>
                  <Remove
                    label={"exam " + (i + 1)}
                    remove={() => patch({ exams: exams.filter((_, j) => j !== i) })}
                  />
                </div>
                <label>
                  AP exam
                  <select value={x.name} onChange={(e) => updateExam(i, { name: e.target.value })}>
                    <option value="">Choose an exam</option>
                    {catalog.examOptions.map((n) => (
                      <option key={n}>{n}</option>
                    ))}
                  </select>
                </label>
                <div className="entry-defaults">
                  <label>
                    Score
                    <select value={x.score} onChange={(e) => updateExam(i, { score: +e.target.value })}>
                      {[1, 2, 3, 4, 5].map((g) => (
                        <option key={g}>{g}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Exam year
                    <select value={x.year} onChange={(e) => updateExam(i, { year: +e.target.value })}>
                      {Array.from({ length: 77 }, (_, i) => 2026 - i).map((y) => (
                        <option key={y}>{y}</option>
                      ))}
                    </select>
                  </label>
                </div>
                <Field
                  label="UC Davis has posted this exam credit"
                  checked={x.posted}
                  update={(posted) => updateExam(i, { posted })}
                />
              </section>
            ))}
            <button
              className="secondary"
              disabled={exams.length >= 80}
              onClick={() =>
                patch({
                  exams: [
                    ...exams,
                    { name: "", year: Math.max(...catalog.examYears), score: 3, posted: false },
                  ],
                })
              }
            >
              <Plus size={16} /> Add AP exam
            </button>
          </>
        )}
        {tab === 1 && (
          <>
            <p>
              Enter each non-UC course or award once, using the quarter units UC Davis accepted. Enter an
              equivalent only from an official articulation or credit decision.
            </p>
            {external.map((x, i) => (
              <section className="entry" key={i}>
                <div className="flex-between">
                  <b>Credit {i + 1}</b>
                  <Remove
                    label={"credit " + (i + 1)}
                    remove={() => patch({ external: external.filter((_, j) => j !== i) })}
                  />
                </div>
                <div className="entry-defaults">
                  <label>
                    Credit type
                    <select
                      value={x.kind}
                      onChange={(e) =>
                        updateExternal(i, { kind: e.target.value as External["kind"], grade: null })
                      }
                    >
                      <option value="transfer">Non-UC transfer</option>
                      <option value="dual">Dual enrollment</option>
                      <option value="ib">IB exam</option>
                      <option value="other">Other award</option>
                    </select>
                  </label>
                  <label>
                    Quarter units
                    <input
                      type="number"
                      step="any"
                      min="0"
                      max="300"
                      value={x.units || ""}
                      onChange={(e) => updateExternal(i, { units: +e.target.value })}
                    />
                  </label>
                </div>
                <label>
                  School and course or award
                  <input
                    maxLength={160}
                    value={x.label}
                    placeholder="College name · MATH 1A"
                    onChange={(e) => updateExternal(i, { label: e.target.value })}
                  />
                </label>
                <div className="entry-defaults">
                  <label>
                    Credit term
                    <select
                      value={x.term || ""}
                      onChange={(e) => updateExternal(i, { term: e.target.value || null })}
                    >
                      <option value="">Unknown</option>
                      {quarterOptions}
                    </select>
                  </label>
                  {x.kind !== "ib" && (
                    <label>
                      Transcript grade
                      <select
                        value={x.grade || ""}
                        onChange={(e) => updateExternal(i, { grade: e.target.value || null })}
                      >
                        <option value="">No grade</option>
                        {grades.map((g) => (
                          <option key={g}>{g}</option>
                        ))}
                      </select>
                    </label>
                  )}
                </div>
                <Field
                  label="UC Davis has posted this credit"
                  checked={x.posted}
                  update={(posted) => updateExternal(i, { posted })}
                />
                {courseField(x.course, (c) => updateExternal(i, { course: c || null, approved: false }))}
                {x.course && (
                  <Field
                    label="UC Davis approved this exact equivalency"
                    checked={x.approved}
                    update={(approved) => updateExternal(i, { approved })}
                  />
                )}
              </section>
            ))}
            <button
              className="secondary"
              disabled={external.length >= 300}
              onClick={() =>
                patch({
                  external: [
                    ...external,
                    {
                      kind: "transfer",
                      label: "",
                      units: 0,
                      posted: false,
                      course: null,
                      approved: false,
                      term: null,
                      grade: null,
                    },
                  ],
                })
              }
            >
              <Plus size={16} /> Add credit
            </button>
          </>
        )}
        {tab === 2 && (
          <>
            <p>
              Use the pathway and certifications on your student record. Leave unconfirmed items
              unchecked. No term or standing is inferred from your grades.
            </p>
            <div className="entry-defaults">
              <label>
                Admission pathway
                <select
                  value={p.pathway}
                  onChange={(e) =>
                    patch({
                      pathway: e.target.value as Plan["pathway"],
                      certification: "none",
                      certificationPosted: false,
                      certificationLote: false,
                    })
                  }
                >
                  <option value="first_year">First-year entry</option>
                  <option value="transfer">Transfer</option>
                </select>
              </label>
              <label>
                Admission quarter
                <select
                  value={p.admissionTerm || ""}
                  onChange={(e) => patch({ admissionTerm: e.target.value || null })}
                >
                  <option value="">Unknown</option>
                  {quarterOptions}
                </select>
              </label>
            </div>
            {(p.pathway === "transfer" || external.some((x) => x.kind === "dual")) && (
              <>
                <label>
                  General education certification
                  <select
                    value={p.certification}
                    onChange={(e) =>
                      patch({
                        certification: e.target.value as Plan["certification"],
                        certificationPosted: false,
                        certificationLote: false,
                      })
                    }
                  >
                    <option value="none">None</option>
                    <option value="igetc">IGETC</option>
                    <option value="cal_getc">Cal-GETC</option>
                    <option value="partial">Partial certification</option>
                  </select>
                </label>
                {p.certification === "cal_getc" && p.certificationPosted && (
                  <Field
                    label="Language Other Than English certification is posted"
                    checked={p.certificationLote}
                    update={(certificationLote) => patch({ certificationLote })}
                  />
                )}
                {p.certification !== "none" && (
                  <Field
                    label="UC Davis has posted this certification"
                    checked={p.certificationPosted}
                    update={(certificationPosted) => patch({ certificationPosted })}
                  />
                )}
              </>
            )}
            <label>
              Entry Level Writing Requirement satisfied
              <select
                value={p.elwrTerm || ""}
                onChange={(e) => patch({ elwrTerm: e.target.value || null })}
              >
                <option value="">Unknown or outstanding</option>
                <option value="prior">Before enrollment</option>
                {quarterOptions}
              </select>
            </label>
            <label>
              Academic standing
              <select
                value={p.standing}
                onChange={(e) => patch({ standing: e.target.value as Plan["standing"] })}
              >
                <option value="unknown">Unknown</option>
                <option value="good">Good standing</option>
                <option value="notice">Academic notice</option>
              </select>
            </label>
            <Field
              label="American History and Institutions satisfied"
              checked={p.ahiSatisfied}
              update={(ahiSatisfied) => patch({ ahiSatisfied })}
            />
            <Field
              label="Completed required change-of-major advising"
              checked={p.advising}
              update={(advising) => patch({ advising })}
            />
          </>
        )}
        {tab === 3 && (
          <>
            <p>
              Record written permission for the course you want to enter. A prerequisite waiver covers
              all its prerequisite conditions. Registration permission alone cannot waive a prerequisite.
              Neither awards units.
            </p>
            {approvals.map((a, i) => (
              <section className="entry" key={i}>
                <div className="flex-between">
                  <b>Approval {i + 1}</b>
                  <Remove
                    label={"approval " + (i + 1)}
                    remove={() => patch({ approvals: approvals.filter((_, j) => j !== i) })}
                  />
                </div>
                {courseField(a.course, (course) => updateApproval(i, { course }), true)}
                <label>
                  Permission granted
                  <select
                    value={a.kind}
                    onChange={(e) => updateApproval(i, { kind: e.target.value as Approval["kind"] })}
                  >
                    <option value="placement">Placement and prior preparation</option>
                    <option value="equivalency">Full prerequisite waiver</option>
                    <option value="restriction">Enrollment restriction or repeat permission</option>
                  </select>
                </label>
                <label>
                  Valid quarter
                  <select
                    value={a.term || ""}
                    onChange={(e) => updateApproval(i, { term: e.target.value || null })}
                  >
                    <option value="">All quarters</option>
                    {catalog.terms.map((t) => (
                      <option key={t}>{t}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Approving office and decision
                  <input
                    maxLength={300}
                    value={a.note}
                    onChange={(e) => updateApproval(i, { note: e.target.value })}
                  />
                </label>
              </section>
            ))}
            <button
              className="secondary"
              disabled={approvals.length >= 100}
              onClick={() =>
                patch({
                  approvals: [...approvals, { kind: "placement", course: "", term: null, note: "" }],
                })
              }
            >
              <Plus size={16} /> Add approval
            </button>
          </>
        )}
        <div className="actions">
          <button className="secondary" onClick={close}>
            Cancel
          </button>
          <button
            className="primary"
            disabled={invalid}
            onClick={() => {
              change({ plan: p, confirmed: true, option: 0 }, "Academic record updated.");
              close();
            }}
          >
            Save record
          </button>
        </div>
      </div>
    </Modal>
  );
}
export default function AcademicRecord(props: RecordProps) {
  const [tab, open] = useState(-1);
  const { draft } = props,
    { plan: p } = draft;
  const details = [
    p.exams.length + " recorded",
    p.external.length + " recorded",
    p.pathway === "transfer"
      ? "Transfer · " + p.certification.replace("_", "-").toUpperCase()
      : "First-year entry · " + (p.admissionTerm || "Verify pathway"),
    p.approvals.length + " recorded",
  ];
  return (
    <section className="card next-card credit-links">
      <h2>{draft.confirmed ? "Academic record" : "Have prior credit?"}</h2>
      {[Award, BookIcon, ClipboardCheck, FileCheck2].map(
        (Icon, i) =>
          (draft.confirmed || i < 2) && (
            <button key={i} onClick={() => open(i)}>
              <Icon size={19} />
              <span>
                {sections[i]}
                <small>{details[i]}</small>
              </span>
              <ChevronRight size={17} />
            </button>
          ),
      )}
      {tab >= 0 && <RecordDialog {...props} tab={tab} close={() => open(-1)} />}
    </section>
  );
}
