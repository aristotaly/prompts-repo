import {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";
import { createCard } from "@/api/client";
import type { CardColor, CardDetail } from "@/types/library";
import InlineMediaEditor, { type InlineMediaEditorHandle } from "./InlineMediaEditor";
import ColorPicker from "./ColorPicker";
import CategoryPicker from "./CategoryPicker";
import {
  ImageIcon,
  PaletteIcon,
  PinFilledIcon,
  PinIcon,
  StarFilledIcon,
  StarIcon,
  ClipboardImageIcon,
} from "./icons";

export type QuickCaptureRef = {
  /** Expand the inline Keep composer and focus it (used by "n" / "+ New Card"). */
  open: () => void;
};

interface QuickCaptureProps {
  onCreated?: (card: CardDetail) => void;
  onError?: (message: string) => void;
  /** All categories in the library, for the category dropdown. */
  availableCategories?: string[];
}

function splitList(s: string): string[] {
  return s
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);
}

const TINTED_COLORS: CardColor[] = ["coral", "peach", "sand", "mint", "sage", "fog", "storm", "dusk"];

function htmlToText(html: string): string {
  const div = document.createElement("div");
  div.innerHTML = html;
  return (div.textContent ?? "").trim();
}

const QuickCapture = forwardRef<QuickCaptureRef, QuickCaptureProps>(function QuickCapture(
  { onCreated, onError, availableCategories = [] },
  ref
) {
  const [expanded, setExpanded] = useState(false);
  const [title, setTitle] = useState("");
  const [bodyHtml, setBodyHtml] = useState("");
  const [pinned, setPinned] = useState(false);
  const [favorite, setFavorite] = useState(false);
  const [color, setColor] = useState<CardColor>("default");
  const [tags, setTags] = useState("");
  const [categories, setCategories] = useState<string[]>([]);
  const [colorsOpen, setColorsOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editorKey, setEditorKey] = useState(0);
  const rootRef = useRef<HTMLDivElement>(null);
  const titleRef = useRef<HTMLInputElement>(null);
  const bodyHtmlRef = useRef("");
  const editorRef = useRef<InlineMediaEditorHandle | null>(null);
  const collapsedFileRef = useRef<HTMLInputElement>(null);
  const pendingFilesRef = useRef<File[]>([]);
  const savingRef = useRef(false);

  const reset = useCallback(() => {
    setTitle("");
    setBodyHtml("");
    bodyHtmlRef.current = "";
    setPinned(false);
    setFavorite(false);
    setColor("default");
    setTags("");
    setCategories([]);
    setColorsOpen(false);
    setError(null);
    setEditorKey((k) => k + 1);
  }, []);

  // "Random color for new cards" (header ⋮ menu, localStorage pml_random_color).
  const applyInitialColor = useCallback(() => {
    let random = false;
    try {
      random = localStorage.getItem("pml_random_color") === "1";
    } catch {
      random = false;
    }
    if (random) {
      const tinted = TINTED_COLORS;
      setColor(tinted[Math.floor(Math.random() * tinted.length)]);
    } else {
      setColor("default");
    }
  }, []);

  const expand = useCallback(() => {
    setExpanded((wasOpen) => {
      if (!wasOpen) applyInitialColor();
      return true;
    });
  }, [applyInitialColor]);

  useImperativeHandle(ref, () => ({ open: expand }), [expand]);

  useEffect(() => {
    if (!expanded || pendingFilesRef.current.length === 0) return;
    const files = pendingFilesRef.current;
    pendingFilesRef.current = [];
    const t = setTimeout(() => {
      void editorRef.current?.insertFiles(files);
    }, 0);
    return () => clearTimeout(t);
  }, [expanded]);

  useEffect(() => {
    if (expanded) {
      // focus the body like Keep does when opening "Take a note..."
      const t = setTimeout(() => {
        const editor = rootRef.current?.querySelector<HTMLElement>('[contenteditable="true"]');
        (editor ?? titleRef.current)?.focus();
      }, 0);
      return () => clearTimeout(t);
    }
    return undefined;
  }, [expanded]);

  const commit = useCallback(async () => {
    if (savingRef.current) return;
    const html = bodyHtmlRef.current;
    const hasContent =
      title.trim().length > 0 || htmlToText(html).length > 0 || /<img\b/i.test(html);
    if (!hasContent) {
      setExpanded(false);
      reset();
      return;
    }
    savingRef.current = true;
    setSaving(true);
    try {
      const created = await createCard({
        title: title.trim(),
        body_html: html,
        pinned,
        favorite,
        color,
        tags: splitList(tags),
        categories,
      });
      setExpanded(false);
      reset();
      onCreated?.(created);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to create card";
      setError(msg);
      onError?.(msg);
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }, [title, pinned, favorite, color, tags, categories, onCreated, onError, reset]);

  // Click outside / Escape => create (if non-empty) and collapse, like Keep.
  useEffect(() => {
    if (!expanded) return;
    const onPointerDown = (e: MouseEvent) => {
      const root = rootRef.current;
      // The category dropdown menu is portaled to <body>; clicks inside it
      // must not save/collapse the composer.
      if (e.target instanceof Element && e.target.closest("[data-category-menu]")) return;
      if (root && e.target instanceof Node && !root.contains(e.target)) {
        void commit();
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        void commit();
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    rootRef.current?.addEventListener("keydown", onKey);
    const root = rootRef.current;
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      root?.removeEventListener("keydown", onKey);
    };
  }, [expanded, commit]);

  return (
    <div className="keep-composer-wrap">
      <div
        ref={rootRef}
        className={`keep-composer${expanded ? " expanded" : ""}`}
        style={color !== "default" ? { backgroundColor: `var(--tint-${color})` } : undefined}
        data-testid="quick-capture"
      >
        {!expanded ? (
          <div className="keep-composer-collapsed">
            <button
              type="button"
              className="keep-composer-trigger"
              onClick={expand}
              aria-label="Take a note..."
            >
              Take a note...
            </button>
            <input
              ref={collapsedFileRef}
              type="file"
              accept="image/*"
              multiple
              className="hidden-file-input"
              aria-label="Choose image for new note"
              tabIndex={-1}
              onChange={(e) => {
                const files = Array.from(e.target.files ?? []);
                e.target.value = "";
                if (files.length === 0) return;
                pendingFilesRef.current = files;
                if (!expanded) applyInitialColor();
                setExpanded(true);
              }}
            />
            <button
              type="button"
              className="icon-btn"
              onClick={() => collapsedFileRef.current?.click()}
              aria-label="New note with image"
              title="New note with image (paste or drop)"
            >
              <ImageIcon />
            </button>
          </div>
        ) : (
          <>
            <div className="keep-composer-body">
              <div className="keep-title-row">
                <input
                  ref={titleRef}
                  type="text"
                  dir="auto"
                  className="keep-title-input"
                  placeholder="Title"
                  aria-label="New note title"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
                <button
                  type="button"
                  className={`icon-btn keep-pin-btn${pinned ? " active" : ""}`}
                  aria-pressed={pinned}
                  aria-label={pinned ? "Unpin new note" : "Pin new note"}
                  title={pinned ? "Unpin" : "Pin"}
                  onClick={() => setPinned((p) => !p)}
                >
                  {pinned ? <PinFilledIcon size="sm" /> : <PinIcon size="sm" />}
                </button>
              </div>
              <InlineMediaEditor
                ref={editorRef}
                key={editorKey}
                value={bodyHtml}
                placeholder="Take a note..."
                onChange={(html) => {
                  bodyHtmlRef.current = html;
                  setBodyHtml(html);
                }}
              />
              <div className="keep-chips">
                <input
                  type="text"
                  dir="auto"
                  className="keep-chip-input"
                  placeholder="Tags (comma separated)"
                  aria-label="New note tags"
                  value={tags}
                  onChange={(e) => setTags(e.target.value)}
                />
                <CategoryPicker
                  value={categories}
                  options={availableCategories}
                  onChange={setCategories}
                  label="New note categories"
                />
              </div>
            </div>
            {error && (
              <p className="keep-composer-error" role="alert">
                {error}
              </p>
            )}
            <div className="keep-composer-toolbar">
              <button
                type="button"
                className="icon-btn"
                onClick={() =>
                  rootRef.current
                    ?.querySelector<HTMLButtonElement>(".inline-media-editor .insert-image-btn")
                    ?.click()
                }
                aria-label="Add image"
                title="Add image"
              >
                <ImageIcon size="sm" />
              </button>
              <button
                type="button"
                className="icon-btn paste-image-btn"
                onClick={() => void editorRef.current?.pasteFromClipboard()}
                aria-label="Paste image"
                title="Paste image from clipboard"
              >
                <ClipboardImageIcon size="sm" />
              </button>
              <button
                type="button"
                className={`icon-btn${favorite ? " active" : ""}`}
                aria-pressed={favorite}
                aria-label={favorite ? "Unfavorite new note" : "Favorite new note"}
                title="Favorite"
                onClick={() => setFavorite((f) => !f)}
              >
                {favorite ? <StarFilledIcon size="sm" /> : <StarIcon size="sm" />}
              </button>
              <div className="keep-color-pop">
                <button
                  type="button"
                  className={`icon-btn${colorsOpen ? " active" : ""}`}
                  aria-expanded={colorsOpen}
                  aria-label="Note color"
                  title="Change color"
                  onClick={() => setColorsOpen((o) => !o)}
                >
                  <PaletteIcon size="sm" />
                </button>
                {colorsOpen && (
                  <div className="color-popover">
                    <ColorPicker
                      value={color}
                      onChange={(c) => {
                        setColor(c);
                        setColorsOpen(false);
                      }}
                    />
                  </div>
                )}
              </div>
              <span className="keep-toolbar-spacer" />
              <button type="button" className="keep-close-btn" onClick={() => void commit()} disabled={saving}>
                {saving ? "Saving…" : "Close"}
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
});

export default QuickCapture;
