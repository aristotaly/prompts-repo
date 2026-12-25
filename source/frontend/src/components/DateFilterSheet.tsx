import React, { useState, useCallback } from 'react';
import type { DateField } from '../types/library';

export interface DateFilterSheetProps {
  dateField: DateField;
  dateFrom: string;
  dateTo: string;
  onChange: (next: Partial<{ dateField: DateField; dateFrom: string; dateTo: string }>) => void;
  onClose: () => void;
}

type TabId = 'created_at' | 'updated_at';
type ModeId = 'single' | 'range';

export function DateFilterSheet({
  dateField,
  dateFrom,
  dateTo,
  onChange,
  onClose,
}: DateFilterSheetProps) {
  const [mode, setMode] = useState<ModeId>('single');
  const [activeTab, setActiveTab] = useState<TabId>(dateField);

  const handleTabClick = useCallback(
    (tab: TabId) => {
      setActiveTab(tab);
      onChange({ dateField: tab });
    },
    [onChange]
  );

  const handleModeChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      setMode(e.target.value as ModeId);
    },
    []
  );

  const handleSingleChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const value = e.target.value;
      onChange({ dateField: activeTab, dateFrom: value, dateTo: value });
    },
    [activeTab, onChange]
  );

  const handleFromChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      onChange({ dateField: activeTab, dateFrom: e.target.value });
    },
    [activeTab, onChange]
  );

  const handleToChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      onChange({ dateField: activeTab, dateTo: e.target.value });
    },
    [activeTab, onChange]
  );

  const handleClear = useCallback(() => {
    onChange({ dateField: activeTab, dateFrom: '', dateTo: '' });
  }, [activeTab, onChange]);

  const tabs: { id: TabId; label: string }[] = [
    { id: 'created_at', label: 'Created' },
    { id: 'updated_at', label: 'Updated' },
  ];

  const clearDisabled = !(dateFrom || dateTo);

  return (
    <section className="date-filter-sheet" role="dialog" aria-modal="true" aria-label="Filter by day">
      <div className="sheet-header">
        <h2 className="sheet-title">Date filter</h2>
        <button type="button" className="sheet-close" onClick={onClose} aria-label="Close">
          ×
        </button>
      </div>

      <div className="sheet-tabs" role="tablist" aria-label="Date field">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            className={`sheet-tab${activeTab === tab.id ? ' sheet-tab-active' : ''}`}
            onClick={() => handleTabClick(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div className="sheet-mode">
        <label className="sheet-mode-label">Mode</label>
        <div className="sheet-mode-toggle">
          <input
            id="mode-single"
            type="radio"
            name="date-mode"
            value="single"
            checked={mode === 'single'}
            onChange={handleModeChange}
          />
          <label htmlFor="mode-single">Single Date</label>
          <input
            id="mode-range"
            type="radio"
            name="date-mode"
            value="range"
            checked={mode === 'range'}
            onChange={handleModeChange}
          />
          <label htmlFor="mode-range">Date Range</label>
        </div>
      </div>

      <div className="sheet-date-inputs">
        {mode === 'single' ? (
          <>
            <label className="sheet-input-label" htmlFor="sheet-date-single">Date</label>
            <input
              id="sheet-date-single"
              type="date"
              className="sheet-date-input"
              value={dateFrom}
              onChange={handleSingleChange}
            />
          </>
        ) : (
          <>
            <label className="sheet-input-label" htmlFor="sheet-date-from">From</label>
            <input
              id="sheet-date-from"
              type="date"
              className="sheet-date-input"
              value={dateFrom}
              onChange={handleFromChange}
            />
            <label className="sheet-input-label" htmlFor="sheet-date-to">To</label>
            <input
              id="sheet-date-to"
              type="date"
              className="sheet-date-input"
              value={dateTo}
              onChange={handleToChange}
            />
          </>
        )}
      </div>

      <div className="sheet-actions">
        <button type="button" className="sheet-btn sheet-btn-clear" onClick={handleClear} disabled={clearDisabled}>
          Clear Dates
        </button>
        <button type="button" className="sheet-btn sheet-btn-close" onClick={onClose}>
          Close
        </button>
      </div>
    </section>
  );
}
