import { useState, type FormEvent } from "react";
import { addLink, updateLink, refetchLink, deleteLink } from "@/api/client";
import type { CardLink } from "@/types/library";

interface LinkPanelProps {
  cardId: string;
  links: CardLink[];
  onLinksChanged: (links: CardLink[]) => void;
}

interface EditableNotesState {
  linkId: string;
  value: string;
}

function statusClassName(status: CardLink["status"]): string {
  switch (status) {
    case "done":
      return "status-done";
    case "extraction_failed":
      return "status-failed";
    default:
      return "status-pending";
  }
}

export default function LinkPanel({ cardId, links, onLinksChanged }: LinkPanelProps) {
  const [newUrl, setNewUrl] = useState("");
  const [isAdding, setIsAdding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editingNotes, setEditingNotes] = useState<EditableNotesState | null>(null);

  const handleAddLink = async (e: FormEvent) => {
    e.preventDefault();
    const url = newUrl.trim();
    if (!url) return;

    setIsAdding(true);
    setError(null);
    try {
      const link = await addLink(cardId, { url });
      onLinksChanged([link, ...links]);
      setNewUrl("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add link");
    } finally {
      setIsAdding(false);
    }
  };

  const handleSaveNotes = async (link: CardLink) => {
    if (!editingNotes || editingNotes.linkId !== link.id) return;
    try {
      const updated = await updateLink(link.id, { fallback_notes: editingNotes.value });
      onLinksChanged(links.map((l) => (l.id === updated.id ? updated : l)));
      setEditingNotes(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save notes");
    }
  };

  const handleRefetch = async (link: CardLink) => {
    setError(null);
    try {
      const updated = await refetchLink(link.id);
      onLinksChanged(links.map((l) => (l.id === updated.id ? updated : l)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Re-fetch failed");
    }
  };

  const handleRemove = async (link: CardLink) => {
    setError(null);
    try {
      await deleteLink(link.id);
      onLinksChanged(links.filter((l) => l.id !== link.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Remove failed");
    }
  };

  return (
    <div className="link-panel">
      <form onSubmit={handleAddLink} className="link-add-form">
        <input
          type="url"
          value={newUrl}
          onChange={(e) => setNewUrl(e.target.value)}
          placeholder="https://example.com"
          aria-label="Link URL"
          required
        />
        <button type="submit" disabled={isAdding || !newUrl.trim()}>
          {isAdding ? "Adding…" : "Add"}
        </button>
      </form>

      {error && (
        <div className="link-panel-error" role="alert">
          {error}
        </div>
      )}

      {links.length === 0 ? (
        <p className="link-empty">No links yet.</p>
      ) : (
        <ul className="link-list">
          {links.map((link) => (
            <li key={link.id} className="link-item">
              <div className="link-main">
                <a href={link.url} target="_blank" rel="noopener noreferrer" className="link-url">
                  {link.title || link.url}
                </a>
                <span className={`link-status-badge ${statusClassName(link.status)}`}>
                  {link.status}
                </span>
              </div>

              {link.status === "extraction_failed" && link.error_message && (
                <p className="link-error-message" title={link.error_message}>
                  {link.error_message}
                </p>
              )}

              <div className="link-notes">
                {editingNotes?.linkId === link.id ? (
                  <textarea
                    value={editingNotes.value}
                    onChange={(e) => setEditingNotes({ linkId: link.id, value: e.target.value })}
                    onBlur={() => void handleSaveNotes(link)}
                    aria-label="Fallback notes"
                    rows={2}
                  />
                ) : (
                  <p
                    className="link-notes-display"
                    onClick={() => setEditingNotes({ linkId: link.id, value: link.fallback_notes })}
                    role="button"
                    tabIndex={0}
                  >
                    {link.fallback_notes || "Add fallback notes…"}
                  </p>
                )}
              </div>

              <div className="link-actions">
                <button type="button" onClick={() => void handleRefetch(link)} className="link-refetch-btn">
                  Re-fetch
                </button>
                {editingNotes?.linkId === link.id && (
                  <button type="button" onClick={() => void handleSaveNotes(link)} className="link-save-btn">
                    Save
                  </button>
                )}
                <button type="button" onClick={() => void handleRemove(link)} className="link-remove-btn">
                  Remove
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
