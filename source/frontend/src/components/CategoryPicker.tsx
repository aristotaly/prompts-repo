import {
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { createPortal } from "react-dom";

/**
 * Categories created with the "+" button that are not (yet) attached to any
 * saved card. The backend only stores a category once a card is saved with it
 * (categories are created on card save and pruned when unused), so we remember
 * freshly created names in localStorage to keep them in every dropdown.
 */
const STORAGE_KEY = "pml_created_categories";
const CHANGE_EVENT = "pml:created-categories";

function readCreated(): string[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const arr = raw ? JSON.parse(raw) : [];
    return Array.isArray(arr) ? arr.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return [];
  }
}

const EMPTY: string[] = [];
let createdCache: string[] | null = null;

function getCreatedSnapshot(): string[] {
  const fresh = readCreated();
  if (createdCache === null || JSON.stringify(fresh) !== JSON.stringify(createdCache)) {
    createdCache = fresh;
  }
  return createdCache;
}

function rememberCreated(name: string): void {
  const cur = getCreatedSnapshot();
  if (cur.some((c) => c.toLowerCase() === name.toLowerCase())) return;
  createdCache = [...cur, name];
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(createdCache));
  } catch {
    // localStorage unavailable: keep in memory
  }
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

function subscribeCreated(cb: () => void): () => void {
  const onStorage = () => {
    createdCache = readCreated();
    cb();
  };
  window.addEventListener(CHANGE_EVENT, cb);
  window.addEventListener("storage", onStorage);
  return () => {
    window.removeEventListener(CHANGE_EVENT, cb);
    window.removeEventListener("storage", onStorage);
  };
}

function sameName(a: string, b: string): boolean {
  return a.trim().toLowerCase() === b.trim().toLowerCase();
}

function mergeNames(...lists: string[][]): string[] {
  const out: string[] = [];
  for (const list of lists) {
    for (const raw of list) {
      const n = (raw ?? "").trim();
      if (!n) continue;
      if (!out.some((x) => sameName(x, n))) out.push(n);
    }
  }
  return out.sort((a, b) => a.localeCompare(b, undefined, { sensitivity: "base" }));
}

export interface CategoryPickerProps {
  /** Categories currently on the card. */
  value: string[];
  /** All categories known in the library (e.g. from /api/facets). */
  options: string[];
  onChange: (next: string[]) => void;
  /** Accessible name prefix, e.g. "Categories" or "New note categories". */
  label?: string;
}

type MenuPos = { left: number; top: number; width: number; maxHeight: number; up: boolean };

