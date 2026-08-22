// Mirrors backend/app/schemas.py - the JSON the API returns.

export type ReportStatus = "uploaded" | "processing" | "done" | "failed";
export type PageStatus = "pending" | "extracting" | "extracted" | "failed";
export type PageKind = "digital" | "scanned";

export interface Report {
  id: string;
  filename: string;
  mime_type: string;
  byte_size: number;
  sha256: string;
  status: ReportStatus;
  page_count: number | null;
  error: string | null;
  created_at: string;
}

export interface Page {
  id: string;
  page_index: number; // 0-based
  kind: PageKind;
  width: number | null; // rendered PNG pixels
  height: number | null;
  text_chars: number | null;
  status: PageStatus;
}

export interface ReportDetail extends Report {
  pages: Page[];
}

export interface ExtractQueued {
  report_id: string;
  queued_pages: number;
}

export interface Item {
  item_index: number;
  kind: string;
  name: string;
  value: string | null;
  unit: string | null;
  ref_low: string | null;
  ref_high: string | null;
  box: [number, number, number, number]; // x0,y0,x1,y1 in 0-1000 of the page image
  confidence: number | null;
  raw_text: string | null;
  loinc_code: string | null;
}

export interface PageItems {
  page_id: string;
  page_index: number;
  engine: string; // "pdftext" (text layer) | "gemini" | "stub" ...
  model_id: string;
  prompt_version: string;
  cached: boolean;
  extracted_at: string;
  items: Item[];
}
