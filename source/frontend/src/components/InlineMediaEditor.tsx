import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
  type DragEvent,
  type ClipboardEvent,
  type ChangeEvent,
} from "react";
import { uploadMedia } from "@/api/client";
import { sanitizeHtml } from "@/utils/sanitize";
import type { MediaItem } from "@/types/library";

export interface InlineMediaEditorHandle {
  /** Upload + insert image files (used by the collapsed "Take a note..." image button). */
  insertFiles: (files: File[]) => Promise<void>;
  /** Read an image from the system clipboard (navigator.clipboard.read) and insert it. */
  pasteFromClipboard: () => Promise<void>;
  focus: () => void;
}

interface InlineMediaEditorProps {
  value: string;
  cardId?: string;
  onChange: (html: string) => void;
  onMediaUploaded?: (media: MediaItem) => void;
  placeholder?: string;
}

const SERVER_IMAGE_TYPES = new Set(["image/png", "image/jpeg", "image/webp", "image/gif"]);

function escapeHtml(text: string): string {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

function placeCaretAtPoint(x: number, y: number): Range | null {
  const doc = document as Document;
  if (typeof doc.caretRangeFromPoint === "function") {
    return doc.caretRangeFromPoint(x, y);
  }
  if (typeof doc.caretPositionFromPoint === "function") {
    const pos = doc.caretPositionFromPoint(x, y);
    if (pos) {
      const range = doc.createRange();
      range.setStart(pos.offsetNode, pos.offset);
      range.collapse(true);
      return range;
    }
  }
  return null;
}

function insertNodeAtRange(node: Node, range: Range): void {
  range.deleteContents();
  range.insertNode(node);
  range.setStartAfter(node);
  range.collapse(true);
}

function extFor(type: string): string {
  if (type === "image/jpeg") return "jpg";
  const sub = type.split("/")[1] || "png";
  return sub.replace(/[^a-z0-9]/gi, "") || "png";
}

/** Detect image type from magic bytes when the browser reports an empty/unknown MIME type. */
async function sniffImageType(blob: Blob): Promise<string | null> {
  try {
    const buf = new Uint8Array(await blob.slice(0, 16).arrayBuffer());
    if (buf.length >= 8 && buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47) return "image/png";
    if (buf.length >= 3 && buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff) return "image/jpeg";
    if (buf.length >= 4 && buf[0] === 0x47 && buf[1] === 0x49 && buf[2] === 0x46 && buf[3] === 0x38) return "image/gif";
    if (
      buf.length >= 12 &&
      buf[0] === 0x52 && buf[1] === 0x49 && buf[2] === 0x46 && buf[3] === 0x46 &&
      buf[8] === 0x57 && buf[9] === 0x45 && buf[10] === 0x42 && buf[11] === 0x50
    )
      return "image/webp";
  } catch {
    // ignore
  }
  return null;
}

/** Convert any browser-decodable image (bmp, avif, heic on some devices...) to PNG. */
async function convertToPng(blob: Blob): Promise<Blob | null> {
  try {
    if (typeof createImageBitmap === "function") {
      const bmp = await createImageBitmap(blob);
      const canvas = document.createElement("canvas");
      canvas.width = bmp.width;
      canvas.height = bmp.height;
      const ctx = canvas.getContext("2d");
      if (!ctx) return null;
      ctx.drawImage(bmp, 0, 0);
      return await new Promise<Blob | null>((resolve) => canvas.toBlob((b) => resolve(b), "image/png"));
    }
  } catch {
    // fall through
  }
  return null;
}

/**
 * Make sure an image blob becomes a File with a real filename and a MIME type the
 * backend accepts (png/jpeg/webp/gif). Pasted blobs on Android often have no name.
 */
async function normalizeImageFile(input: Blob, suggestedName?: string): Promise<File> {
  let type = (input.type || "").toLowerCase();
  if (type === "image/jpg") type = "image/jpeg";
  if (!SERVER_IMAGE_TYPES.has(type)) {
    const sniffed = await sniffImageType(input);
    if (sniffed) type = sniffed;
  }
  let blob: Blob = input;
  if (!SERVER_IMAGE_TYPES.has(type)) {
    const converted = await convertToPng(input);
    if (converted) {
      blob = converted;
      type = "image/png";
    } else {
      throw new Error(
        `Unsupported image format${input.type ? ` (${input.type})` : ""}. Please use PNG, JPEG, WebP or GIF.`
      );
    }
  }
  const existingName = (input as File).name || suggestedName || "";
  const hasExt = /\.(png|jpe?g|webp|gif)$/i.test(existingName);
  const name =
    hasExt && blob === input ? existingName : `pasted-${Date.now()}.${extFor(type)}`;
  return new File([blob], name, { type });
}

function isImageLike(file: File | null): file is File {
  if (!file) return false;
  if (file.type && file.type.startsWith("image/")) return true;
  // Android sometimes reports an empty type for clipboard images.
  if (!file.type && file.size > 0) return true;
  if (file.type === "application/octet-stream" && /\.(png|jpe?g|webp|gif|bmp|heic|heif|avif)$/i.test(file.name || "")) return true;
  return false;
}

/** Collect image files from clipboardData.items AND clipboardData.files (Android varies). */
export function collectClipboardImages(data: DataTransfer | null): File[] {
  if (!data) return [];
  const out: File[] = [];
  const seen = new Set<string>();
  const add = (f: File | null) => {
    if (!isImageLike(f)) return;
    const key = `${f.name}|${f.size}|${f.type}`;
    if (seen.has(key)) return;
    seen.add(key);
    out.push(f);
  };
  try {
    for (const item of Array.from(data.items ?? [])) {
      if (item.kind === "file") add(item.getAsFile());
    }
  } catch {
    // ignore
  }
  try {
    for (const f of Array.from(data.files ?? [])) add(f);
  } catch {
    // ignore
  }
  return out;
}

const DATA_IMG_RE = /^data:(image\/[a-z0-9.+-]+)[;,]/i;

export function dataUrlToBlob(dataUrl: string): Blob | null {
  try {
    const comma = dataUrl.indexOf(",");
    if (comma < 0) return null;
    const meta = dataUrl.slice(5, comma);
    const payload = dataUrl.slice(comma + 1);
    const mime = (meta.split(";")[0] || "image/png").toLowerCase();
    if (!mime.startsWith("image/")) return null;
    if (/;base64/i.test(meta)) {
      const bin = atob(payload.replace(/\s/g, ""));
      const arr = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
      return new Blob([arr], { type: mime });
    }
    return new Blob([decodeURIComponent(payload)], { type: mime });
  } catch {
    return null;
  }
}

/** Find <img src="data:image/..."> inside pasted HTML. */
function extractDataImagesFromHtml(html: string): { blobs: Blob[]; restHtml: string } {
  const blobs: Blob[] = [];
  if (!html || !/<img/i.test(html)) return { blobs, restHtml: html };
  const doc = new DOMParser().parseFromString(html, "text/html");
  doc.querySelectorAll("img").forEach((img) => {
    const src = img.getAttribute("src") || "";
    if (DATA_IMG_RE.test(src)) {
      const blob = dataUrlToBlob(src);
      if (blob) {
        blobs.push(blob);
        img.remove();
      }
    }
  });
  return { blobs, restHtml: doc.body.innerHTML };
}

const InlineMediaEditor = forwardRef<InlineMediaEditorHandle, InlineMediaEditorProps>(function InlineMediaEditor(
  { value, cardId, onChange, onMediaUploaded, placeholder },
  ref
) {
  const editorRef = useRef<HTMLDivElement>(null);
  // Last HTML this editor emitted. Used to avoid rewriting the DOM (which would
  // reset the caret to the start and reverse typed text) when the parent echoes
  // our own onChange value back through the `value` prop.
  const lastEmittedRef = useRef<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const savedRangeRef = useRef<Range | null>(null);
  const processingDataImgsRef = useRef(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const emitHtml = () => {
    const el = editorRef.current;
    if (!el) return;
    const html = sanitizeHtml(el.innerHTML);
    lastEmittedRef.current = html;
    onChange(html);
  };

  const rememberSelection = () => {
    const el = editorRef.current;
    const sel = window.getSelection();
    if (el && sel && sel.rangeCount > 0 && el.contains(sel.anchorNode)) {
      savedRangeRef.current = sel.getRangeAt(0).cloneRange();
    }
  };

  const setDomHtml = (html: string) => {
    const el = editorRef.current;
    if (!el) return;
    el.innerHTML = html;
    lastEmittedRef.current = html;
    onChange(html);
  };

  /** Replace <img src="data:..."> that ended up in the DOM (e.g. Android beforeinput paste) with uploaded media. */
  const processInlineDataImages = async () => {
    const el = editorRef.current;
    if (!el || processingDataImgsRef.current) return;
    const imgs = Array.from(el.querySelectorAll<HTMLImageElement>('img[src^="data:image/"]'));
    if (imgs.length === 0) return;
    processingDataImgsRef.current = true;
    setIsUploading(true);
    try {
      for (const img of imgs) {
        const blob = dataUrlToBlob(img.getAttribute("src") || "");
        if (!blob) {
          img.remove();
          continue;
        }
        try {
          const file = await normalizeImageFile(blob);
          const media = await uploadMedia(file, cardId);
          img.setAttribute("src", media.url);
          img.setAttribute("data-media-id", media.id);
          onMediaUploaded?.(media);
          setError(null);
        } catch (e) {
          img.remove();
          setError(e instanceof Error ? e.message : "Image upload failed");
        }
      }
      setDomHtml(sanitizeHtml(el.innerHTML));
    } finally {
      processingDataImgsRef.current = false;
      setIsUploading(false);
    }
  };

  useEffect(() => {
    const el = editorRef.current;
    if (!el) return;
    const next = sanitizeHtml(value ?? "");
    if (lastEmittedRef.current !== null && next === lastEmittedRef.current) return;
    if (el.innerHTML !== next) el.innerHTML = next;
    lastEmittedRef.current = next;
    if (el.querySelector('img[src^="data:image/"]')) void processInlineDataImages();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);

  const insertImageNode = (media: MediaItem) => {
    const el = editorRef.current;
    if (!el) return;
    const img = document.createElement("img");
    img.src = media.url;
    img.alt = "Pasted image";
    img.setAttribute("data-media-id", media.id);

    const selection = window.getSelection();
    let range: Range | null = null;
    if (selection && selection.rangeCount > 0 && el.contains(selection.anchorNode)) {
      range = selection.getRangeAt(0).cloneRange();
    } else if (savedRangeRef.current && el.contains(savedRangeRef.current.startContainer)) {
      range = savedRangeRef.current.cloneRange();
    }

    if (range) {
      insertNodeAtRange(img, range);
      const after = document.createRange();
      after.setStartAfter(img);
      after.collapse(true);
      savedRangeRef.current = after.cloneRange();
      if (selection) {
        selection.removeAllRanges();
        selection.addRange(after);
      }
    } else {
      el.appendChild(img);
    }
    setDomHtml(sanitizeHtml(el.innerHTML));
  };

  const uploadAndInsertImage = async (raw: Blob) => {
    setIsUploading(true);
    setError(null);
    setNotice(null);
    try {
      const file = await normalizeImageFile(raw);
      const media = await uploadMedia(file, cardId);
      if (!media || !media.url) throw new Error("Image upload failed: unexpected server response");
      insertImageNode(media);
      onMediaUploaded?.(media);
      setNotice("Image added");
      window.setTimeout(() => setNotice(null), 1800);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Image upload failed";
      setError(`Couldn't add image: ${message}`);
    } finally {
      setIsUploading(false);
    }
  };

  const uploadMany = async (files: Blob[]) => {
    for (const f of files) {
      await uploadAndInsertImage(f);
    }
  };

  /** Shared paste logic for the editor and for pastes landing on sibling inputs (title/tags). */
  const handlePasteData = (data: DataTransfer | null, preventDefault: () => void) => {
    const images = collectClipboardImages(data);
    if (images.length > 0) {
      preventDefault();
      void uploadMany(images);
      return;
    }

    const html = data?.getData("text/html") ?? "";
    const text = data?.getData("text/plain") ?? "";

    // HTML containing <img src="data:image/..."> (common when copying images on Android/Chrome)
    const fromHtml = extractDataImagesFromHtml(html);
    if (fromHtml.blobs.length > 0) {
      preventDefault();
      void (async () => {
        await uploadMany(fromHtml.blobs);
        const rest = sanitizeHtml(fromHtml.restHtml);
        const restText = rest.replace(/<[^>]*>/g, "").trim();
        if (restText) insertHtmlFragment(rest);
      })();
      return;
    }

    // Plain text that is itself a data:image URL
    if (DATA_IMG_RE.test(text.trim())) {
      const blob = dataUrlToBlob(text.trim());
      if (blob) {
        preventDefault();
        void uploadAndInsertImage(blob);
        return;
      }
    }

    const el = editorRef.current;
    if (!el) return;
    preventDefault();

    const selection = window.getSelection();
    let range: Range | null = null;
    if (selection && selection.rangeCount > 0 && el.contains(selection.anchorNode)) {
      range = selection.getRangeAt(0).cloneRange();
    } else if (savedRangeRef.current && el.contains(savedRangeRef.current.startContainer)) {
      range = savedRangeRef.current.cloneRange();
    }

    const safeFragment = document.createElement("div");
    safeFragment.innerHTML = sanitizeHtml(html || escapeHtml(text || ""));

    if (range) {
      range.deleteContents();
      const lastNode = safeFragment.lastChild;
      range.insertNode(safeFragment);
      if (lastNode) {
        range.setStartAfter(lastNode);
        range.collapse(true);
      }
    } else {
      while (safeFragment.firstChild) el.appendChild(safeFragment.firstChild);
    }

    emitHtml();
    void processInlineDataImages();
  };

  const insertHtmlFragment = (html: string) => {
    const el = editorRef.current;
    if (!el) return;
    const frag = document.createElement("div");
    frag.innerHTML = html;
    while (frag.firstChild) el.appendChild(frag.firstChild);
    setDomHtml(sanitizeHtml(el.innerHTML));
  };

  const handlePaste = (e: ClipboardEvent<HTMLDivElement>) => {
    rememberSelection();
    handlePasteData(e.clipboardData, () => e.preventDefault());
  };

  // Image pasted while focus is on the note title / tag inputs of the same composer or dialog.
  useEffect(() => {
    const el = editorRef.current;
    if (!el) return;
    const host = el.closest(".keep-composer, .split-detail-panel");
    if (!host) return;
    const onPaste = (ev: Event) => {
      const e = ev as globalThis.ClipboardEvent;
      const target = e.target as Node | null;
      if (!target || target === el || el.contains(target)) return; // editor handles its own paste
      if (!(target instanceof HTMLElement)) return;
      if (!target.matches("input, textarea")) return;
      const images = collectClipboardImages(e.clipboardData);
      const html = e.clipboardData?.getData("text/html") ?? "";
      const hasDataImg = /<img[^>]+src=["']?data:image\//i.test(html);
      if (images.length === 0 && !hasDataImg) return;
      handlePasteData(e.clipboardData, () => e.preventDefault());
    };
    host.addEventListener("paste", onPaste);
    return () => host.removeEventListener("paste", onPaste);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cardId]);

  const pasteFromClipboard = async () => {
    setError(null);
    setNotice(null);
    rememberSelection();
    const clip = navigator.clipboard as Clipboard & { read?: () => Promise<ClipboardItem[]> };
    if (!clip || typeof clip.read !== "function") {
      setError("Clipboard access isn't available here. Long-press inside the note and choose Paste, or use Add image.");
      return;
    }
    try {
      const items = await clip.read();
      const blobs: Blob[] = [];
      for (const item of items) {
        const type = item.types.find((t) => t.startsWith("image/"));
        if (type) blobs.push(await item.getType(type));
      }
      if (blobs.length === 0 && clip.readText) {
        try {
          const t = (await clip.readText()).trim();
          if (DATA_IMG_RE.test(t)) {
            const b = dataUrlToBlob(t);
            if (b) blobs.push(b);
          }
        } catch {
          // ignore
        }
      }
      if (blobs.length === 0) {
        setError("No image found in the clipboard. Copy an image first, or use Add image.");
        return;
      }
      await uploadMany(blobs);
    } catch (e) {
      const name = e instanceof Error ? e.name : "";
      setError(
        name === "NotAllowedError"
          ? "Clipboard permission was denied. Long-press inside the note and choose Paste, or use Add image."
          : "Couldn't read the clipboard. Long-press inside the note and choose Paste, or use Add image."
      );
    }
  };

  useImperativeHandle(ref, () => ({
    insertFiles: async (files: File[]) => {
      await uploadMany(files);
    },
    pasteFromClipboard,
    focus: () => editorRef.current?.focus(),
  }));

  const handleDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);

    const el = editorRef.current;
    if (!el) return;

    const dropRange = placeCaretAtPoint(e.clientX, e.clientY);
    if (dropRange) {
      const selection = window.getSelection();
      selection?.removeAllRanges();
      selection?.addRange(dropRange);
    }

    const files = Array.from(e.dataTransfer.files).filter((file) => isImageLike(file));
    if (files.length === 0) return;

    void uploadMany(files);
  };

  const handleFilePickerChange = (e: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? []);
    if (files.length > 0) {
      void uploadMany(files);
    }
    e.target.value = "";
  };

  const handleInput = () => {
    const el = editorRef.current;
    // Android may insert a pasted image as <img src="data:image/..."> without a paste event.
    // Upload it before sanitizing (the sanitizer strips data: URLs).
    if (el && el.querySelector('img[src^="data:image/"]')) {
      void processInlineDataImages();
      return;
    }
    emitHtml();
  };

  return (
    <div className="inline-media-editor">
      <div
        ref={editorRef}
        contentEditable
        dir="auto"
        role="textbox"
        aria-multiline="true"
        data-placeholder={placeholder}
        className={`content-editable ${isDragging ? "drag-over" : ""}`}
        onPaste={handlePaste}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        onInput={handleInput}
        onKeyUp={rememberSelection}
        onMouseUp={rememberSelection}
        onTouchEnd={rememberSelection}
        onBlur={rememberSelection}
      />
      <div className="editor-toolbar">
        <button
          type="button"
          onClick={() => fileInputRef.current?.click()}
          disabled={isUploading}
          className="insert-image-btn"
        >
          {isUploading ? "Uploading…" : "Insert Image"}
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept="image/*"
          multiple
          className="hidden-file-input"
          onChange={handleFilePickerChange}
          tabIndex={-1}
          aria-hidden="true"
        />
      </div>
      {isUploading && !error && (
        <div className="inline-media-status" role="status">
          Uploading image…
        </div>
      )}
      {notice && !error && !isUploading && (
        <div className="inline-media-status ok" role="status">
          {notice}
        </div>
      )}
      {error && (
        <div className="inline-media-error" role="alert">
          {error}
        </div>
      )}
    </div>
  );
});

export default InlineMediaEditor;
