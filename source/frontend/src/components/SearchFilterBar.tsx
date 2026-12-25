import React, { useCallback, useEffect, useRef, useState } from 'react';

import { DateFilterSheet } from './DateFilterSheet';
import { ArchiveIcon, BulbIcon, CalendarIcon, GridIcon, ListIcon, MoonIcon, MoreVertIcon, PaletteIcon, SearchIcon, StarFilledIcon, StarIcon, SunIcon } from './icons';
import { CardQueryParams, FacetsResponse, SortOption } from '../types/library';

export interface SearchFilterBarProps {
  searchInputRef: React.RefObject<HTMLInputElement>;
  params: CardQueryParams;
  facets: FacetsResponse;
  total: number;
  density: number;
  theme: 'light' | 'dark';
  onParamsChange: (next: Partial<CardQueryParams>) => void;
  onReset: () => void;
  onDensityChange: (density: number) => void;
  onThemeToggle: () => void;
  onNewCard: () => void;
  rightSlot?: React.ReactNode;
}

const SORT_OPTIONS: { value: SortOption; label: string }[] = [
  { value: 'updated_desc', label: 'Updated (newest)' },
  { value: 'created_desc', label: 'Created (newest)' },
  { value: 'created_asc', label: 'Created (oldest)' },
  { value: 'title_asc', label: 'Title (A→Z)' },
];

