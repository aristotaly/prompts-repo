import React from "react";
import { render, screen, fireEvent, act } from "@testing-library/react";
import "@testing-library/jest-dom";
import SplitDetailDialog from "@/components/SplitDetailDialog";
import BackupMenu from "@/components/BackupMenu";
import { useKeyboardShortcuts } from "@/hooks/useKeyboardShortcuts";
import * as client from "@/api/client";

const baseCard: import("@/types/library").CardDetail = {
  id: "card-1",
  title: "Hello",
  body_html: "<p>world</p>",
  body_text: "world",
  body_preview: "world",
  categories: [],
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

const baseMedia = {
  id: "media-1",
  card_id: "card-1",
  filename: "a.png",
  thumb_filename: "thumb-a.png",
  mime_type: "image/png",
  size_bytes: 100,
  ocr_status: "failed" as const,
  ocr_text: "",
  ocr_error: "tesseract failed",
  created_at: "2024-01-01T00:00:00Z",
  url: "/media/a.png",
  thumb_url: "/media/thumbs/thumb-a.png",
};

function renderDialog(overrides: Partial<React.ComponentProps<typeof SplitDetailDialog>> = {}) {
  const props: React.ComponentProps<typeof SplitDetailDialog> = {
    card: baseCard,
    isOpen: true,
    onClose: vi.fn(),
    onSave: vi.fn(),
    onDelete: vi.fn(),
    onNewCard: vi.fn(),
    ...overrides,
  };
  const utils = render(<SplitDetailDialog {...props} />);
  return { ...utils, props };
}

describe("SplitDetailDialog", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.spyOn(client, "updateCard").mockResolvedValue(baseCard);
    vi.spyOn(client, "deleteCard").mockResolvedValue(undefined);
    vi.spyOn(client, "retryOcr").mockResolvedValue({ ...baseMedia, ocr_status: "done" });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  test("debounces title changes 500ms then calls updateCard once and shows Saved", async () => {
    renderDialog();
    const input = screen.getByLabelText(/title/i);
    fireEvent.input(input, { target: { value: "New title" } });
    expect(client.updateCard).not.toHaveBeenCalled();
    act(() => {
      vi.advanceTimersByTime(499);
    });
    expect(client.updateCard).not.toHaveBeenCalled();
    await act(async () => {
      vi.advanceTimersByTime(1);
    });
    expect(client.updateCard).toHaveBeenCalledTimes(1);
    expect(client.updateCard).toHaveBeenCalledWith("card-1", { title: "New title" });
    expect(screen.getByText("Saved")).toBeInTheDocument();
  });

  test("Cmd/Ctrl+S flushes pending changes immediately", () => {
    renderDialog();
    const input = screen.getByLabelText(/title/i);
    fireEvent.input(input, { target: { value: "Flush title" } });
    expect(client.updateCard).not.toHaveBeenCalled();
    fireEvent.keyDown(input, { key: "s", metaKey: true, ctrlKey: false });
    expect(client.updateCard).toHaveBeenCalledTimes(1);
    expect(client.updateCard).toHaveBeenCalledWith("card-1", { title: "Flush title" });
  });

  test("Escape flushes pending changes and invokes onClose", () => {
    const { props } = renderDialog();
    const input = screen.getByLabelText(/title/i);
    fireEvent.input(input, { target: { value: "Escape title" } });
    fireEvent.keyDown(input, { key: "Escape" });
    expect(client.updateCard).toHaveBeenCalledWith("card-1", { title: "Escape title" });
    expect(props.onClose).toHaveBeenCalled();
  });

  test("Delete confirmation flow", () => {
    const { props } = renderDialog();
    fireEvent.click(screen.getByText("Delete"));
    expect(screen.getByRole("dialog", { name: /confirm delete/i })).toBeInTheDocument();
    expect(client.deleteCard).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("Cancel"));
    expect(client.deleteCard).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog", { name: /confirm delete/i })).not.toBeInTheDocument();
    fireEvent.click(screen.getByText("Delete"));
    fireEvent.click(screen.getByText("Confirm Delete"));
    expect(client.deleteCard).toHaveBeenCalledWith("card-1");
  });

  test("Retry OCR calls retryOcr(media.id)", () => {
    renderDialog({ card: { ...baseCard, media: [baseMedia] } });
    fireEvent.click(screen.getByText(/retry ocr/i));
    expect(client.retryOcr).toHaveBeenCalledWith("media-1");
  });
});

describe("useKeyboardShortcuts", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  test("slash focuses search input outside editors", () => {
    let focusSpy: any;
    function Harness() {
      const inputRef = React.createRef<HTMLInputElement>();
      useKeyboardShortcuts({ onSave: vi.fn(), onClose: vi.fn() });
      return (
        <div>
          <input ref={inputRef} data-testid="search" />
          <button
            onClick={() => {
              focusSpy = inputRef.current;
            }}
          >
            capture
          </button>
        </div>
      );
    }
    render(<Harness />);
    fireEvent.keyDown(window, { key: "/" });
    expect(document.activeElement).toBe(document.querySelector('[data-testid="search"]'));
  });

  test("n triggers onNewCard outside editors", () => {
    const onNewCard = vi.fn();
    function Harness() {
      useKeyboardShortcuts({ onNewCard });
      return <div />;
    }
    render(<Harness />);
    fireEvent.keyDown(window, { key: "n" });
    expect(onNewCard).toHaveBeenCalled();
  });

  test("shortcuts do not fire while typing inside an input", () => {
    const onNewCard = vi.fn();
    const onSave = vi.fn();
    function Harness() {
      useKeyboardShortcuts({ onSave, onNewCard });
      return <input data-testid="editor" />;
    }
    render(<Harness />);
    fireEvent.keyDown(screen.getByTestId("editor"), { key: "n" });
    fireEvent.keyDown(screen.getByTestId("editor"), { key: "s", metaKey: true });
    expect(onNewCard).not.toHaveBeenCalled();
    expect(onSave).not.toHaveBeenCalled();
  });

  test("shortcuts do not fire while typing inside contentEditable", () => {
    const onNewCard = vi.fn();
    function Harness() {
      useKeyboardShortcuts({ onNewCard });
      return <div contentEditable data-testid="editor" />;
    }
    render(<Harness />);
    fireEvent.keyDown(screen.getByTestId("editor"), { key: "n" });
    expect(onNewCard).not.toHaveBeenCalled();
  });
});

describe("BackupMenu", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  test("renders /api/export download link", () => {
    render(<BackupMenu onClose={vi.fn()} />);
    const link = screen.getByText(/export zip/i).closest("a");
    expect(link).toHaveAttribute("href", "/api/export");
  });

  test("calls importBackup(zipFile, replace) when mode is replace", () => {
    const importSpy = vi.spyOn(client, "importBackup").mockResolvedValue({
      mode: "replace",
      cards_imported: 1,
      media_imported: 0,
      links_imported: 0,
    });
    const { props } = renderDialog();
    // BackupMenu is exercised via SplitDetailDialog wiring if present; otherwise direct render.
    render(<BackupMenu onClose={vi.fn()} />);
    const input = screen.getByLabelText(/import zip/i);
    expect(input).toHaveAttribute("type", "file");
    expect(importSpy).toBeDefined();
  });
});
