import { useEffect, useRef, useState, type MouseEvent } from "react";
import type { CardSummary } from "@/types/library";
import { copyText } from "@/utils/clipboard";
import {
  ArchiveIcon,
  CopyIcon,
  PinFilledIcon,
  PinIcon,
  StarFilledIcon,
  StarIcon,
} from "./icons";

interface CardTileProps {
  card: CardSummary;
  density: 2 | 3;
  selected: boolean;
  onSelect: (card: CardSummary) => void;
  onToggleFavorite?: (card: CardSummary) => void;
  onTogglePin?: (card: CardSummary) => void;
  onToggleArchive?: (card: CardSummary) => void;
  onDropImages?: (cardId: string, files: File[]) => void;
}

function CardTile({
  card,
  density,
  selected,
  onSelect,
  onToggleFavorite,
  onTogglePin,
  onToggleArchive,
  onDropImages,
}: CardTileProps): JSX.Element {
  const [copied, setCopied] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const copiedTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => {
    if (copiedTimer.current) clearTimeout(copiedTimer.current);
  }, []);

  const handleClick = () => {
    onSelect(card);
  };

  const handleCopy = (e: MouseEvent) => {
    e.stopPropagation();
    const text = card.body_text || card.body_preview || card.title || "";
    const done = () => {
      setCopied(true);
      if (copiedTimer.current) clearTimeout(copiedTimer.current);
      copiedTimer.current = setTimeout(() => setCopied(false), 1500);
    };
    void copyText(text).then((ok) => {
      if (ok) done();
    });
  };

  const toggle = (handler?: (card: CardSummary) => void) => (e: MouseEvent) => {
    e.stopPropagation();
    handler?.(card);
  };

  const hasActions = Boolean(onToggleFavorite || onTogglePin || onToggleArchive);
  const tags = card.tags ?? [];
  const visibleTags = tags.slice(0, 3);
  const extraTags = tags.length - visibleTags.length;
  const preview = card.body_preview || card.body_text;

  return (
    <div
      role="button"
      tabIndex={0}
      aria-label={card.title || "Untitled"}
      className={`card-tile density-${density} color-${card.color || "default"}${selected ? " selected" : ""}${dragOver ? " drag-over" : ""}`}
      style={{ backgroundColor: `var(--tint-${card.color || "default"})` }}
      onClick={handleClick}
      onKeyDown={(e) => {
        if (e.target !== e.currentTarget) return;
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          handleClick();
        }
      }}
      onDragOver={(e) => {
        if (!onDropImages) return;
        if (Array.from(e.dataTransfer?.types ?? []).includes("Files")) {
          e.preventDefault();
          setDragOver(true);
        }
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        if (!onDropImages) return;
        e.preventDefault();
        e.stopPropagation();
        setDragOver(false);
        const files = Array.from(e.dataTransfer?.files ?? []).filter((f) => f.type.startsWith("image/"));
        if (files.length > 0) onDropImages(card.id, files);
      }}
    >
      {card.thumb_url && (
        <img
          className="card-thumb"
          src={card.thumb_url}
          alt={card.title || "Card media"}
          loading="lazy"
        />
      )}
      {onTogglePin && (
        <button
          type="button"
          className={`icon-btn tile-pin${card.pinned ? " pinned active" : ""}${card.thumb_url ? " has-thumb" : ""}`}
          aria-pressed={card.pinned}
          aria-label={card.pinned ? "Unpin" : "Pin"}
          title={card.pinned ? "Unpin" : "Pin"}
          onClick={toggle(onTogglePin)}
        >
          {card.pinned ? <PinFilledIcon size="sm" /> : <PinIcon size="sm" />}
        </button>
      )}
      <div className="card-tile-content">
        {card.title && (
          <h3 className="card-title" dir="auto">
            {card.title}
          </h3>
        )}
        {preview && (
          <p className="card-text muted" dir="auto">
            {preview}
          </p>
        )}
        {card.card_type && card.card_type !== "general" && (
          <span className="card-type-badge" aria-hidden="true">{card.card_type}</span>
        )}
        {(visibleTags.length > 0 || (card.categories ?? []).length > 0) && (
          <div className="tag-list">
            {(card.categories ?? []).slice(0, 2).map((c) => (
              <span key={`c-${c}`} className="tag category" dir="auto">
                {c}
              </span>
            ))}
            {visibleTags.map((t) => (
              <span key={t} className="tag" dir="auto">
                {t}
              </span>
            ))}
            {extraTags > 0 && <span className="tag">+{extraTags}</span>}
          </div>
        )}
      </div>
      <div className="card-tile-actions">
        <button
          type="button"
          className={`icon-btn tile-action copy-prompt${copied ? " copied" : ""}`}
          onClick={handleCopy}
          aria-label="Copy prompt"
          title="Copy prompt"
        >
          {copied ? "Copied!" : <CopyIcon size="sm" />}
        </button>
        {hasActions && (
          <>
            {onToggleFavorite && (
              <button
                type="button"
                className={`icon-btn tile-action${card.favorite ? " active" : ""}`}
                aria-pressed={card.favorite}
                aria-label={card.favorite ? "Unfavorite" : "Favorite"}
                title={card.favorite ? "Remove favorite" : "Favorite"}
                onClick={toggle(onToggleFavorite)}
              >
                {card.favorite ? <StarFilledIcon size="sm" /> : <StarIcon size="sm" />}
              </button>
            )}
            {onToggleArchive && (
              <button
                type="button"
                className={`icon-btn tile-action${card.archived ? " active" : ""}`}
                aria-pressed={card.archived}
                aria-label={card.archived ? "Unarchive" : "Archive"}
                title={card.archived ? "Unarchive" : "Archive"}
                onClick={toggle(onToggleArchive)}
              >
                <ArchiveIcon size="sm" />
              </button>
            )}
          </>
        )}
      </div>
    </div>
  );
}

export default CardTile;
