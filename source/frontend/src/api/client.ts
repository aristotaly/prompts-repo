// Relative-URL API client per SPEC_API.md Section 3.
// No hardcoded hostnames/ports — all paths start with "/api".

import type {
  CardCreate,
  CardDetail,
  CardListResponse,
  CardUpdate,
  CardQueryParams,
  FacetsResponse,
  HealthResponse,
  ImportResponse,
  MediaItem,
  CardLink,
  LinkCreate,
  LinkUpdate,
} from "@/types/library";

export type { CardQueryParams, CardDetail, CardSummary, CardLink, MediaItem } from "@/types/library";

class ApiError extends Error {
  status: number;
  detail: string | null;

  constructor(status: number, message: string, detail: string | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail: string | null = null;
    let message = `Request failed with status ${res.status}`;
    try {
      const body = (await res.json()) as { detail?: string; message?: string };
      detail = body.detail ?? body.message ?? null;
      message = detail ?? message;
    } catch {
      // ignore JSON parse errors; use status fallback
    }
    throw new ApiError(res.status, message, detail);
  }
  if (res.status === 204) return undefined as unknown as T;
  return (await res.json()) as T;
}

function buildUrl(path: string, query?: Record<string, string | number | boolean | undefined | null>): string {
  const url = new URL(path, window.location.origin);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.append(key, String(value));
      }
    }
  }
  return url.href;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return handleResponse<HealthResponse>(await fetch(buildUrl("/api/health")));
}

export async function fetchFacets(): Promise<FacetsResponse> {
  return handleResponse<FacetsResponse>(await fetch(buildUrl("/api/facets")));
}

export async function fetchCards(params: CardQueryParams): Promise<CardListResponse> {
  const query: Record<string, string | number | boolean | undefined> = {};
  if (params.q !== undefined) query.q = params.q;
  if (params.categories && params.categories.length > 0) query.categories = params.categories.join(",");
  if (params.tags && params.tags.length > 0) query.tags = params.tags.join(",");
  if (params.archived !== undefined) query.archived = params.archived ? 1 : 0;
  if (params.favorite !== undefined) query.favorite = params.favorite ? 1 : 0;
  if (params.date_field !== undefined) query.date_field = params.date_field;
  const dateFrom = params.date_from ?? params.dateFrom;
  const dateTo = params.date_to ?? params.dateTo;
  if (dateFrom !== undefined) query.date_from = dateFrom;
  if (dateTo !== undefined) query.date_to = dateTo;
  if (params.sort !== undefined) query.sort = params.sort;
  return handleResponse<CardListResponse>(await fetch(buildUrl("/api/cards", query)));
}

export async function fetchCard(id: string): Promise<CardDetail> {
  return handleResponse<CardDetail>(await fetch(buildUrl(`/api/cards/${encodeURIComponent(id)}`)));
}

export async function createCard(payload: CardCreate): Promise<CardDetail> {
  return handleResponse<CardDetail>(
    await fetch(buildUrl("/api/cards"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
  );
}

export async function updateCard(id: string, payload: CardUpdate): Promise<CardDetail> {
  return handleResponse<CardDetail>(
    await fetch(buildUrl(`/api/cards/${encodeURIComponent(id)}`), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
  );
}

export async function deleteCard(id: string): Promise<void> {
  await handleResponse<void>(
    await fetch(buildUrl(`/api/cards/${encodeURIComponent(id)}`), { method: "DELETE" })
  );
}

export async function uploadMedia(file: File, cardId?: string): Promise<MediaItem> {
  const formData = new FormData();
  // Always send a filename + content type: pasted blobs on Android may have no name.
  if (file.name && file.name.trim()) {
    formData.append("file", file);
  } else {
    formData.append("file", file, `pasted-${Date.now()}.png`);
  }
  if (cardId !== undefined && cardId !== null && cardId !== "") {
    formData.append("card_id", cardId);
  }
  return handleResponse<MediaItem>(await fetch(buildUrl("/api/media"), { method: "POST", body: formData }));
}

export async function retryOcr(mediaId: string): Promise<MediaItem> {
  return handleResponse<MediaItem>(
    await fetch(buildUrl(`/api/media/${encodeURIComponent(mediaId)}/retry-ocr`), { method: "POST" })
  );
}

export async function addLink(cardId: string, payload: LinkCreate): Promise<CardLink> {
  return handleResponse<CardLink>(
    await fetch(buildUrl(`/api/cards/${encodeURIComponent(cardId)}/links`), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
  );
}

export async function updateLink(linkId: string, payload: LinkUpdate): Promise<CardLink> {
  return handleResponse<CardLink>(
    await fetch(buildUrl(`/api/links/${encodeURIComponent(linkId)}`), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
  );
}

export async function refetchLink(linkId: string): Promise<CardLink> {
  return handleResponse<CardLink>(
    await fetch(buildUrl(`/api/links/${encodeURIComponent(linkId)}/refetch`), { method: "POST" })
  );
}

export async function deleteLink(linkId: string): Promise<void> {
  await handleResponse<void>(
    await fetch(buildUrl(`/api/links/${encodeURIComponent(linkId)}`), { method: "DELETE" })
  );
}

export async function importBackup(file: File, mode: "merge" | "replace" = "merge"): Promise<ImportResponse> {
  const formData = new FormData();
  formData.append("file", file);
  return handleResponse<ImportResponse>(
    await fetch(buildUrl(`/api/import?mode=${encodeURIComponent(mode)}`), { method: "POST", body: formData })
  );
}
