"use client";

import { useEffect, useMemo, useId, useRef, useState, type ReactNode } from "react";
import { Plus, Search, X } from "lucide-react";
import { type Catalog, unitsText } from "./model";
import { CourseIndex, rankText } from "./search";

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
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [current, setCurrent] = useState(0);
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const inline = !term;
  const shown = inline || open;
  const available = (code: string) => term && catalog.available[term]?.includes(code);
  const index = useMemo(() => new CourseIndex(catalog.courses), [catalog]);
  const query = text.trim();
  const matches = useMemo(() => {
    if (!shown || !query) return [];
    const skip = new Set(exclude);
    return index.search(query, (code) => !skip.has(code), 40);
  }, [index, query, exclude, shown]);
  function choose(code: string) {
    setOpen(false);
    setText("");
    setCurrent(0);
    document.getElementById(id)?.scrollTo(0, 0);
    if (multiple) input.current?.focus();
    else input.current?.blur();
    onChoose(code);
  }
  function highlight(next: number) {
    const index = Math.min(Math.max(next, 0), matches.length - 1);
    setCurrent(Math.max(index, 0));
    document.getElementById(id + "-" + index)?.scrollIntoView({ block: "nearest" });
  }
  return (
    <div
      className={"picker" + (inline ? " inline-picker" : "")}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
    >
      <div className="search-box">
        <Search size={18} />
        <input
          ref={input}
          type="search"
          role="combobox"
          placeholder={disabled ? "8-course limit reached" : "Search courses…"}
          aria-label="Search courses by code or name"
          disabled={disabled}
          aria-autocomplete="list"
          aria-controls={shown ? id : undefined}
          aria-expanded={shown}
          aria-activedescendant={shown && matches.length ? id + "-" + current : undefined}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            document.getElementById(id)?.scrollTo(0, 0);
            setOpen(true);
            setCurrent(0);
          }}
          onFocus={() => setOpen(true)}
          onClick={() => setOpen(true)}
          onKeyDown={(e) => {
            if (e.key === "Escape" && !inline && open) {
              e.preventDefault();
              setOpen(false);
              input.current?.blur();
            }
            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              e.preventDefault();
              setOpen(true);
              highlight(shown ? current + (e.key === "ArrowDown" ? 1 : -1) : 0);
            }
            if (e.key === "Enter" && shown && matches[current]) {
              e.preventDefault();
              choose(matches[current]);
            }
          }}
        />
      </div>
      {shown && (
        <div className="choices" id={id} role="listbox" aria-label="Courses">
          {!query && (
            <p className="muted">Type a code like VEN 3 or a word from the title, like wine.</p>
          )}
          {!!query && matches.length === 0 && (
            <p className="muted">
              No matches for “{query}”. Try a code like VEN 3 or one word from the title, like wine.
            </p>
          )}
          {matches.map((code, index) => (
            <button
              type="button"
              role="option"
              key={code}
              id={id + "-" + index}
              aria-selected={current === index}
              tabIndex={-1}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => choose(code)}
            >
              <span>
                <b>{code}</b> · {unitsText(catalog.courses[code])}
                {term && !available(code) && <em> · No sections</em>}
                {term && catalog.tba[term]?.includes(code) && <em> · TBA</em>}
                <small>{catalog.courses[code].title}</small>
                {geText(catalog, code) && <small className="ge-areas">{geText(catalog, code)}</small>}
              </span>
              <Plus size={17} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export type Choice = { value: string; label: string; detail?: string };

/** A search box that suggests from a short list (AP exams, majors) as you type. */
export function TypeAhead({
  label,
  placeholder,
  choices,
  onChoose,
  limit = 12,
}: {
  label: string;
  placeholder: string;
  choices: Choice[];
  onChoose: (value: string) => void;
  limit?: number;
}) {
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [current, setCurrent] = useState(0);
  const id = useId();
  const query = text.trim();
  const matches = useMemo(() => {
    if (!query) return choices.slice(0, limit);
    return choices
      .map((choice, i) => ({ choice, i, tier: rankText(query, choice.label) }))
      .filter((m) => m.tier >= 0)
      .sort((a, b) => a.tier - b.tier || a.i - b.i)
      .slice(0, limit)
      .map((m) => m.choice);
  }, [choices, query, limit]);
  const choose = (value: string) => {
    // Close the list so it doesn't cover what the choice added below.
    setText("");
    setCurrent(0);
    setOpen(false);
    onChoose(value);
  };
  return (
    <div
      className="picker"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
    >
      <div className="search-box">
        <Search size={18} />
        <input
          type="search"
          role="combobox"
          aria-label={label}
          placeholder={placeholder}
          aria-autocomplete="list"
          aria-controls={open ? id : undefined}
          aria-expanded={open}
          aria-activedescendant={open && matches.length ? id + "-" + current : undefined}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setOpen(true);
            setCurrent(0);
          }}
          onFocus={() => setOpen(true)}
          onClick={() => setOpen(true)}
          onKeyDown={(e) => {
            if (e.key === "Escape" && open) {
              e.preventDefault();
              setOpen(false);
            }
            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              e.preventDefault();
              setOpen(true);
              const next = current + (e.key === "ArrowDown" ? 1 : -1);
              setCurrent(Math.min(Math.max(next, 0), Math.max(matches.length - 1, 0)));
            }
            if (e.key === "Enter" && open && matches[current]) {
              e.preventDefault();
              choose(matches[current].value);
            }
          }}
        />
      </div>
      {open && (
        <div className="choices" id={id} role="listbox" aria-label={label}>
          {matches.length === 0 && (
            <p className="muted">No matches for “{query}”. Try one word, like calculus.</p>
          )}
          {matches.map((choice, index) => (
            <button
              type="button"
              role="option"
              key={choice.value}
              id={id + "-" + index}
              aria-selected={current === index}
              tabIndex={-1}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => choose(choice.value)}
            >
              <span>
                <b>{choice.label}</b>
                {choice.detail && <small>{choice.detail}</small>}
              </span>
              <Plus size={17} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
