"use client";

// Add AP exam credit in one short form and see what it's worth before saving.
// A score that isn't on the UC Davis record yet is planned as expected credit
// (backend/credits.py). Awards and limits come from data/credits.v3.json.
import { useEffect, useMemo, useState } from "react";
import { Check, ExternalLink, Trash2 } from "lucide-react";
import { Modal, TypeAhead } from "./Shared";
import { type Exam, type PlannerProps } from "./model";

type Row = {
  name: string;
  score: number;
  units: number;
  status: string;
  detail: string;
  source: string;
  equivalents?: string[];
};
type Preview = { rows: Row[]; units: number; expected: number; covered: string[]; source: string };

const STATUS: Record<string, string> = {
  earned: "Counts",
  expected: "Counts (expected)",
  excluded: "No credit",
  review: "Needs review",
  evidence: "Writing only",
};
// Said once under the table or shown in another column, so not repeated per row.
const REPEATED = [
  /No UC GPA or GE credit\. See the separate college composition check\./,
  /No UC GPA or GE credit\./,
  /Expected credit: planned as if UC Davis has posted it\. Confirm it posts to your record with an advisor\./,
  /Course credit for [^.]+\./,
];
const short = (detail: string) => REPEATED.reduce((text, r) => text.replace(r, ""), detail).trim() || "—";

async function preview(exams: Exam[], major: string | undefined): Promise<Preview> {
  const response = await fetch("/api/exams/preview", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ exams, major: major || null }),
  });
  if (!response.ok) throw new Error("Couldn't check these scores. Try again.");
  return response.json();
}

export function CreditTable({ rows, source }: { rows: Row[]; source: string }) {
  const units = rows.reduce((n, r) => n + r.units, 0);
  const covered = [
    ...new Set(rows.filter((r) => r.units || r.status === "expected").flatMap((r) => r.equivalents ?? [])),
  ];
  return (
    <div className="exam-credit">
      <p>
        <b>{units} units</b> of AP credit
        {covered.length ? <>. You won’t need to take {covered.join(", ")}.</> : "."}
      </p>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Exam</th>
              <th scope="col">Credit</th>
              <th scope="col">Units</th>
              <th scope="col">Counts as</th>
              <th scope="col">GE</th>
              <th scope="col">Notes</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                <td>
                  AP {r.name} · {r.score}
                </td>
                <td>{STATUS[r.status] ?? r.status}</td>
                <td>{r.units}</td>
                <td>{r.equivalents?.join(", ") || "—"}</td>
                <td>None</td>
                <td>{short(r.detail)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted">
        AP credit doesn’t count for GE areas at UC Davis. Scores count once UC Davis posts them to
        your record; until then the plan treats them as expected. Confirm with an advisor.{" "}
        <a href={source} target="_blank" rel="noreferrer">
          UC Davis AP chart <ExternalLink size={14} />
        </a>
      </p>
    </div>
  );
}

export function ExamCredit({ catalog, draft, change, close }: PlannerProps & { close: () => void }) {
  const years = useMemo(() => [...catalog.examYears].sort((a, b) => b - a), [catalog.examYears]);
  const [exams, setExams] = useState<Exam[]>(draft.plan.exams);
  const [result, setResult] = useState<Preview | null>(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const major = draft.settings?.current || draft.selected?.major;
  const ready = exams.filter((x) => x.score >= 1);
  const missing = exams.filter((x) => !(x.score >= 1));
  const key = JSON.stringify(ready);
  useEffect(() => {
    if (!ready.length) {
      setResult(null);
      return;
    }
    const timer = setTimeout(() => {
      preview(ready, major)
        .then((p) => {
          setResult(p);
          setError("");
        })
        .catch((e: Error) => setError(e.message));
    }, 200);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, major]);
  const update = (i: number, patch: Partial<Exam>) =>
    setExams((rows) => rows.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  function save() {
    // Taking a covered class again earns no more units, so the plan drops it.
    const covered = new Set(result?.covered ?? []);
    const quarters = Object.fromEntries(
      Object.entries(draft.plan.quarters).map(([t, codes]) => [t, codes.filter((c) => !covered.has(c))]),
    );
    const n = ready.length;
    change(
      { plan: { ...draft.plan, exams: ready, quarters } },
      n ? `Saved ${n} AP exam${n === 1 ? "" : "s"}.` : "Removed AP exams.",
    );
    setSaved(true);
  }
  if (saved) {
    return (
      <Modal title="AP exam credit saved" onClose={close} wide>
        {result && ready.length ? (
          <CreditTable rows={result.rows} source={result.source} />
        ) : (
          <p>No AP exams on your record.</p>
        )}
        <div className="flex actions">
          <button className="primary" onClick={close}>
            <Check size={17} /> Done
          </button>
        </div>
      </Modal>
    );
  }
  const taken = new Set(exams.map((x) => x.name));
  return (
    <Modal title="Add AP exam credit" onClose={close} wide>
      <p className="muted">Pick each AP exam you took and tap your score. You’ll see what it’s worth before you save.</p>
      <TypeAhead
        label="Search AP exams"
        placeholder="Type an exam, like Calculus AB"
        choices={catalog.examOptions.filter((n) => !taken.has(n)).map((n) => ({ value: n, label: "AP " + n }))}
        onChoose={(name) =>
          setExams((rows) => [...rows, { name, score: 0, year: years[0], posted: false }])
        }
      />
      <div className="exam-rows">
        {exams.map((x, i) => (
          <div className="exam-row" key={x.name + i}>
            <b>AP {x.name}</b>
            <div className="scores" role="radiogroup" aria-label={"AP " + x.name + " score"}>
              {[1, 2, 3, 4, 5].map((s) => (
                <button
                  key={s}
                  type="button"
                  role="radio"
                  aria-checked={x.score === s}
                  className={x.score === s ? "on" : ""}
                  onClick={() => update(i, { score: s })}
                >
                  {s}
                </button>
              ))}
            </div>
            <label>
              <span className="sr-only">Year taken for AP {x.name}</span>
              <select value={x.year} onChange={(e) => update(i, { year: +e.target.value })}>
                {years.map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </label>
            <label className="posted">
              <input
                type="checkbox"
                checked={x.posted}
                onChange={(e) => update(i, { posted: e.target.checked })}
              />
              On my UC Davis record
            </label>
            <button
              className="icon"
              aria-label={"Remove AP " + x.name}
              onClick={() => setExams((rows) => rows.filter((_, j) => j !== i))}
            >
              <Trash2 size={17} />
            </button>
          </div>
        ))}
      </div>
      {error && <p className="notice error">{error}</p>}
      {result && ready.length > 0 && (
        <>
          <h3>What you get</h3>
          <CreditTable rows={result.rows} source={result.source} />
        </>
      )}
      {missing.length > 0 && (
        <p className="muted">Tap a score for {missing.map((x) => "AP " + x.name).join(", ")}.</p>
      )}
      <div className="flex actions">
        <button className="secondary" onClick={close}>
          Cancel
        </button>
        <button
          className="primary"
          disabled={missing.length > 0 || (!exams.length && !draft.plan.exams.length)}
          onClick={save}
        >
          {exams.length || !draft.plan.exams.length
            ? `Save ${ready.length} exam${ready.length === 1 ? "" : "s"}`
            : "Remove all AP exams"}
        </button>
      </div>
    </Modal>
  );
}
