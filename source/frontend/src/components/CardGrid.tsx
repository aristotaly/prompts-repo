import { useEffect, useRef, useState } from "react";
import type { CardSummary } from "@/types/library";
import CardTile from "./CardTile";

interface CardGridProps {
  cards: CardSummary[];
  density: 2 | 3;
  selectedCard: CardSummary | null;
  onSelectCard: (card: CardSummary | null) => void;
  onToggleFavorite?: (card: CardSummary) => void;
  onTogglePin?: (card: CardSummary) => void;
  onToggleArchive?: (card: CardSummary) => void;
  onDropImages?: (cardId: string, files: File[]) => void;
}

const MOBILE_MAX = 768;
const DESKTOP_COL_WIDTH = 240;
const DESKTOP_GAP = 16;

/**
 * Google Keep masonry: cards are placed left-to-right, each into the currently
 * shortest column (ties go to the left-most column).
 *  - Grid view: 2 columns on phones (<=768px), otherwise as many ~240px columns as fit (max 5).
 *  - List view (density 2): a single column.
 */
export function computeColumnCount(density: 2 | 3, viewportWidth: number, containerWidth: number): number {
  if (density === 2) return 1;
  if (viewportWidth <= MOBILE_MAX) return 2;
  const w = containerWidth > 0 ? containerWidth : Math.max(0, viewportWidth - 48);
  const cols = Math.floor((w + DESKTOP_GAP) / (DESKTOP_COL_WIDTH + DESKTOP_GAP));
  return Math.max(2, Math.min(5, cols));
}

function CardGrid({
  cards,
  density,
  selectedCard,
  onSelectCard,
  onToggleFavorite,
  onTogglePin,
  onToggleArchive,
  onDropImages,
}: CardGridProps): JSX.Element {
  const rootRef = useRef<HTMLDivElement | null>(null);
  const [layout, setLayout] = useState<{ cols: number; width: number }>(() => ({
    cols: computeColumnCount(density, typeof window !== "undefined" ? window.innerWidth : 1280, 0),
    width: 0,
  }));
  const [, setMeasureTick] = useState(0);

  useEffect(() => {
    const update = () => {
      const width = rootRef.current?.getBoundingClientRect().width ?? 0;
      const cols = computeColumnCount(density, window.innerWidth, width);
      setLayout((prev) => (prev.cols === cols && prev.width === width ? prev : { cols, width }));
    };
    update();
    window.addEventListener("resize", update);
    let ro: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined" && rootRef.current) {
      ro = new ResizeObserver(() => {
        update();
        // card heights can change (images loading) -> rebalance
        setMeasureTick((t) => t + 1);
      });
      ro.observe(rootRef.current);
    }
    return () => {
      window.removeEventListener("resize", update);
      ro?.disconnect();
    };
  }, [density, cards.length]);

  // Re-balance after images load.
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const onLoad = () => setMeasureTick((t) => t + 1);
    root.addEventListener("load", onLoad, true);
    return () => root.removeEventListener("load", onLoad, true);
  }, []);

  if (cards.length === 0) {
    return <div className="empty card-grid-empty">No cards found.</div>;
  }

  const pinnedCards = cards.filter((c) => c.pinned);
  const otherCards = cards.filter((c) => !c.pinned);
  const cols = Math.max(1, layout.cols);
  const gridClass = `card-grid keep-masonry density-${density} ${density === 2 ? "grid-cols-2" : "grid-cols-3"}`;

  const distribute = (list: CardSummary[], sectionKey: string) => {
    const columns: CardSummary[][] = Array.from({ length: cols }, () => []);
    const root = rootRef.current;
    const heights = new Array<number>(cols).fill(0);
    const gap = typeof window !== "undefined" && window.innerWidth <= MOBILE_MAX ? 8 : 16;
    list.forEach((card, index) => {
      let target = index % cols; // fallback before measurement: round-robin
      if (root) {
        const safeId = card.id.split("\\").join("\\\\").split('"').join('\"');
        const el = root.querySelector<HTMLElement>(`[data-card-id="${safeId}"]`);
        const h = el?.getBoundingClientRect().height ?? 0;
        if (h > 0 || heights.some((x) => x > 0)) {
          target = 0;
          for (let i = 1; i < cols; i++) if (heights[i] < heights[target] - 0.5) target = i;
          heights[target] += h + gap;
        }
      }
      columns[target].push(card);
    });
    return columns.map((col, ci) => (
      <div className="keep-masonry-col" key={`${sectionKey}-${ci}`}>
        {col.map((card) => (
          <div className="keep-masonry-item" data-card-id={card.id} key={card.id}>
            <CardTile
              card={card}
              density={density}
              selected={selectedCard?.id === card.id}
              onSelect={(c) => onSelectCard(c)}
              onToggleFavorite={onToggleFavorite}
              onTogglePin={onTogglePin}
              onToggleArchive={onToggleArchive}
              onDropImages={onDropImages}
            />
          </div>
        ))}
      </div>
    ));
  };

  return (
    <div className="card-grid-sections" ref={rootRef}>
      {pinnedCards.length > 0 && (
        <section aria-label="Pinned" className="card-grid-section">
          <h2 className="card-grid-heading">Pinned</h2>
          <div className={gridClass} style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
            {distribute(pinnedCards, "pinned")}
          </div>
        </section>
      )}
      {otherCards.length > 0 && (
        <section aria-label="Others" className="card-grid-section">
          {pinnedCards.length > 0 && <h2 className="card-grid-heading">Others</h2>}
          <div className={gridClass} style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}>
            {distribute(otherCards, "others")}
          </div>
        </section>
      )}
    </div>
  );
}

export default CardGrid;
