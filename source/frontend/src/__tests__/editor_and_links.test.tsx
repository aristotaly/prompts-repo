import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi, beforeEach } from "vitest";
import InlineMediaEditor from "@/components/InlineMediaEditor";
import ColorPicker from "@/components/ColorPicker";
import LinkPanel from "@/components/LinkPanel";
import type { MediaItem, CardLink } from "@/types/library";

vi.mock("@/api/client", () => ({
  uploadMedia: vi.fn(),
  addLink: vi.fn(),
  updateLink: vi.fn(),
  refetchLink: vi.fn(),
  deleteLink: vi.fn(),
}));

import { uploadMedia, addLink, updateLink, refetchLink, deleteLink } from "@/api/client";

const mockUploadMedia = uploadMedia as ReturnType<typeof vi.fn>;
const mockAddLink = addLink as ReturnType<typeof vi.fn>;
const mockUpdateLink = updateLink as ReturnType<typeof vi.fn>;
const mockRefetchLink = refetchLink as ReturnType<typeof vi.fn>;
const mockDeleteLink = deleteLink as ReturnType<typeof vi.fn>;

function createMockFile(type = "image/png"): File {
  return new File(["fake-image-data"], "test.png", { type });
}

function createMediaItem(id = "media-1"): MediaItem {
  return {
    id,
    card_id: "card-1",
    filename: "test.png",
    thumb_filename: "test_thumb.webp",
    url: `/media/${id}.png`,
    thumb_url: `/media/thumbs/${id}.webp`,
    mime_type: "image/png",
    size_bytes: 1234,
    ocr_status: "pending",
    ocr_text: "",
    ocr_error: null,
    created_at: "2025-01-01T00:00:00Z",
  };
}

function createLink(overrides: Partial<CardLink> = {}): CardLink {
  return {
    id: "link-1",
    card_id: "card-1",
    url: "https://example.com",
    title: "Example",
    extracted_text: "",
    fallback_notes: "",
    status: "extraction_failed" as const,
    error_message: "Extraction failed",
    source: "manual" as const,
    created_at: "2025-01-01T00:00:00Z",
    updated_at: "2025-01-01T00:00:00Z",
    ...overrides,
  };
}

class MockClipboardData {
  items: DataTransferItem[];
  private html = "";
  private text = "";

  constructor() {
    this.items = [];
  }

  setData(type: string, value: string) {
    if (type === "text/html") this.html = value;
    if (type === "text/plain") this.text = value;
  }

  getData(type: string): string {
    if (type === "text/html") return this.html;
    if (type === "text/plain") return this.text;
    return "";
  }
}

function createClipboardFileItem(file: File): DataTransferItem {
  return {
    kind: "file",
    type: file.type,
    getAsFile: () => file,
  } as unknown as DataTransferItem;
}

describe("InlineMediaEditor", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("has dir=auto on the contentEditable element", () => {
    const { container } = render(<InlineMediaEditor value="" onChange={() => {}} />);
    const editor = container.querySelector('[contenteditable="true"]');
    expect(editor).toBeTruthy();
    expect(editor?.getAttribute("dir")).toBe("auto");
  });

  it("pastes a PNG blob, calls uploadMedia, and inserts img with data-media-id", async () => {
    const file = createMockFile();
    mockUploadMedia.mockResolvedValue(createMediaItem());
    const onChange = vi.fn();
    const onMediaUploaded = vi.fn();

    const { container } = render(
      <InlineMediaEditor value="<p>before</p>" cardId="card-1" onChange={onChange} onMediaUploaded={onMediaUploaded} />
    );
    const editor = container.querySelector('[contenteditable="true"]') as HTMLDivElement;

    const clipboardData = new MockClipboardData();
    clipboardData.items.push(createClipboardFileItem(file));

    const pasteEvent = new Event("paste", { bubbles: true, cancelable: true }) as unknown as Event;
    Object.defineProperty(pasteEvent, "clipboardData", { value: clipboardData });
    fireEvent(editor, pasteEvent);

    await waitFor(() => {
      expect(mockUploadMedia).toHaveBeenCalledWith(file, "card-1");
    });

    await waitFor(() => {
      const img = editor.querySelector("img[data-media-id='media-1']");
      expect(img).toBeTruthy();
      expect(img?.getAttribute("src")).toBe("/media/media-1.png");
    });

    expect(onChange).toHaveBeenCalled();
    expect(onMediaUploaded).toHaveBeenCalledWith(expect.objectContaining({ id: "media-1" }));
  });

  it("file-picker insert calls uploadMedia and inserts img", async () => {
    const file = createMockFile();
    mockUploadMedia.mockResolvedValue(createMediaItem("media-picker"));
    const onChange = vi.fn();

    const { container } = render(<InlineMediaEditor value="" cardId="card-1" onChange={onChange} />);
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;

    fireEvent.change(fileInput, { target: { files: [file] } });

    await waitFor(() => {
      expect(mockUploadMedia).toHaveBeenCalledWith(file, "card-1");
    });

    const editor = container.querySelector('[contenteditable="true"]') as HTMLDivElement;
    await waitFor(() => {
      expect(editor.querySelector("img[data-media-id='media-picker']")).toBeTruthy();
    });
  });

  it("dropping a PNG file calls uploadMedia and inserts img", async () => {
    const file = createMockFile();
    mockUploadMedia.mockResolvedValue(createMediaItem("media-drop"));
    const onChange = vi.fn();

    const { container } = render(<InlineMediaEditor value="" cardId="card-1" onChange={onChange} />);
    const editor = container.querySelector('[contenteditable="true"]') as HTMLDivElement;

    const dataTransfer = {
      files: [file],
      items: [],
      types: ["Files"],
    } as unknown as DataTransfer;

    const dropEvent = new Event("drop", { bubbles: true, cancelable: true }) as unknown as Event;
    Object.defineProperty(dropEvent, "dataTransfer", { value: dataTransfer });
    fireEvent(editor, dropEvent);

    await waitFor(() => {
      expect(mockUploadMedia).toHaveBeenCalledWith(file, "card-1");
    });

    await waitFor(() => {
      expect(editor.querySelector("img[data-media-id='media-drop']")).toBeTruthy();
    });
  });

  it("strips onerror and script from pasted HTML", async () => {
    const clipboardData = new MockClipboardData();
    clipboardData.setData("text/html", `<img src="x" onerror="alert(1)"><script>alert(2)</script><p>safe</p>`);
    clipboardData.setData("text/plain", "safe");

    const onChange = vi.fn();
    const { container } = render(<InlineMediaEditor value="" onChange={onChange} />);
    const editor = container.querySelector('[contenteditable="true"]') as HTMLDivElement;

    const pasteEvent = new Event("paste", { bubbles: true, cancelable: true }) as unknown as Event;
    Object.defineProperty(pasteEvent, "clipboardData", { value: clipboardData });
    fireEvent(editor, pasteEvent);

    await waitFor(() => {
      expect(editor.querySelector("script")).toBeNull();
      const img = editor.querySelector("img");
      expect(img).toBeTruthy();
      expect(img?.getAttribute("onerror")).toBeNull();
      expect(editor.textContent).toContain("safe");
    });
  });
});

