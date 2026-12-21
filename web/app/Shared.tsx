"use client";

import { useEffect, useMemo, useId, useRef, useState, type ReactNode } from "react";
import { Plus, Search, X } from "lucide-react";
import { type Catalog, normalizeSearch } from "./model";

export function Modal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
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
      className="modal"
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
  const index = useMemo(
    () =>
      Object.entries(catalog.courses).map(([code, c]) => ({
        code,
        key: normalizeSearch(code),
        raw: code.toLowerCase().replace(/\s/g, ""),
        title: normalizeSearch(c.title),
        undergrad: c.undergraduate,
      })),
    [catalog],
  );
  const query = normalizeSearch(text);
  const skip = new Set(exclude);
  const matches = shown
    ? index
        .filter(
          ({ code, key, title, raw }) =>
            !skip.has(code) &&
            (key.includes(query) ||
              raw.includes(query) ||
              title.includes(query) ||
              (key + title).includes(query)),
        )
        .map(({ code, key, undergrad, title }) => ({
          code,
          score:
            Number(key === query) * 15 +
            Number(title === query) * 12 +
            Number(key.startsWith(query)) * 6 +
            Number(Boolean(available(code))) * 3 +
            Number(Boolean(undergrad)),
        }))
        .sort((a, b) => b.score - a.score)
        .slice(0, 40)
        .map((item) => item.code)
    : [];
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
          {matches.length === 0 && (
            <p className="muted">No matching courses. Try a different code or title.</p>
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
                <b>{code}</b> · {catalog.courses[code].unitsText || catalog.courses[code].units} units
                {term && !available(code) && <em> · No sections</em>}
                {term && catalog.tba[term]?.includes(code) && <em> · TBA</em>}
                <small>{catalog.courses[code].title}</small>
              </span>
              <Plus size={17} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