export default function CategoryPicker({
  value,
  options,
  onChange,
  label = "Categories",
}: CategoryPickerProps) {
  const created = useSyncExternalStore(subscribeCreated, getCreatedSnapshot, () => EMPTY);
  const [open, setOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [draftName, setDraftName] = useState("");
  const [pos, setPos] = useState<MenuPos | null>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const listId = useId();

  const all = mergeNames(options, created, value);
  const selected = value;

  const isSelected = (name: string) => selected.some((s) => sameName(s, name));

  const toggle = (name: string) => {
    if (isSelected(name)) onChange(selected.filter((s) => !sameName(s, name)));
    else onChange([...selected, name]);
  };

  const remove = (name: string) => onChange(selected.filter((s) => !sameName(s, name)));

  const close = useCallback((refocus = false) => {
    setOpen(false);
    setCreating(false);
    setDraftName("");
    if (refocus) triggerRef.current?.focus();
  }, []);

  const place = useCallback(() => {
    const btn = triggerRef.current;
    if (!btn) return;
    const r = btn.getBoundingClientRect();
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const margin = 8;
    const width = Math.min(Math.max(r.width, 260), vw - margin * 2);
    let left = r.left;
    if (left + width > vw - margin) left = vw - margin - width;
    if (left < margin) left = margin;
    const spaceBelow = vh - r.bottom - margin;
    const spaceAbove = r.top - margin;
    const desired = 320;
    const up = spaceBelow < Math.min(desired, 220) && spaceAbove > spaceBelow;
    const maxHeight = Math.max(160, Math.min(desired, up ? spaceAbove : spaceBelow));
    const top = up ? r.top - 4 : r.bottom + 4;
    setPos({ left, top, width, maxHeight, up });
  }, []);

  useLayoutEffect(() => {
    if (!open) return;
    place();
    const onMove = () => place();
    window.addEventListener("resize", onMove);
    window.addEventListener("scroll", onMove, true);
    window.visualViewport?.addEventListener("resize", onMove);
    return () => {
      window.removeEventListener("resize", onMove);
      window.removeEventListener("scroll", onMove, true);
      window.visualViewport?.removeEventListener("resize", onMove);
    };
  }, [open, place, creating, all.length]);

  // Close on outside pointer / Escape. Capture phase so the composer's
  // Escape-to-save and the detail sheet's Escape-to-close only run after the
  // dropdown itself has been closed.
  useEffect(() => {
    if (!open) return;
    const onPointer = (e: Event) => {
      const t = e.target;
      if (!(t instanceof Node)) return;
      if (rootRef.current?.contains(t) || menuRef.current?.contains(t)) return;
      close();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        close(true);
      }
    };
    document.addEventListener("pointerdown", onPointer, true);
    document.addEventListener("mousedown", onPointer, true);
    document.addEventListener("touchstart", onPointer, true);
    window.addEventListener("keydown", onKey, true);
    return () => {
      document.removeEventListener("pointerdown", onPointer, true);
      document.removeEventListener("mousedown", onPointer, true);
      document.removeEventListener("touchstart", onPointer, true);
      window.removeEventListener("keydown", onKey, true);
    };
  }, [open, close]);

  useEffect(() => {
    if (creating) {
      const t = setTimeout(() => inputRef.current?.focus(), 0);
      return () => clearTimeout(t);
    }
    return undefined;
  }, [creating]);

  const submitNew = () => {
    // The backend stores category names lower-cased (_normalize_names), so
    // normalize here to avoid the pill changing case after the card saves.
    const name = draftName.trim().toLowerCase();
    if (!name) return;
    const existing = all.find((c) => sameName(c, name));
    const finalName = existing ?? name;
    if (!existing) rememberCreated(finalName);
    if (!isSelected(finalName)) onChange([...selected, finalName]);
    setCreating(false);
    setDraftName("");
  };

  const menu =
    open && pos
      ? createPortal(
          <div
            ref={menuRef}
            className={`cat-picker-menu${pos.up ? " up" : ""}`}
            data-category-menu="true"
            style={{
              left: pos.left,
              width: pos.width,
              maxHeight: pos.maxHeight,
              ...(pos.up ? { bottom: window.innerHeight - pos.top } : { top: pos.top }),
            }}
            onMouseDown={(e) => e.stopPropagation()}
          >
            <div className="cat-picker-menu-title">Categories</div>
            <div className="cat-picker-list" role="listbox" aria-multiselectable="true" aria-label={label} id={listId}>
              {all.length === 0 && !creating && (
                <div className="cat-picker-empty" data-testid="category-empty">
                  No categories yet
                </div>
              )}
              {all.map((name) => {
                const on = isSelected(name);
                return (
                  <button
                    key={name}
                    type="button"
                    role="option"
                    aria-selected={on}
                    className={`cat-picker-option${on ? " selected" : ""}`}
                    onClick={() => toggle(name)}
                  >
                    <span className="cat-picker-check" aria-hidden="true">
                      {on ? "✓" : ""}
                    </span>
                    <span className="cat-picker-name" dir="auto">
                      {name}
                    </span>
                  </button>
                );
              })}
            </div>
            <div className="cat-picker-create">
              {!creating ? (
                <button
                  type="button"
                  className="cat-picker-create-btn"
                  onClick={() => setCreating(true)}
                >
                  <span className="cat-picker-plus" aria-hidden="true">
                    +
                  </span>
                  <span>Create new category</span>
                </button>
              ) : (
                <div className="cat-picker-create-form">
                  <input
                    ref={inputRef}
                    type="text"
                    dir="auto"
                    className="cat-picker-create-input"
                    placeholder="New category name"
                    aria-label="New category name"
                    value={draftName}
                    onChange={(e) => setDraftName(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        e.stopPropagation();
                        submitNew();
                      }
                    }}
                  />
                  <button
                    type="button"
                    className="cat-picker-add-btn"
                    onClick={submitNew}
                    disabled={!draftName.trim()}
                  >
                    Add
                  </button>
                </div>
              )}
            </div>
          </div>,
          document.body
        )
      : null;

  return (
    <div className="cat-picker" ref={rootRef} data-testid="category-picker">
      <div className="cat-picker-row">
        {selected.map((name) => (
          <span key={name} className="cat-picker-pill">
            <span className="cat-picker-pill-name" dir="auto">
              {name}
            </span>
            <button
              type="button"
              className="cat-picker-pill-remove"
              aria-label={`Remove category ${name}`}
              title="Remove"
              onClick={() => remove(name)}
            >
              ×
            </button>
          </span>
        ))}
        <button
          ref={triggerRef}
          type="button"
          className={`cat-picker-trigger${open ? " open" : ""}`}
          aria-haspopup="listbox"
          aria-expanded={open}
          aria-controls={open ? listId : undefined}
          aria-label={label}
          onClick={() => (open ? close() : setOpen(true))}
        >
          <span>{selected.length === 0 ? "Add category" : "Categories"}</span>
          <span className="cat-picker-caret" aria-hidden="true">
            ▾
          </span>
        </button>
      </div>
      {menu}
    </div>
  );
}
