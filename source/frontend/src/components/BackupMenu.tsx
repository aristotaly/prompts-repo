import { useState } from "react";
import { importBackup } from "@/api/client";

type ImportStatus = "idle" | "success" | "error";

export default function BackupMenu({
  onImported,
}: {
  onImported?: () => void;
  /** Accepted for compatibility; the menu is rendered inline and has no close action. */
  onClose?: () => void;
}): JSX.Element {
  const [mode, setMode] = useState<"merge" | "replace">("merge");
  const [importing, setImporting] = useState(false);
  const [status, setStatus] = useState<ImportStatus>("idle");
  const [message, setMessage] = useState("");
  const [counts, setCounts] = useState<{ cards: number; media: number; links: number } | null>(null);

  async function handleImport(file: File) {
    setImporting(true);
    setStatus("idle");
    setMessage("");
    setCounts(null);
    try {
      const res = await importBackup(file, mode);
      setStatus("success");
      setCounts({
        cards: res.cards_imported,
        media: res.media_imported,
        links: res.links_imported,
      });
      setMessage(`Imported ${res.cards_imported} cards, ${res.media_imported} media, ${res.links_imported} links (mode: ${res.mode}).`);
      onImported?.();
    } catch (err: any) {
      setStatus("error");
      setMessage(err?.message ?? String(err ?? "Import failed"));
    } finally {
      setImporting(false);
    }
  }

  return (
    <section className="backup-menu" aria-label="Backup / Restore">
      <h3>Backup / Restore</h3>
      <p className="backup-hint">Library data is stored in SQLite. Export downloads a ZIP of the database and media.</p>

      <div className="backup-actions">
        <a href="/api/export" download="library_backup.zip" className="btn btn-primary">
          Export ZIP
        </a>

        <label className="backup-label">
          Mode
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value as "merge" | "replace")}
          >
            <option value="merge">Merge</option>
            <option value="replace">Replace</option>
          </select>
        </label>

        <label className="backup-label">
          Import ZIP
          <input
            type="file"
            accept=".zip"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) handleImport(file);
            }}
            disabled={importing}
          />
        </label>
      </div>

      {importing && (
        <p className="backup-status importing">Importing…</p>
      )}

      {status === "success" && counts && (
        <p className="backup-status success">
          {message} <button type="button" onClick={onImported} className="btn-link">Reload library</button>
        </p>
      )}

      {status === "error" && (
        <p className="backup-status error">Import error: {message}</p>
      )}
    </section>
  );
}