describe("ColorPicker", () => {
  it("calls onChange with the selected color", async () => {
    const onChange = vi.fn();
    render(<ColorPicker value="default" onChange={onChange} />);

    const coralButton = screen.getByRole("button", { name: "Color coral" });
    await userEvent.click(coralButton);
    expect(onChange).toHaveBeenCalledWith("coral");
  });

  it("marks the active color with aria-pressed", () => {
    render(<ColorPicker value="mint" onChange={() => {}} />);
    const mintButton = screen.getByRole("button", { name: "Color mint" });
    expect(mintButton.getAttribute("aria-pressed")).toBe("true");
  });
});

describe("LinkPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("saves fallback_notes via updateLink", async () => {
    const link = createLink({ fallback_notes: "old notes" });
    const updatedLink = createLink({ fallback_notes: "new notes" });
    mockUpdateLink.mockResolvedValue(updatedLink);

    const onLinksChanged = vi.fn();
    render(<LinkPanel cardId="card-1" links={[link]} onLinksChanged={onLinksChanged} />);

    const notesDisplay = screen.getByText("old notes");
    await userEvent.click(notesDisplay);

    const textarea = screen.getByLabelText("Fallback notes");
    await userEvent.clear(textarea);
    await userEvent.type(textarea, "new notes");

    const saveButton = screen.getByRole("button", { name: /Save/i });
    await userEvent.click(saveButton);

    await waitFor(() => {
      expect(mockUpdateLink).toHaveBeenCalledWith("link-1", { fallback_notes: "new notes" });
    });
    expect(onLinksChanged).toHaveBeenCalled();
  });

  it("triggers refetchLink when Re-fetch is clicked", async () => {
    const link = createLink();
    const refetchedLink = createLink({ status: "done" as const, error_message: null });
    mockRefetchLink.mockResolvedValue(refetchedLink);

    const onLinksChanged = vi.fn();
    render(<LinkPanel cardId="card-1" links={[link]} onLinksChanged={onLinksChanged} />);

    const refetchButton = screen.getByRole("button", { name: /Re-fetch/i });
    await userEvent.click(refetchButton);

    await waitFor(() => {
      expect(mockRefetchLink).toHaveBeenCalledWith("link-1");
    });
    expect(onLinksChanged).toHaveBeenCalled();
  });

  it("adds a new link", async () => {
    const newLink = createLink({ id: "link-new", url: "https://new.example.com" });
    mockAddLink.mockResolvedValue(newLink);

    const onLinksChanged = vi.fn();
    render(<LinkPanel cardId="card-1" links={[]} onLinksChanged={onLinksChanged} />);

    const input = screen.getByLabelText("Link URL");
    await userEvent.type(input, "https://new.example.com");
    await userEvent.click(screen.getByRole("button", { name: /Add/i }));

    await waitFor(() => {
      expect(mockAddLink).toHaveBeenCalledWith("card-1", { url: "https://new.example.com" });
    });
    expect(onLinksChanged).toHaveBeenCalled();
  });
});
