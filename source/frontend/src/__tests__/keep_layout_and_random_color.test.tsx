import React, { createRef } from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import "@testing-library/jest-dom";
import { SearchFilterBar } from "@/components/SearchFilterBar";
import QuickCapture, { type QuickCaptureRef } from "@/components/QuickCapture";
import CardGrid, { computeColumnCount } from "@/components/CardGrid";
import type { CardSummary } from "@/types/library";

function renderBar() {
  const searchInputRef = createRef<HTMLInputElement>();
  return render(
    <SearchFilterBar
      searchInputRef={searchInputRef}
      params={{ archived: false, sort: "updated_desc" }}
      facets={{ categories: [], tags: [] }}
      total={0}
      density={3}
      theme="dark"
      onParamsChange={() => {}}
      onReset={() => {}}
      onDensityChange={() => {}}
      onThemeToggle={() => {}}
      onNewCard={() => {}}
    />
  );
}

const TINTED = ["coral", "peach", "sand", "mint", "sage", "fog", "storm", "dusk"];

function composerBg(): string {
  return (screen.getByTestId("quick-capture") as HTMLElement).style.backgroundColor;
}

describe("Random color for new cards", () => {
  beforeEach(() => localStorage.clear());

  it("toggle lives in the overflow menu, defaults off and persists", () => {
    renderBar();
    expect(screen.queryByRole("menuitemcheckbox", { name: "Random color for new cards" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "More options" }));
    const toggle = screen.getByRole("menuitemcheckbox", { name: "Random color for new cards" });
    expect(toggle).toHaveAttribute("aria-checked", "false");
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-checked", "true");
    expect(localStorage.getItem("pml_random_color")).toBe("1");
    fireEvent.click(toggle);
    expect(localStorage.getItem("pml_random_color")).toBe("0");
  });

  it("new note starts default when off", () => {
    render(<QuickCapture />);
    fireEvent.click(screen.getByRole("button", { name: "Take a note..." }));
    expect(composerBg()).toBe("");
  });

  it("new note gets a random tinted color when on", () => {
    localStorage.setItem("pml_random_color", "1");
    const ref = createRef<QuickCaptureRef>();
    render(<QuickCapture ref={ref} />);
    fireEvent.click(screen.getByRole("button", { name: "Take a note..." }));
    const bg = composerBg();
    expect(TINTED.some((c) => bg === `var(--tint-${c})`)).toBe(true);
  });
});

describe("Keep masonry columns", () => {
  it("uses 2 columns on phones in grid view and 1 in list view", () => {
    expect(computeColumnCount(3, 412, 396)).toBe(2);
    expect(computeColumnCount(2, 412, 396)).toBe(1);
  });
  it("uses multiple ~240px columns on desktop", () => {
    expect(computeColumnCount(3, 1440, 1232)).toBe(4);
    expect(computeColumnCount(2, 1440, 1232)).toBe(1);
  });
  it("renders pinned and other cards", () => {
    const mk = (id: string, pinned: boolean): CardSummary => ({
      id, title: id, body_text: "x", body_preview: "x", card_type: "general", color: "default",
      pinned, favorite: false, archived: false, categories: [], tags: [], thumb_url: null,
      media_count: 0, link_count: 0, model: null, seed: null, negative_prompt: null,
      created_at: "", updated_at: "",
    });
    const { container } = render(
      <CardGrid cards={[mk("a", true), mk("b", true), mk("c", false)]} density={3} selectedCard={null} onSelectCard={() => {}} />
    );
    expect(container.querySelectorAll(".card-tile")).toHaveLength(3);
    expect(screen.getByRole("heading", { name: "Pinned" })).toBeInTheDocument();
  });
});
