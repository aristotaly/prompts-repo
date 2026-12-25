import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';

import { DateFilterSheet } from '../components/DateFilterSheet';
import { SearchFilterBar } from '../components/SearchFilterBar';
import { CardQueryParams, FacetsResponse } from '../types/library';

const defaultParams: CardQueryParams = {};
const defaultFacets: FacetsResponse = { categories: ['Work', 'Personal'], tags: ['urgent', 'idea'] };

function renderSheet(props?: Partial<React.ComponentProps<typeof DateFilterSheet>>) {
  const onChange = vi.fn();
  const onClose = vi.fn();
  const baseProps = {
    dateField: 'created_at' as const,
    dateFrom: '',
    dateTo: '',
    onChange,
    onClose,
    ...props,
  };
  const utils = render(<DateFilterSheet {...baseProps} />);
  return { ...utils, onChange, onClose };
}

function renderBar(overrides?: Partial<React.ComponentProps<typeof SearchFilterBar>>) {
  const onParamsChange = vi.fn();
  const onReset = vi.fn();
  const onDensityChange = vi.fn();
  const onThemeToggle = vi.fn();
  const onNewCard = vi.fn();
  const searchInputRef = React.createRef<HTMLInputElement>();
  const baseProps = {
    searchInputRef,
    params: defaultParams,
    facets: defaultFacets,
    total: 0,
    density: 2,
    theme: 'dark' as const,
    onParamsChange,
    onReset,
    onDensityChange,
    onThemeToggle,
    onNewCard,
    ...overrides,
  };
  const utils = render(<SearchFilterBar {...baseProps} />);
  return { ...utils, onParamsChange, onReset, onDensityChange, onThemeToggle, onNewCard, searchInputRef };
}

describe('DateFilterSheet', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('switches Created/Updated tabs emit updated dateField', () => {
    const { onChange, getByRole } = renderSheet();

    fireEvent.click(getByRole('tab', { name: 'Updated' }));
    expect(onChange).toHaveBeenCalledWith({ dateField: 'updated_at' });
  });

  it('Single Date sets both dateFrom and dateTo', () => {
    const { onChange, getByLabelText } = renderSheet();

    fireEvent.change(getByLabelText('Date'), { target: { value: '2024-01-15' } });
    expect(onChange).toHaveBeenCalledWith({ dateField: 'created_at', dateFrom: '2024-01-15', dateTo: '2024-01-15' });
  });

  it('Date Range sets dateFrom and dateTo independently', () => {
    const { onChange, getByLabelText } = renderSheet({ dateField: 'updated_at' });

    // Switch to range mode
    fireEvent.click(screen.getByRole('radio', { name: 'Date Range' }));
    fireEvent.change(getByLabelText(/from/i), { target: { value: '2024-01-01' } });
    fireEvent.change(getByLabelText(/to/i), { target: { value: '2024-01-31' } });

    expect(onChange).toHaveBeenCalledWith({ dateField: 'updated_at', dateTo: '2024-01-31' });
    expect(onChange).toHaveBeenCalledWith({ dateField: 'updated_at', dateFrom: '2024-01-01' });
  });
});

describe('SearchFilterBar', () => {
  it('toggles multiple category pills and clears on reset', () => {
    const { onParamsChange, onReset, getByRole, getByText } = renderBar();

    fireEvent.click(getByRole('checkbox', { name: 'Work' }));
    fireEvent.click(getByRole('checkbox', { name: 'Personal' }));

    expect(onParamsChange).toHaveBeenCalledWith({ categories: ['Work', 'Personal'] });

    // Reset now lives in the Keep-style overflow menu inside the search pill
    fireEvent.click(getByRole('button', { name: 'More options' }));
    fireEvent.click(getByText('Reset'));
    expect(onReset).toHaveBeenCalled();
  });

  it('toggles multiple tag pills', () => {
    const { onParamsChange, getByRole } = renderBar();

    fireEvent.click(getByRole('checkbox', { name: 'urgent' }));
    fireEvent.click(getByRole('checkbox', { name: 'idea' }));

    expect(onParamsChange).toHaveBeenCalledWith({ tags: ['urgent', 'idea'] });
  });

  it('displays live result count', () => {
    const { getByText } = renderBar({ total: 42 });

    expect(getByText('42 results')).toBeInTheDocument();
  });

  it('search input has dir="auto"', () => {
    const { getByLabelText } = renderBar();

    const input = getByLabelText('Search');
    expect(input).toHaveAttribute('dir', 'auto');
  });
});
