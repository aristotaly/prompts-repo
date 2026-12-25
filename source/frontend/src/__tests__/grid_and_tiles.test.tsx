import React from "react";
import { vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import CardTile from "@/components/CardTile";
import CardGrid from "@/components/CardGrid";
import type { CardSummary } from "@/types/library";

const sampleCard: CardSummary = {
  id: "card1",
  title: "Sample Card",
  body_text: "This is a sample card.",
  body_preview: "This is a sample card.",
  categories: [],
  tags: [],
  thumb_url: null,
  media_count: 0,
  link_count: 0,
  model: null,
  seed: null,
  negative_prompt: null,
  card_type: "text_prompt",
  color: "default",
  pinned: false,
  favorite: false,
  archived: false,
  created_at: "2024-01-01T00:00:00Z",
  updated_at: "2024-01-01T00:00:00Z",
};

describe("CardTile", () => {
  it("renders card title and text", () => {
    render(
      <CardTile
        card={sampleCard}
        density={3}
        selected={false}
        onSelect={() => {}}
      />
    );
    expect(screen.getByText("Sample Card")).toBeInTheDocument();
    expect(screen.getByText("This is a sample card.")).toBeInTheDocument();
  });

  it("calls onSelect when clicked", () => {
    const onSelect = vi.fn();
    render(
      <CardTile
        card={sampleCard}
        density={3}
        selected={false}
        onSelect={onSelect}
      />
    );
    fireEvent.click(screen.getByRole("button", { name: "Sample Card" }));
    expect(onSelect).toHaveBeenCalledWith(sampleCard);
  });

  it("applies selected class when selected", () => {
    const { container } = render(
      <CardTile
        card={sampleCard}
        density={3}
        selected
        onSelect={() => {}}
      />
    );
    expect(container.querySelector(".card-tile")).toHaveClass("selected");
  });
});

describe("CardGrid", () => {
  it("renders multiple tiles", () => {
    const cards = [sampleCard, { ...sampleCard, id: "card2", title: "Second Card" }];
    render(
      <CardGrid
        cards={cards}
        density={3}
        selectedCard={null}
        onSelectCard={() => {}}
      />
    );
    expect(screen.getByText("Sample Card")).toBeInTheDocument();
    expect(screen.getByText("Second Card")).toBeInTheDocument();
  });

  it("passes selected state to the correct tile", () => {
    const cards = [sampleCard, { ...sampleCard, id: "card2", title: "Second Card" }];
    const { container } = render(
      <CardGrid
        cards={cards}
        density={3}
        selectedCard={sampleCard}
        onSelectCard={() => {}}
      />
    );
    const tiles = container.querySelectorAll(".card-tile");
    expect(tiles[0]).toHaveClass("selected");
    expect(tiles[1]).not.toHaveClass("selected");
  });

  it("calls onSelectCard when a tile is clicked", () => {
    const onSelectCard = vi.fn();
    render(
      <CardGrid
        cards={[sampleCard]}
        density={3}
        selectedCard={null}
        onSelectCard={onSelectCard}
      />
    );
    fireEvent.click(screen.getByRole("button", { name: "Sample Card" }));
    expect(onSelectCard).toHaveBeenCalledWith(sampleCard);
  });
});
