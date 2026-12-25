import React, { useCallback, useEffect, useRef, useState } from "react";
import type {
  CardDetail,
  CardQueryParams,
  CardSummary,
  FacetsResponse,
} from "@/types/library";
import {
  fetchCard,
  fetchCards,
  fetchFacets,
  updateCard,
  uploadMedia,
} from "@/api/client";
import { SearchFilterBar } from "@/components/SearchFilterBar";
import CardGrid from "@/components/CardGrid";
import SplitDetailDialog, { type SplitDetailDialogRef } from "@/components/SplitDetailDialog";
import BackupMenu from "@/components/BackupMenu";
import QuickCapture, { type QuickCaptureRef } from "@/components/QuickCapture";
import { BackupIcon, ImageIcon, PlusIcon } from "@/components/icons";
import useKeyboardShortcuts from "@/hooks/useKeyboardShortcuts";
import { sanitizeHtml } from "@/utils/sanitize";

type Theme = "light" | "dark";
type Density = 2 | 3;

const DEFAULT_PARAMS: CardQueryParams = { archived: false, sort: "updated_desc" };

function escapeAttr(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function App(): JSX.Element {
  const [theme, setTheme] = useState<Theme>("light");
  const [density, setDensity] = useState<Density>(3);
  const [params, setParams] = useState<CardQueryParams>(DEFAULT_PARAMS);
  const [cards, setCards] = useState<CardSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [facets, setFacets] = useState<FacetsResponse>({ categories: [], tags: [] });
  const [selectedCard, setSelectedCard] = useState<CardSummary | CardDetail | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [backupOpen, setBackupOpen] = useState(false);
  const dialogRef = useRef<SplitDetailDialogRef | null>(null);
  const searchInputRef = useRef<HTMLInputElement | null>(null);
  const requestSeq = useRef(0);
  const quickCaptureRef = useRef<QuickCaptureRef | null>(null);

  // --- persisted theme/density ---
  useEffect(() => {
    try {
      const savedTheme = localStorage.getItem("pml_theme");
      if (savedTheme === "light" || savedTheme === "dark") setTheme(savedTheme);
      const savedDensity = localStorage.getItem("pml_density");
      if (savedDensity === "2") setDensity(2);
      else if (savedDensity === "3") setDensity(3);
    } catch {
      // localStorage unavailable
    }
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  // --- data loading ---
  const loadData = useCallback(async () => {
    const seq = ++requestSeq.current;
    setLoading(true);
    try {
      const [cardsRes, facetsRes] = await Promise.all([fetchCards(params), fetchFacets()]);
      if (seq !== requestSeq.current) return;
      setCards(cardsRes.items ?? []);
      setTotal(cardsRes.total ?? 0);
      setFacets(facetsRes);
      setError(null);
    } catch (err) {
      if (seq !== requestSeq.current) return;
      console.error("Failed to load data", err);
      setError(err instanceof Error ? err.message : "Failed to load library");
    } finally {
      if (seq === requestSeq.current) setLoading(false);
    }
  }, [params]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleParamsChange = useCallback((next: Partial<CardQueryParams>) => {
    setParams((prev) => ({ ...prev, ...next }));
  }, []);

  const handleReset = useCallback(() => {
    setParams(DEFAULT_PARAMS);
  }, []);

  const setThemePersisted = useCallback((next: Theme) => {
    setTheme(next);
    try {
      localStorage.setItem("pml_theme", next);
    } catch {
      // ignore
    }
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => {
      const next: Theme = prev === "dark" ? "light" : "dark";
      try {
        localStorage.setItem("pml_theme", next);
      } catch {
        // ignore
      }
      return next;
    });
  }, []);

  const setDensityPersisted = useCallback((next: number) => {
    const d: Density = next === 2 ? 2 : 3;
    setDensity(d);
    try {
      localStorage.setItem("pml_density", String(d));
    } catch {
      // ignore
    }
  }, []);

  // --- dialog ---
  const selectCard = useCallback(async (card: CardSummary | null) => {
    if (!card) {
      setSelectedCard(null);
      setDialogOpen(false);
      return;
    }
    setSelectedCard(card);
    setDialogOpen(true);
    try {
      const detail = await fetchCard(card.id);
      setSelectedCard((prev) => (prev && prev.id === detail.id ? detail : prev));
    } catch (err) {
      console.error("Failed to load card", err);
    }
  }, []);

  const closeDialog = useCallback(() => {
    setDialogOpen(false);
    setSelectedCard(null);
    void loadData();
  }, [loadData]);

  const handleCardUpdated = useCallback((updated: CardDetail) => {
    setCards((prev) => prev.map((c) => (c.id === updated.id ? { ...c, ...updated } : c)));
  }, []);

  const handleDeleted = useCallback(
    (cardId: string) => {
      setCards((prev) => prev.filter((c) => c.id !== cardId));
      setTotal((t) => Math.max(0, t - 1));
      void loadData();
    },
    [loadData]
  );

  const onFlushSave = useCallback(() => {
    void dialogRef.current?.flushSave();
  }, []);

  // Keep-style: "n" / "+ New Card" expand the inline "Take a note..." composer
  // instead of creating an empty card and opening a form dialog.
  const onNewCard = useCallback(() => {
    quickCaptureRef.current?.open();
  }, []);

  // --- tile actions ---
  const patchCard = useCallback(
    async (card: CardSummary, patch: Parameters<typeof updateCard>[1]) => {
      try {
        const updated = await updateCard(card.id, patch);
        setCards((prev) => prev.map((c) => (c.id === card.id ? { ...c, ...updated } : c)));
        void loadData();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Update failed");
      }
    },
    [loadData]
  );

  const toggleFavorite = useCallback((card: CardSummary) => void patchCard(card, { favorite: !card.favorite }), [patchCard]);
  const togglePin = useCallback((card: CardSummary) => void patchCard(card, { pinned: !card.pinned }), [patchCard]);
  const toggleArchive = useCallback((card: CardSummary) => void patchCard(card, { archived: !card.archived }), [patchCard]);

  const handleDropImages = useCallback(
    async (cardId: string, files: File[]) => {
      try {
        const imgs: string[] = [];
        for (const file of files) {
          const media = await uploadMedia(file, cardId);
          imgs.push(`<img src="${escapeAttr(media.url)}" data-media-id="${escapeAttr(media.id)}" alt="Dropped image" />`);
        }
        if (imgs.length === 0) return;
        const detail = await fetchCard(cardId);
        const body_html = sanitizeHtml(`${detail.body_html ?? ""}${imgs.join("")}`);
        await updateCard(cardId, { body_html });
        void loadData();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Image upload failed");
      }
    },
    [loadData]
  );

  useKeyboardShortcuts({
    searchInputRef,
    onFlushSave,
    onNewCard,
  });

  return (
    <div data-theme={theme} data-density={String(density)} className="app-shell">
      <SearchFilterBar
        searchInputRef={searchInputRef}
        params={params}
        facets={facets}
        total={total}
        density={density}
        theme={theme}
        onParamsChange={handleParamsChange}
        onReset={handleReset}
        onDensityChange={(d) => setDensityPersisted(d === density ? (density === 2 ? 3 : 2) : d)}
        onThemeToggle={toggleTheme}
        onNewCard={onNewCard}
        rightSlot={
          <button
            type="button"
            className="backup-toggle"
            aria-expanded={backupOpen}
            onClick={() => setBackupOpen((o) => !o)}
          >
            <BackupIcon size="sm" />
            <span>Backup</span>
          </button>
        }
      />

      {backupOpen && (
        <div className="backup-panel">
          <BackupMenu
            onImported={() => {
              void loadData();
            }}
          />
        </div>
      )}

      <main className="app-main">
        <QuickCapture
          ref={quickCaptureRef}
          onCreated={() => {
            void loadData();
          }}
          onError={(msg) => setError(msg)}
          availableCategories={facets.categories ?? []}
        />
        {error && (
          <p className="app-error" role="alert">
            {error}
          </p>
        )}
        {loading && cards.length === 0 ? (
          <p className="muted">Loading…</p>
        ) : (
          <CardGrid
            cards={cards}
            density={density}
            selectedCard={selectedCard}
            onSelectCard={(card) => void selectCard(card)}
            onToggleFavorite={toggleFavorite}
            onTogglePin={togglePin}
            onToggleArchive={toggleArchive}
            onDropImages={(id, files) => void handleDropImages(id, files)}
          />
        )}

        <SplitDetailDialog
          ref={dialogRef}
          card={selectedCard}
          open={dialogOpen}
          onClose={closeDialog}
          onCardUpdated={handleCardUpdated}
          onDeleted={handleDeleted}
          availableCategories={facets.categories ?? []}
        />
      </main>

      {/* Google Keep mobile: bottom bar + floating rounded-square "+" button */}
      <div className="keep-bottom-bar" aria-hidden="false">
        <button
          type="button"
          className="icon-btn keep-bottom-photo"
          aria-label="New note with photo"
          title="New note with photo"
          onClick={() => {
            const input = document.querySelector<HTMLInputElement>('.keep-composer input[aria-label="Choose image for new note"]');
            input?.click();
          }}
        >
          <ImageIcon />
        </button>
      </div>
      <button
        type="button"
        className="keep-fab"
        aria-label="New Card"
        title="New note (n)"
        onClick={onNewCard}
      >
        <PlusIcon />
      </button>
    </div>
  );
}

export default App;