export function SearchFilterBar({
  searchInputRef,
  params,
  facets,
  total,
  density,
  theme,
  onParamsChange,
  onReset,
  onDensityChange,
  onThemeToggle,
  onNewCard: _onNewCard,
  rightSlot,
}: SearchFilterBarProps) {
  const [dateSheetOpen, setDateSheetOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [randomColor, setRandomColor] = useState(false);
  useEffect(() => {
    try {
      setRandomColor(localStorage.getItem('pml_random_color') === '1');
    } catch {
      // localStorage unavailable
    }
  }, []);
  const toggleRandomColor = useCallback(() => {
    setRandomColor((prev) => {
      const next = !prev;
      try {
        localStorage.setItem('pml_random_color', next ? '1' : '0');
      } catch {
        // ignore
      }
      return next;
    });
  }, []);
  const menuRef = useRef<HTMLDivElement | null>(null);

  // Close the Keep-style overflow (⋮) menu on outside click / Escape.
  useEffect(() => {
    if (!menuOpen) return;
    const onDown = (e: MouseEvent) => {
      if (menuRef.current && e.target instanceof Node && !menuRef.current.contains(e.target)) setMenuOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMenuOpen(false);
    };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [menuOpen]);

  const categories = facets.categories ?? [];
  const tags = facets.tags ?? [];

  // Keep the working selection locally so consecutive clicks accumulate even
  // before the parent re-renders with updated params; resync when params change.
  const [selectedCats, setSelectedCats] = useState<string[]>(params.categories ?? []);
  const [selectedTagList, setSelectedTagList] = useState<string[]>(params.tags ?? []);
  const catsRef = useRef(selectedCats);
  const tagsRef = useRef(selectedTagList);
  const paramsCatsKey = JSON.stringify(params.categories ?? []);
  const paramsTagsKey = JSON.stringify(params.tags ?? []);
  useEffect(() => {
    const next: string[] = JSON.parse(paramsCatsKey);
    catsRef.current = next;
    setSelectedCats(next);
  }, [paramsCatsKey]);
  useEffect(() => {
    const next: string[] = JSON.parse(paramsTagsKey);
    tagsRef.current = next;
    setSelectedTagList(next);
  }, [paramsTagsKey]);

  const selectedCategories = new Set(selectedCats);
  const selectedTags = new Set(selectedTagList);

  const toggleCategory = useCallback(
    (name: string) => {
      const next = new Set(catsRef.current);
      if (next.has(name)) {
        next.delete(name);
      } else {
        next.add(name);
      }
      const arr = Array.from(next);
      catsRef.current = arr;
      setSelectedCats(arr);
      onParamsChange({ categories: arr });
    },
    [onParamsChange]
  );

  const toggleTag = useCallback(
    (name: string) => {
      const next = new Set(tagsRef.current);
      if (next.has(name)) {
        next.delete(name);
      } else {
        next.add(name);
      }
      const arr = Array.from(next);
      tagsRef.current = arr;
      setSelectedTagList(arr);
      onParamsChange({ tags: arr });
    },
    [onParamsChange]
  );

  const handleSortChange = useCallback(
    (e: React.ChangeEvent<HTMLSelectElement>) => {
      onParamsChange({ sort: e.target.value as SortOption });
    },
    [onParamsChange]
  );

  const handleDensityChange = useCallback(() => {
    onDensityChange(density === 2 ? 3 : 2);
  }, [density, onDensityChange]);

  const handleToggleArchived = useCallback(() => {
    onParamsChange({ archived: !(params.archived ?? false) });
  }, [params.archived, onParamsChange]);

  const handleToggleFavorite = useCallback(() => {
    onParamsChange({ favorite: !(params.favorite ?? false) });
  }, [params.favorite, onParamsChange]);

  const handleThemeToggle = useCallback(() => {
    onThemeToggle();
  }, [onThemeToggle]);

  const handleOpenDateSheet = useCallback(() => {
    setDateSheetOpen(true);
  }, []);

  const handleCloseDateSheet = useCallback(() => {
    setDateSheetOpen(false);
  }, []);

  const handleReset = useCallback(() => {
    onReset();
  }, [onReset]);

  const dateActive = Boolean(params.dateFrom || params.dateTo);
  const showPills = categories.length > 0 || tags.length > 0;
  const isList = density === 2;
  const filtersActive = Boolean(
    params.favorite || params.archived || dateActive || selectedCats.length || selectedTagList.length
  );

  return (
    <header className="search-filter-bar keep-header" aria-label="Search and filters">
      <div className="bar-inner keep-bar-inner">
        <div className="search-group keep-search-pill" role="search">
          <span className="keep-pill-logo" title="Prompt Library" aria-label="Prompt Library" role="img">
            <BulbIcon />
          </span>
          <input
            ref={searchInputRef}
            type="search"
            dir="auto"
            placeholder="Search prompts..."
            value={params.q ?? ''}
            onChange={(e) => onParamsChange({ q: e.target.value })}
            className="search-input"
            aria-label="Search"
          />
          <span className="result-count" aria-live="polite">
            {total} results
          </span>
          <button
            type="button"
            className="icon-btn density-btn keep-pill-btn"
            onClick={handleDensityChange}
            aria-label={`Grid density: ${density} columns`}
            aria-pressed={isList}
            title={isList ? 'List view (switch to grid view)' : 'Grid view (switch to list view)'}
          >
            {isList ? <GridIcon /> : <ListIcon />}
          </button>
          <div className="keep-menu-wrap" ref={menuRef}>
            <button
              type="button"
              className={`icon-btn keep-pill-btn keep-menu-btn${menuOpen ? ' active' : ''}${filtersActive ? ' has-filters' : ''}`}
              onClick={() => setMenuOpen((o) => !o)}
              aria-haspopup="menu"
              aria-expanded={menuOpen}
              aria-label="More options"
              title="More options"
            >
              <MoreVertIcon />
              {filtersActive && <span className="keep-filter-dot" aria-hidden="true" />}
            </button>
            {menuOpen && (
              <div className="keep-overflow-menu" role="menu" aria-label="View and filter options">
                <div className="keep-menu-row">
                  <label htmlFor="sort-select" className="keep-menu-label">
                    Sort
                  </label>
                  <select
                    id="sort-select"
                    value={params.sort ?? 'updated_desc'}
                    onChange={handleSortChange}
                    className="sort-select"
                    aria-label="Sort"
                  >
                    {SORT_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <button
                  type="button"
                  role="menuitem"
                  className={`keep-menu-item${dateActive ? ' active' : ''}`}
                  onClick={() => {
                    setMenuOpen(false);
                    handleOpenDateSheet();
                  }}
                  aria-label="Date filter"
                >
                  <CalendarIcon />
                  <span>Date range{dateActive ? ' (on)' : ''}</span>
                </button>
                <button
                  type="button"
                  role="menuitemcheckbox"
                  className={`keep-menu-item${params.favorite ? ' active' : ''}`}
                  onClick={handleToggleFavorite}
                  aria-checked={!!params.favorite}
                  aria-label="Favorite"
                >
                  {params.favorite ? <StarFilledIcon /> : <StarIcon />}
                  <span>Starred only</span>
                </button>
                <button
                  type="button"
                  role="menuitemcheckbox"
                  className={`keep-menu-item${params.archived ? ' active' : ''}`}
                  onClick={handleToggleArchived}
                  aria-checked={!!params.archived}
                  aria-label="Archive"
                >
                  <ArchiveIcon />
                  <span>{params.archived ? 'Showing archived' : 'Archived'}</span>
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className="keep-menu-item theme-btn"
                  onClick={handleThemeToggle}
                  aria-label={`Toggle theme (currently ${theme})`}
                >
                  {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
                  <span>{theme === 'dark' ? 'Light theme' : 'Dark theme'}</span>
                </button>
                <button
                  type="button"
                  role="menuitemcheckbox"
                  className={`keep-menu-item random-color-toggle${randomColor ? ' active' : ''}`}
                  onClick={toggleRandomColor}
                  aria-checked={randomColor}
                  aria-label="Random color for new cards"
                >
                  <PaletteIcon />
                  <span>Random color for new cards</span>
                  <span className={`keep-menu-switch${randomColor ? ' on' : ''}`} aria-hidden="true" />
                </button>
                {rightSlot && (
                  <div className="keep-menu-slot" onClick={() => setMenuOpen(false)}>
                    {rightSlot}
                  </div>
                )}
                <div className="keep-menu-sep" />
                <button type="button" role="menuitem" className="keep-menu-item reset-btn" onClick={handleReset} aria-label="Reset filters">
                  <span>Reset</span>
                </button>
              </div>
            )}
          </div>
        </div>
        <span className="brand visually-hidden">Prompt Library</span>
      </div>

      {showPills && (
        <div className="pills keep-labels-strip">
          {categories.length > 0 && (
            <div className="pill-row" aria-label="Categories">
              {categories.map((name) => {
                const selected = selectedCategories.has(name);
                return (
                  <button
                    key={name}
                    type="button"
                    className={`category-pill${selected ? ' category-pill-selected' : ''}`}
                    onClick={() => toggleCategory(name)}
                    aria-pressed={selected}
                    role="checkbox"
                  >
                    {name}
                  </button>
                );
              })}
            </div>
          )}
          {tags.length > 0 && (
            <div className="pill-row pill-row-tags" aria-label="Tags">
              {tags.map((name) => {
                const selected = selectedTags.has(name);
                return (
                  <button
                    key={name}
                    type="button"
                    className={`tag-pill${selected ? ' tag-pill-selected' : ''}`}
                    onClick={() => toggleTag(name)}
                    aria-pressed={selected}
                    role="checkbox"
                  >
                    {name}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      )}

      {dateSheetOpen && (
        <DateFilterSheet
          dateField={params.date_field ?? 'updated_at'}
          dateFrom={params.dateFrom ?? ''}
          dateTo={params.dateTo ?? ''}
          onChange={(next) => onParamsChange(next as Partial<CardQueryParams>)}
          onClose={handleCloseDateSheet}
        />
      )}
    </header>
  );
}
