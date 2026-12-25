import React, {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";
import { deleteCard, retryOcr, updateCard } from "@/api/client";
import type {
  CardColor,
  CardDetail,
  CardLink,
  CardSummary,
  CardType,
  CardUpdate,
  MediaItem,
} from "@/types/library";
import InlineMediaEditor, { type InlineMediaEditorHandle } from "./InlineMediaEditor";
import { copyText } from "@/utils/clipboard";
import ColorPicker from "./ColorPicker";
import CategoryPicker from "./CategoryPicker";
import LinkPanel from "./LinkPanel";
import {
  ArchiveIcon,
  CopyIcon,
  ImageIcon,
  PaletteIcon,
  PinFilledIcon,
  PinIcon,
  StarFilledIcon,
  StarIcon,
  TrashIcon,
  ClipboardImageIcon,
} from "./icons";

export type SplitDetailDialogRef = {
  flushSave: () => Promise<void>;
};

export type SplitDetailDialogProps = {
  card: CardSummary | CardDetail | null;
  /** Current prop name. */
  open?: boolean;
  /** Legacy alias accepted for compatibility with older callers/tests. */
  isOpen?: boolean;
  onClose: () => void;
  onCardUpdated?: (card: CardDetail) => void;
  onDeleted?: (cardId: string) => void;
  onSave?: unknown;
  onDelete?: unknown;
  onNewCard?: unknown;
  /** All categories in the library, for the category dropdown. */
  availableCategories?: string[];
};

type Draft = {
  title: string;
  body_html: string;
  card_type: string;
  color: string;
  categories: string[];
  tagsText: string;
  pinned: boolean;
  favorite: boolean;
  archived: boolean;
  model: string | null;
  seed: string | null;
  negative_prompt: string | null;
  media: MediaItem[];
  links: CardLink[];
};

export const SplitDetailDialog = forwardRef<
  SplitDetailDialogRef,
  SplitDetailDialogProps
>(function SplitDetailDialog({ card, open, isOpen, onClose, onCardUpdated, onDeleted, availableCategories = [] }, ref) {
  const isDialogOpen = open ?? isOpen ?? false;
  const [draft, setDraft] = useState<Draft | null>(null);
  const [status, setStatus] = useState<"idle" | "saving" | "saved" | "failed">("idle");
  const [statusMessage, setStatusMessage] = useState("");
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false);
  const saveTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const flushRef = useRef<( () => void) | null>(null);

  const clearStatus = useCallback(() => {
    setStatus("idle");
    setStatusMessage("");
  }, []);

  useEffect(() => {
    if (!card) {
      setDraft(null);
      return;
    }
    const detail = "media" in card ? card : card as CardDetail;
    setDraft({
      title: detail.title,
      body_html: detail.body_html,
      card_type: detail.card_type,
      color: detail.color,
      categories: [...(detail.categories ?? [])],
      tagsText: (detail.tags ?? []).join(", "),
      pinned: !!detail.pinned,
      favorite: !!detail.favorite,
      archived: !!detail.archived,
      model: detail.model ?? null,
      seed: detail.seed ?? null,
      negative_prompt: detail.negative_prompt ?? null,
      media: detail.media ?? [],
      links: detail.links ?? [],
    });
    clearStatus();
  }, [card, clearStatus]);


  // Latest draft + the set of fields edited since the last successful save, so
  // saves send only the changed fields and never read a stale closure.
  const draftRef = useRef<Draft | null>(null);
  const dirtyRef = useRef<Set<keyof Draft>>(new Set());
  const cardIdRef = useRef<string | null>(null);
  const onCardUpdatedRef = useRef(onCardUpdated);
  onCardUpdatedRef.current = onCardUpdated;

  useEffect(() => {
    draftRef.current = draft;
    if (card?.id !== cardIdRef.current) {
      cardIdRef.current = card?.id ?? null;
      dirtyRef.current = new Set();
    }
  }, [draft, card]);

  const updateDraft = useCallback((updater: (prev: Draft) => Draft) => {
    setDraft((prev) => {
      if (!prev) return prev;
      const next = updater(prev);
      draftRef.current = next;
      return next;
    });
  }, []);

  const setField = useCallback(
    (key: keyof Draft, value: Draft[keyof Draft]) => {
      dirtyRef.current.add(key);
      updateDraft((prev) => ({ ...prev, [key]: value }));
    },
    [updateDraft]
  );

  const buildPatch = (d: Draft, dirty: Set<keyof Draft>): CardUpdate => {
    const patch: CardUpdate = {};
    const splitList = (s: string) =>
      s
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean);
    if (dirty.has("title")) patch.title = d.title;
    if (dirty.has("body_html")) patch.body_html = d.body_html;
    if (dirty.has("card_type")) patch.card_type = d.card_type as CardType;
    if (dirty.has("color")) patch.color = d.color as CardColor;
    if (dirty.has("categories")) patch.categories = [...d.categories];
    if (dirty.has("tagsText")) patch.tags = splitList(d.tagsText);
    if (dirty.has("pinned")) patch.pinned = d.pinned;
    if (dirty.has("favorite")) patch.favorite = d.favorite;
    if (dirty.has("archived")) patch.archived = d.archived;
    if (dirty.has("model")) patch.model = d.model === "" ? null : d.model;
    if (dirty.has("seed")) patch.seed = d.seed === "" ? null : d.seed;
    if (dirty.has("negative_prompt"))
      patch.negative_prompt = d.negative_prompt === "" ? null : d.negative_prompt;
    return patch;
  };

  const saveNow = useCallback(async (): Promise<void> => {
    const d = draftRef.current;
    const id = cardIdRef.current;
    if (!d || !id) return;
    const dirty = dirtyRef.current;
    if (dirty.size === 0) return;
    const patch = buildPatch(d, dirty);
    dirtyRef.current = new Set();
    setStatus("saving");
    setStatusMessage("Saving…");
    try {
      const updated = await updateCard(id, patch);
      if (updated && cardIdRef.current === id) {
        updateDraft((prev) => ({
          ...prev,
          media: updated.media ?? prev.media,
          links: updated.links ?? prev.links,
        }));
        onCardUpdatedRef.current?.(updated);
      }
      setStatus("saved");
      setStatusMessage("Saved");
    } catch (err: unknown) {
      // keep fields dirty so a later flush retries them
      for (const k of dirty) dirtyRef.current.add(k);
      setStatus("failed");
      setStatusMessage(err instanceof Error ? err.message : "Save failed");
    }
  }, [updateDraft]);

  const debouncedSave = useCallback(() => {
    if (saveTimeoutRef.current) clearTimeout(saveTimeoutRef.current);
    setStatus("saving");
    setStatusMessage("Saving…");
    saveTimeoutRef.current = setTimeout(() => {
      saveTimeoutRef.current = null;
      void saveNow();
    }, 500);
  }, [saveNow]);

  const flushSave = useCallback(async (): Promise<void> => {
    if (saveTimeoutRef.current) {
      clearTimeout(saveTimeoutRef.current);
      saveTimeoutRef.current = null;
    }
    await saveNow();
  }, [saveNow]);

  useImperativeHandle(ref, () => ({ flushSave }), [flushSave]);

  const handleClose = useCallback(() => {
    if (saveTimeoutRef.current) {
      clearTimeout(saveTimeoutRef.current);
      saveTimeoutRef.current = null;
    }
    onClose();
  }, [onClose]);

  const [colorsOpen, setColorsOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const copiedTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => {
    if (copiedTimer.current) clearTimeout(copiedTimer.current);
  }, []);

  const editorRef = useRef<InlineMediaEditorHandle | null>(null);

  const handleCopyPrompt = useCallback(() => {
    const d = draftRef.current;
    if (!d) return;
    const tmp = document.createElement("div");
    tmp.innerHTML = d.body_html || "";
    const text = (tmp.textContent ?? "").trim() || d.title || "";
    const done = () => {
      setCopied(true);
      if (copiedTimer.current) clearTimeout(copiedTimer.current);
      copiedTimer.current = setTimeout(() => setCopied(false), 1500);
    };
    void copyText(text).then((ok) => {
      if (ok) done();
      else setStatusMessage("Copy failed");
    });
  }, []);

  const saveAndClose = useCallback(() => {
    void flushSave();
    handleClose();
  }, [flushSave, handleClose]);

  const handleKeyDown = useCallback(
    (e: KeyboardEvent | React.KeyboardEvent) => {
      if (e.key === "Escape") {
        if (deleteConfirmOpen) {
          setDeleteConfirmOpen(false);
          return;
        }
        void flushSave();
        handleClose();
        return;
      }
      if ((e.key === "s" || e.key === "S") && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        void flushSave();
      }
    },
    [flushSave, handleClose, deleteConfirmOpen]
  );

  // Listen on document so Escape / Ctrl+S work while focus is inside any field.
  useEffect(() => {
    if (!isDialogOpen) return;
    const listener = (e: KeyboardEvent) => handleKeyDown(e);
    document.addEventListener("keydown", listener);
    return () => document.removeEventListener("keydown", listener);
  }, [isDialogOpen, handleKeyDown]);

  const handleMediaUploaded = useCallback(
    (media: MediaItem) => {
      updateDraft((prev) =>
        prev.media.some((m) => m.id === media.id) ? prev : { ...prev, media: [...prev.media, media] }
      );
    },
    [updateDraft]
  );

  const handleRetryOcr = async (media: MediaItem) => {
    try {
      const updatedMedia = await retryOcr(media.id);
      setDraft((prev) =>
        prev
          ? {
              ...prev,
              media: prev.media.map((m) =>
                m.id === media.id ? { ...m, ...updatedMedia } : m
              ),
            }
          : null
      );
    } catch (err: any) {
      console.error("Retry OCR failed", err);
      setStatusMessage("OCR retry failed");
    }
  };

  const handleDeleteConfirm = async () => {
    if (!card) return;
    try {
      await deleteCard(card.id);
      setDeleteConfirmOpen(false);
      onDeleted?.(card.id);
      onClose();
    } catch (err: any) {
      console.error("Delete failed", err);
      setStatusMessage("Delete failed");
    }
  };

  const hasMetadata = Boolean(draft?.model || draft?.seed || draft?.negative_prompt);
  const showMetadata = hasMetadata;

  if (!isDialogOpen || !draft) return null;

  const edited = card && "updated_at" in card && card.updated_at ? new Date(card.updated_at) : null;
  const editedLabel =
    edited && !Number.isNaN(edited.getTime())
      ? `Edited ${edited.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}`
      : "";
  const tint = `var(--tint-${draft.color || "default"})`;

  return (
    <>
      <div
        className="split-detail-backdrop"
        onClick={saveAndClose}
        onKeyDown={handleKeyDown}
        role="dialog"
        aria-modal="true"
        aria-label="Card details"
      >
        <div
          className={`split-detail-panel keep-detail color-${draft.color || "default"}`}
          style={{ backgroundColor: tint }}
          onClick={(e) => e.stopPropagation()}
          onKeyDown={handleKeyDown}
        >
          <div className="split-detail-header">
            <label htmlFor="detail-title" className="visually-hidden">
              Title
            </label>
            <input
              id="detail-title"
              type="text"
              dir="auto"
              className="keep-detail-title"
              placeholder="Title"
              value={draft.title}
              onChange={(e) => { setField("title", e.target.value); debouncedSave(); }}
            />
            <div className="save-status" aria-live="polite">
              {status === "saving" && <span className="saving">Saving…</span>}
              {status === "saved" && <span className="saved">Saved</span>}
              {status === "failed" && <span className="failed">{statusMessage || "Save failed"}</span>}
            </div>
            <button
              type="button"
              className={`icon-btn${draft.pinned ? " active" : ""}`}
              aria-pressed={draft.pinned}
              aria-label={draft.pinned ? "Unpin" : "Pin"}
              title={draft.pinned ? "Unpin" : "Pin"}
              onClick={() => { setField("pinned", !draft.pinned); debouncedSave(); }}
            >
              {draft.pinned ? <PinFilledIcon size="sm" /> : <PinIcon size="sm" />}
            </button>
          </div>

          <div className="split-detail-body">
            <InlineMediaEditor
              ref={editorRef}
              cardId={card?.id}
              value={draft.body_html}
              placeholder="Take a note..."
              onChange={(html) => { setField("body_html", html); debouncedSave(); }}
              onMediaUploaded={handleMediaUploaded}
            />

            <div className="keep-meta-row">
              <input
                type="text"
                dir="auto"
                className="keep-chip-input"
                aria-label="Tags"
                placeholder="Tags (comma separated)"
                value={draft.tagsText}
                onChange={(e) => { setField("tagsText", e.target.value); debouncedSave(); }}
              />
              <CategoryPicker
                value={draft.categories}
                options={availableCategories}
                onChange={(next) => { setField("categories", next); debouncedSave(); }}
                label="Categories"
              />
            </div>

            {draft.media.length > 0 && (
              <aside className="split-detail-left" aria-label="Media">
                <div className="media-gallery">
                  {draft.media.map((m) => (
                    <figure key={m.id} className="media-card">
                      <img src={`/media/${m.filename}`} alt={m.ocr_text || m.filename} className="media-img" />
                      <div className="media-meta">
                        <span className={`ocr-badge status-${m.ocr_status}`}>OCR: {m.ocr_status}</span>
                        {m.ocr_status === "failed" && m.ocr_error && <span className="ocr-error">{m.ocr_error}</span>}
                      </div>
                      {m.ocr_text && (
                        <div className="ocr-snippet" dir="auto">{m.ocr_text.slice(0, 200)}{m.ocr_text.length > 200 ? "…" : ""}</div>
                      )}
                      <button
                        type="button"
                        className="btn btn-sm retry-ocr"
                        onClick={() => void handleRetryOcr(m)}
                        disabled={m.ocr_status === "pending"}
                      >
                        Retry OCR
                      </button>
                    </figure>
                  ))}
                </div>
              </aside>
            )}

            <details className="keep-more generation-metadata" open={showMetadata || draft.links.length > 0}>
              <summary>Links &amp; details</summary>
              <section className="split-detail-right">
                <LinkPanel
                  cardId={card?.id ?? ""}
                  links={draft.links}
                  onLinksChanged={(links) => { updateDraft((prev) => ({ ...prev, links })); }}
                />
                <div className="keep-more-grid">
                  <label className="keep-field" htmlFor="detail-card-type">
                    Card type
                    <select
                      id="detail-card-type"
                      value={draft.card_type}
                      onChange={(e) => { setField("card_type", e.target.value); debouncedSave(); }}
                    >
                      <option value="general">General</option>
                      <option value="text_prompt">Text Prompt</option>
                      <option value="image_prompt">Image Prompt</option>
                      <option value="link">Link</option>
                      <option value="image">Image</option>
                    </select>
                  </label>
                  <label className="keep-field" htmlFor="detail-model">
                    Model
                    <input
                      id="detail-model"
                      type="text"
                      dir="auto"
                      value={draft.model ?? ""}
                      onChange={(e) => { setField("model", e.target.value || null); debouncedSave(); }}
                      placeholder="e.g. stable-diffusion-xl"
                    />
                  </label>
                  <label className="keep-field" htmlFor="detail-seed">
                    Seed
                    <input
                      id="detail-seed"
                      type="text"
                      dir="auto"
                      value={draft.seed ?? ""}
                      onChange={(e) => { setField("seed", e.target.value || null); debouncedSave(); }}
                      placeholder="e.g. 42"
                    />
                  </label>
                  <label className="keep-field full" htmlFor="detail-negative-prompt">
                    Negative prompt
                    <textarea
                      id="detail-negative-prompt"
                      dir="auto"
                      value={draft.negative_prompt ?? ""}
                      onChange={(e) => { setField("negative_prompt", e.target.value || null); debouncedSave(); }}
                      placeholder="optional negative prompt"
                    />
                  </label>
                </div>
              </section>
            </details>
          </div>

          <div className="keep-detail-toolbar split-detail-footer">
            <div className="keep-color-pop">
              <button
                type="button"
                className={`icon-btn${colorsOpen ? " active" : ""}`}
                aria-expanded={colorsOpen}
                aria-label="Change color"
                title="Change color"
                onClick={() => setColorsOpen((o) => !o)}
              >
                <PaletteIcon size="sm" />
              </button>
              {colorsOpen && (
                <div className="color-popover">
                  <ColorPicker
                    value={draft.color as CardColor}
                    onChange={(c) => { setField("color", c); debouncedSave(); setColorsOpen(false); }}
                  />
                </div>
              )}
            </div>
            <button
              type="button"
              className={`icon-btn${draft.favorite ? " active" : ""}`}
              aria-pressed={draft.favorite}
              aria-label={draft.favorite ? "Unfavorite" : "Favorite"}
              title={draft.favorite ? "Remove favorite" : "Favorite"}
              onClick={() => { setField("favorite", !draft.favorite); debouncedSave(); }}
            >
              {draft.favorite ? <StarFilledIcon size="sm" /> : <StarIcon size="sm" />}
            </button>
            <button
              type="button"
              className="icon-btn add-image-btn"
              aria-label="Add image"
              title="Add image"
              onClick={() =>
                document
                  .querySelector<HTMLButtonElement>(".split-detail-panel .inline-media-editor .insert-image-btn")
                  ?.click()
              }
            >
              <ImageIcon size="sm" />
            </button>
            <button
              type="button"
              className="icon-btn paste-image-btn"
              aria-label="Paste image"
              title="Paste image from clipboard"
              onClick={() => void editorRef.current?.pasteFromClipboard()}
            >
              <ClipboardImageIcon size="sm" />
            </button>
            <button
              type="button"
              className={`icon-btn copy-prompt${copied ? " active" : ""}`}
              aria-label="Copy Prompt"
              title={copied ? "Copied!" : "Copy prompt"}
              onClick={handleCopyPrompt}
            >
              <CopyIcon size="sm" />
            </button>
            <button
              type="button"
              className={`icon-btn${draft.archived ? " active" : ""}`}
              aria-pressed={draft.archived}
              aria-label={draft.archived ? "Unarchive" : "Archive"}
              title={draft.archived ? "Unarchive" : "Archive"}
              onClick={() => { setField("archived", !draft.archived); debouncedSave(); }}
            >
              <ArchiveIcon size="sm" />
            </button>
            <button
              type="button"
              className="icon-btn btn-danger delete-btn"
              aria-label="Delete"
              title="Delete"
              onClick={() => setDeleteConfirmOpen(true)}
            >
              <TrashIcon size="sm" />
              <span className="visually-hidden">Delete</span>
            </button>
            <span className="keep-toolbar-spacer" />
            {copied && <span className="edited-at">Copied!</span>}
            {editedLabel && <span className="edited-at edited-time">{editedLabel}</span>}
            <button type="button" className="keep-close-btn close-btn" onClick={saveAndClose} aria-label="Close">
              Close
            </button>
          </div>
        </div>

        {/* Delete confirmation modal */}
        {deleteConfirmOpen && (
          <div className="split-detail-backdrop delete-backdrop" onClick={(e) => { e.stopPropagation(); setDeleteConfirmOpen(false); }} onKeyDown={handleKeyDown}>
            <div
              className="delete-modal"
              role="dialog"
              aria-modal="true"
              aria-label="Confirm delete"
              onClick={(e) => e.stopPropagation()}
              onKeyDown={handleKeyDown}
            >
              <p>Permanently delete this card?</p>
              <div className="delete-actions">
                <button type="button" className="btn" onClick={() => setDeleteConfirmOpen(false)}>Cancel</button>
                <button type="button" className="btn btn-danger" onClick={handleDeleteConfirm}>Confirm Delete</button>
              </div>
            </div>
          </div>
        )}
      </div>
    </>
  );
});

export default SplitDetailDialog;
