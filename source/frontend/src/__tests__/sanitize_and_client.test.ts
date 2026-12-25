import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { sanitizeHtml } from "@/utils/sanitize";
import {
  fetchHealth,
  fetchFacets,
  fetchCards,
  fetchCard,
  createCard,
  updateCard,
  deleteCard,
  uploadMedia,
  retryOcr,
  addLink,
  updateLink,
  refetchLink,
  deleteLink,
  importBackup,
} from "@/api/client";

describe("sanitizeHtml (DOMPurify XSS parity)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("strips <script> and onerror, keeps allowed tags/attrs", () => {
    const dirty = `<script>alert(1)</script><p>Hello</p><img src="/media/a.png" data-media-id="a" onerror="bad()">`;
    const clean = sanitizeHtml(dirty);
    expect(clean).not.toContain("<script");
    expect(clean).not.toContain("onerror");
    expect(clean).toContain('<img src="/media/a.png" data-media-id="a"');
  });

  it("drops javascript: href on <a>", () => {
    const dirty = `<a href="javascript:alert(1)">click</a>`;
    const clean = sanitizeHtml(dirty);
    expect(clean).toContain("<a");
    expect(clean).not.toContain("javascript:");
  });

  it("adds rel=noopener noreferrer to https links", () => {
    const dirty = `<a href="https://example.com">link</a>`;
    const clean = sanitizeHtml(dirty);
    expect(clean).toContain('rel="noopener noreferrer"');
  });

  it("strips arbitrary data-* attributes", () => {
    const dirty = `<div data-evil="x">ok</div>`;
    const clean = sanitizeHtml(dirty);
    expect(clean).not.toContain("data-evil");
    expect(clean).toContain("ok");
  });
});

