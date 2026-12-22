"use client";

import { useCallback, useEffect, useId, useMemo, useRef, type ReactNode } from "react";
import { X } from "lucide-react";
import { Combobox, type Option } from "./Combobox";
import { type Catalog, unitsText } from "./model";
import { ChoiceIndex, CourseIndex, termOption } from "./search";

/** "GE: Science & Engineering, Social Sciences" for a course, or "". */
export const geText = (catalog: Catalog, code: string) => {
  const areas = catalog.ge?.[code] ?? [];
  return areas.length ? "GE: " + areas.map((a) => catalog.geNames[a] ?? a).join(", ") : "";
};

export function Modal({
  title,
  onClose,
  children,
  wide = false,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const heading = useId();
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      className={wide ? "modal wide" : "modal"}
      ref={ref}
      aria-labelledby={heading}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
    >
      <div className="modal-body">
        <div className="flex-between modal-title">
          <h2 id={heading}>{title}</h2>
          <button className="icon" aria-label="Close dialog" onClick={onClose}>
            <X size={20} />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

/** Course options for the shared type-ahead: code, units, GE areas and title. */
export function courseOption(catalog: Catalog, code: string, term?: string): Option {
  const flags = [];
  if (term && !catalog.available[term]?.includes(code)) flags.push("No sections");
  if (term && catalog.tba[term]?.includes(code)) flags.push("TBA");
  return {
    value: code,
    label: code,
    extra: [unitsText(catalog.courses[code])],
    flags,
    detail: catalog.courses[code].title,
    note: geText(catalog, code) || undefined,
  };
}

export function CoursePicker({
  catalog,
  exclude,
  onChoose,
  term,
  disabled = false,
  multiple = false,
}: {
  catalog: Catalog;
  exclude: string[];
  onChoose: (code: string) => void;
  term?: string;
  disabled?: boolean;
  multiple?: boolean;
}) {
  const index = useMemo(() => new CourseIndex(catalog.courses), [catalog]);
  const search = useCallback(
    (query: string) => {
      if (!query) return [];
      const skip = new Set(exclude);
      return index.search(query, (code) => !skip.has(code), 40).map((c) => courseOption(catalog, c, term));
    },
    [index, exclude, catalog, term],
  );
  return (
    <Combobox
      label="Search courses by code or name"
      placeholder={disabled ? "8-course limit reached" : "Search courses…"}
      disabled={disabled}
      inline={!term}
      multiple={multiple}
      search={search}
      onChoose={onChoose}
      help="Type a code like VEN 3 or a word from the title, like wine."
      hint="Try a code like VEN 3 or one word from the title, like wine."
    />
  );
}

export type Choice = Option;

/** A search box that suggests from a short list (AP exams, majors, professors, quarters) as you type. */
export function TypeAhead({
  label,
  placeholder,
  choices,
  onChoose,
  limit = 12,
  hint,
}: {
  label: string;
  placeholder: string;
  choices: Choice[];
  onChoose: (value: string) => void;
  limit?: number;
  hint?: string;
}) {
  const index = useMemo(() => new ChoiceIndex(choices), [choices]);
  const search = useCallback((query: string) => index.search(query, limit), [index, limit]);
  return <Combobox label={label} placeholder={placeholder} search={search} onChoose={onChoose} hint={hint} />;
}

/** A box that holds one choice (a quarter, an exam) and finds it as you type. */
export function ChoicePicker({
  label,
  value,
  onChange,
  choices,
  empty,
  placeholder,
  hint,
  disabled = false,
}: {
  label: string;
  value: string | null | undefined;
  onChange: (value: string | null) => void;
  choices: Option[];
  /** A first option that clears the choice, like "Unspecified". */
  empty?: string;
  placeholder?: string;
  hint?: string;
  disabled?: boolean;
}) {
  const all = useMemo(
    () => (empty ? [{ value: "", label: empty }, ...choices] : choices),
    [choices, empty],
  );
  const index = useMemo(() => new ChoiceIndex(all), [all]);
  const search = useCallback((q: string) => index.search(q, 60), [index]);
  const shown = all.find((c) => c.value === (value ?? ""));
  return (
    <Combobox
      label={label}
      placeholder={placeholder ?? empty}
      value={value ?? ""}
      display={value ? (shown?.label ?? value) : ""}
      search={search}
      onChoose={(v) => onChange(v || null)}
      hint={hint}
      disabled={disabled}
      icon={null}
    />
  );
}

/** Quarters: "win 27", "w27" or "2027" find Winter 2027. */
export function TermPicker({
  terms,
  ...rest
}: Omit<Parameters<typeof ChoicePicker>[0], "choices" | "hint"> & { terms: string[] }) {
  const choices = useMemo(() => terms.map((t) => termOption(t)), [terms]);
  return <ChoicePicker {...rest} choices={choices} hint="Try a season and year, like winter 27." />;
}
