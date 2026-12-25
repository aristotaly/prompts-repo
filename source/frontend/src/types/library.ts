export type CardType = "general" | "text_prompt" | "image_prompt" | "link" | "image";
export type CardColor = "default" | "coral" | "peach" | "sand" | "mint" | "sage" | "fog" | "storm" | "dusk";
export type OcrStatus = "pending" | "done" | "failed";
export type LinkStatus = "pending" | "done" | "extraction_failed";
export type LinkSource = "manual" | "auto";
export type SortOption = "updated_desc" | "created_desc" | "created_asc" | "title_asc";
export type DateField = "created_at" | "updated_at";
export type ImportMode = "merge" | "replace";

export const CARD_COLORS: CardColor[] = ["default", "coral", "peach", "sand", "mint", "sage", "fog", "storm", "dusk"];

export interface MediaItem {
  id: string;
  card_id: string | null;
  filename: string;
  thumb_filename: string;
  url: string;
  thumb_url: string;
  mime_type: string;
  size_bytes: number;
  ocr_status: OcrStatus;
  ocr_text: string;
  ocr_error: string | null;
  created_at: string;
}

export interface CardLink {
  id: string;
  card_id: string;
  url: string;
  title: string;
  extracted_text: string;
  fallback_notes: string;
  status: LinkStatus;
  error_message: string | null;
  source: LinkSource;
  created_at: string;
  updated_at: string;
}

export interface CardSummary {
  id: string;
  title: string;
  body_text: string;
  body_preview: string;
  card_type: CardType;
  color: CardColor;
  pinned: boolean;
  favorite: boolean;
  archived: boolean;
  categories: string[];
  tags: string[];
  thumb_url: string | null;
  media_count: number;
  link_count: number;
  model: string | null;
  seed: string | null;
  negative_prompt: string | null;
  created_at: string;
  updated_at: string;
}

export interface CardDetail extends CardSummary {
  body_html: string;
  media: MediaItem[];
  links: CardLink[];
}

export interface CardCreate {
  title?: string;
  body_html?: string;
  card_type?: CardType;
  color?: CardColor;
  pinned?: boolean;
  favorite?: boolean;
  archived?: boolean;
  model?: string | null;
  seed?: string | null;
  negative_prompt?: string | null;
  categories?: string[];
  tags?: string[];
}

export interface CardUpdate {
  title?: string;
  body_html?: string;
  card_type?: CardType;
  color?: CardColor;
  pinned?: boolean;
  favorite?: boolean;
  archived?: boolean;
  model?: string | null;
  seed?: string | null;
  negative_prompt?: string | null;
  categories?: string[];
  tags?: string[];
}

export interface CardListResponse {
  items: CardSummary[];
  total: number;
}

export interface FacetsResponse {
  categories: string[];
  tags: string[];
}

export interface ImportResponse {
  mode: ImportMode;
  cards_imported: number;
  media_imported: number;
  links_imported: number;
}

export interface HealthResponse {
  status: "ok";
  db: "ok";
  tesseract_available: boolean;
}

export interface CardQueryParams {
  q?: string;
  categories?: string[];
  tags?: string[];
  archived?: boolean;
  favorite?: boolean;
  date_field?: DateField;
  date_from?: string;
  date_to?: string;
  /** Camel-case aliases used by SearchFilterBar / DateFilterSheet. */
  dateFrom?: string;
  dateTo?: string;
  sort?: SortOption;
}

export interface LinkCreate {
  url: string;
}

export interface LinkUpdate {
  title?: string;
  fallback_notes?: string;
}
