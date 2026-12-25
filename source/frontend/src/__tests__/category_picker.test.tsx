import React, { useState } from "react";
import { render, screen, fireEvent, within, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom";
import CategoryPicker from "@/components/CategoryPicker";
import QuickCapture from "@/components/QuickCapture";
import SplitDetailDialog from "@/components/SplitDetailDialog";
import * as client from "@/api/client";
import type { CardDetail } from "@/types/library";

function Harness({ options, initial = [], onChangeSpy }: { options: string[]; initial?: string[]; onChangeSpy?: (v: string[]) => void }) {
  const [value, setValue] = useState<string[]>(initial);
  return (
    <CategoryPicker
      value={value}
      options={options}
      onChange={(v) => {
        setValue(v);
        onChangeSpy?.(v);
      }}
    />
  );
}

const baseCard: CardDetail = {
  id: "card-1",
  title: "Hello",
  body_html: "<p>world</p>",
  body_text: "world",
  body_preview: "world",
  categories: ["Work"],
  tags: [],
  thumb_url: null,
  media_count: 0,
  link_count: 0,
  card_type: "general",
  color: "default",
  pinned: false,
  favorite: false,
  archived: false,
  model: null,
  seed: null,
  negative_prompt: null,
  created_at: "2024-01-01T00:00:00Z",
  updated_at: "2024-01-01T00:00:00Z",
  media: [],
  links: [],
};

describe("CategoryPicker", () => {
  beforeEach(() => localStorage.clear());

  test("shows 'No categories yet' and the + create option when none exist, and + creates and selects", () => {
    const spy = vi.fn();
    render(<Harness options={[]} onChangeSpy={spy} />);
    expect(screen.queryByText("No categories yet")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Categories" }));
    expect(screen.getByText("No categories yet")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /create new category/i }));
    const input = screen.getByLabelText("New category name");
    fireEvent.change(input, { target: { value: "portraits" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(spy).toHaveBeenLastCalledWith(["portraits"]);
    // created category now appears in the list, checked
    const opt = screen.getByRole("option", { name: /portraits/ });
    expect(opt).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByText("No categories yet")).not.toBeInTheDocument();
    // and as a removable pill
    expect(screen.getByRole("button", { name: "Remove category portraits" })).toBeInTheDocument();
  });

  test("selects and deselects existing categories (multiple)", () => {
    const spy = vi.fn();
    render(<Harness options={["Work", "Personal", "Art"]} onChangeSpy={spy} />);
    fireEvent.click(screen.getByRole("button", { name: "Categories" }));
    const list = screen.getByRole("listbox");
    expect(within(list).getAllByRole("option")).toHaveLength(3);
    fireEvent.click(within(list).getByRole("option", { name: /Work/ }));
    fireEvent.click(within(list).getByRole("option", { name: /Art/ }));
    expect(spy).toHaveBeenLastCalledWith(["Work", "Art"]);
    fireEvent.click(within(list).getByRole("option", { name: /Work/ }));
    expect(spy).toHaveBeenLastCalledWith(["Art"]);
  });

  test("pill x removes a selected category", () => {
    const spy = vi.fn();
    render(<Harness options={["Work", "Art"]} initial={["Work", "Art"]} onChangeSpy={spy} />);
    fireEvent.click(screen.getByRole("button", { name: "Remove category Work" }));
    expect(spy).toHaveBeenLastCalledWith(["Art"]);
  });

  test("creating a duplicate name (case-insensitive) just selects the existing one", () => {
    const spy = vi.fn();
    render(<Harness options={["Work"]} onChangeSpy={spy} />);
    fireEvent.click(screen.getByRole("button", { name: "Categories" }));
    fireEvent.click(screen.getByRole("button", { name: /create new category/i }));
    fireEvent.change(screen.getByLabelText("New category name"), { target: { value: "work" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(spy).toHaveBeenLastCalledWith(["Work"]);
    expect(screen.getAllByRole("option")).toHaveLength(1);
  });

  test("Escape and outside click close the dropdown", () => {
    render(<Harness options={["Work"]} />);
    fireEvent.click(screen.getByRole("button", { name: "Categories" }));
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Categories" }));
    expect(screen.getByRole("listbox")).toBeInTheDocument();
    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  test("a created category is remembered for other pickers", () => {
    const { unmount } = render(<Harness options={[]} />);
    fireEvent.click(screen.getByRole("button", { name: "Categories" }));
    fireEvent.click(screen.getByRole("button", { name: /create new category/i }));
    fireEvent.change(screen.getByLabelText("New category name"), { target: { value: "drafts" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    unmount();
    render(<Harness options={[]} />);
    fireEvent.click(screen.getByRole("button", { name: "Categories" }));
    expect(screen.getByRole("option", { name: /drafts/ })).toBeInTheDocument();
  });
});

describe("Category dropdown in composer and detail dialog", () => {
  beforeEach(() => localStorage.clear());
  afterEach(() => vi.restoreAllMocks());

  test("composer saves a card with categories chosen from the dropdown", async () => {
    const createSpy = vi.spyOn(client, "createCard").mockResolvedValue(baseCard);
    render(<QuickCapture availableCategories={["Work", "Art"]} />);
    fireEvent.click(screen.getByRole("button", { name: "Take a note..." }));
    expect(screen.queryByPlaceholderText("Categories (comma separated)")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("New note title"), { target: { value: "My note" } });
    fireEvent.click(screen.getByRole("button", { name: "New note categories" }));
    fireEvent.click(screen.getByRole("option", { name: /Art/ }));
    // clicking inside the portaled menu must not save/collapse the composer
    fireEvent.mouseDown(screen.getByRole("option", { name: /Work/ }));
    expect(createSpy).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("option", { name: /Work/ }));
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => expect(createSpy).toHaveBeenCalledTimes(1));
    expect(createSpy.mock.calls[0][0].categories).toEqual(["Art", "Work"]);
  });

  test("detail dialog autosaves categories chosen from the dropdown", async () => {
    vi.useFakeTimers();
    const updateSpy = vi.spyOn(client, "updateCard").mockResolvedValue(baseCard);
    render(
      <SplitDetailDialog
        card={baseCard}
        open
        onClose={vi.fn()}
        availableCategories={["Work", "Art", "Personal"]}
      />
    );
    expect(screen.queryByPlaceholderText("Categories (comma separated)")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove category Work" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Categories" }));
    expect(screen.getByRole("option", { name: /Work/ })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("option", { name: /Personal/ }));
    await vi.advanceTimersByTimeAsync(600);
    expect(updateSpy).toHaveBeenCalledWith("card-1", { categories: ["Work", "Personal"] });
    vi.useRealTimers();
  });
});