describe("client.ts parameter locations", () => {
  const baseURL = "http://testserver";
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  async function okJson(body: unknown, status = 200) {
    const res = new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
    fetchMock.mockResolvedValue(res);
    return res;
  }

  async function okEmpty(status = 204) {
    const res = new Response(null, { status });
    fetchMock.mockResolvedValue(res);
    return res;
  }

  function lastRequest(): { url: string; method: string; body?: unknown; formData?: FormData } {
    const call = fetchMock.mock.calls[fetchMock.mock.calls.length - 1];
    const input: string | URL | Request = call[0];
    const init: RequestInit = call[1] ?? {};
    const url = input instanceof URL ? input.href : String(input);
    let body: unknown = undefined;
    let formData: FormData | undefined;
    if (init.body instanceof FormData) {
      formData = init.body;
    } else if (init.body !== undefined) {
      try { body = JSON.parse(String(init.body)); } catch { body = String(init.body); }
    }
    return { url, method: init.method ?? "GET", body, formData };
  }

  it("fetchHealth uses GET /api/health", async () => {
    await okJson({ status: "ok", db: "ok", tesseract_available: true });
    await fetchHealth();
    const req = lastRequest();
    expect(req.url).toContain("/api/health");
    expect(req.method).toBe("GET");
  });

  it("fetchFacets uses GET /api/facets", async () => {
    await okJson({ categories: [], tags: [] });
    await fetchFacets();
    const req = lastRequest();
    expect(req.url).toContain("/api/facets");
    expect(req.method).toBe("GET");
  });

  it("fetchCards sends all filter params in query string", async () => {
    await okJson({ items: [], total: 0 });
    await fetchCards({
      q: "hello",
      categories: ["sci-fi"],
      tags: ["prompt"],
      archived: true,
      favorite: false,
      date_field: "created_at",
      date_from: "2024-01-01",
      date_to: "2024-12-31",
      sort: "created_desc",
    });
    const req = lastRequest();
    const u = new URL(req.url);
    expect(u.pathname).toBe("/api/cards");
    expect(u.searchParams.get("q")).toBe("hello");
    expect(u.searchParams.get("categories")).toBe("sci-fi");
    expect(u.searchParams.get("tags")).toBe("prompt");
    expect(u.searchParams.get("archived")).toBe("1");
    expect(u.searchParams.get("favorite")).toBe("0");
    expect(u.searchParams.get("date_field")).toBe("created_at");
    expect(u.searchParams.get("date_from")).toBe("2024-01-01");
    expect(u.searchParams.get("date_to")).toBe("2024-12-31");
    expect(u.searchParams.get("sort")).toBe("created_desc");
  });

  it("fetchCard uses path param id", async () => {
    await okJson({ id: "c1", title: "T" });
    await fetchCard("c1");
    const req = lastRequest();
    expect(req.url).toContain("/api/cards/c1");
    expect(req.method).toBe("GET");
  });

  it("createCard POSTs JSON body to /api/cards", async () => {
    await okJson({ id: "c1" }, 201);
    await createCard({ title: "New Card" });
    const req = lastRequest();
    expect(new URL(req.url, baseURL).pathname).toBe("/api/cards");
    expect(req.method).toBe("POST");
    expect(req.body).toEqual({ title: "New Card" });
  });

  it("updateCard PATCHes JSON body to /api/cards/{id}", async () => {
    await okJson({ id: "c1", title: "Updated" });
    await updateCard("c1", { title: "Updated" });
    const req = lastRequest();
    expect(req.url).toContain("/api/cards/c1");
    expect(req.method).toBe("PATCH");
    expect(req.body).toEqual({ title: "Updated" });
  });

  it("deleteCard DELETEs /api/cards/{id}", async () => {
    await okEmpty(204);
    await deleteCard("c1");
    const req = lastRequest();
    expect(req.url).toContain("/api/cards/c1");
    expect(req.method).toBe("DELETE");
  });

  it("uploadMedia posts FormData with file + card_id", async () => {
    await okJson({ id: "m1" }, 201);
    const file = new File(["bits"], "a.png", { type: "image/png" });
    await uploadMedia(file, "c1");
    const req = lastRequest();
    expect(new URL(req.url, baseURL).pathname).toBe("/api/media");
    expect(req.method).toBe("POST");
    expect(req.formData).toBeInstanceOf(FormData);
    expect(req.formData!.get("file")).toBe(file);
    expect(req.formData!.get("card_id")).toBe("c1");
  });

  it("uploadMedia omits card_id when not provided", async () => {
    await okJson({ id: "m1" }, 201);
    const file = new File(["bits"], "a.png", { type: "image/png" });
    await uploadMedia(file);
    const req = lastRequest();
    expect(req.formData!.get("card_id")).toBeNull();
  });

  it("retryOcr POSTs /api/media/{id}/retry-ocr", async () => {
    await okJson({ id: "m1" });
    await retryOcr("m1");
    const req = lastRequest();
    expect(req.url).toContain("/api/media/m1/retry-ocr");
    expect(req.method).toBe("POST");
  });

  it("addLink POSTs JSON body to /api/cards/{id}/links", async () => {
    await okJson({ id: "l1", url: "https://example.com" }, 201);
    await addLink("c1", { url: "https://example.com" });
    const req = lastRequest();
    expect(req.url).toContain("/api/cards/c1/links");
    expect(req.method).toBe("POST");
    expect(req.body).toEqual({ url: "https://example.com" });
  });

  it("updateLink PATCHes JSON body to /api/links/{id}", async () => {
    await okJson({ id: "l1", title: "T" });
    await updateLink("l1", { title: "T" });
    const req = lastRequest();
    expect(req.url).toContain("/api/links/l1");
    expect(req.method).toBe("PATCH");
    expect(req.body).toEqual({ title: "T" });
  });

  it("refetchLink POSTs /api/links/{id}/refetch", async () => {
    await okJson({ id: "l1" });
    await refetchLink("l1");
    const req = lastRequest();
    expect(req.url).toContain("/api/links/l1/refetch");
    expect(req.method).toBe("POST");
  });

  it("deleteLink DELETEs /api/links/{id}", async () => {
    await okEmpty(204);
    await deleteLink("l1");
    const req = lastRequest();
    expect(req.url).toContain("/api/links/l1");
    expect(req.method).toBe("DELETE");
  });

  it("importBackup puts mode in query string and file in FormData", async () => {
    await okJson({ mode: "merge", cards_imported: 0, media_imported: 0, links_imported: 0 });
    const file = new File(["zip"], "backup.zip", { type: "application/zip" });
    await importBackup(file, "replace");
    const req = lastRequest();
    const u = new URL(req.url);
    expect(u.pathname).toBe("/api/import");
    expect(u.searchParams.get("mode")).toBe("replace");
    expect(req.method).toBe("POST");
    expect(req.formData).toBeInstanceOf(FormData);
    expect(req.formData!.get("file")).toBe(file);
  });
});
