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

// -- prediction & precaution layer + vitals ---------------------------------

export interface Profile {
  birth_year: number | null;
  sex: "male" | "female" | null;
  height_cm: number | null;
  weight_kg: number | null;
  waist_cm: number | null;
  smoker: boolean | null;
  diabetes: boolean | null;
  bp_medication: boolean | null;
  high_glucose_history: boolean | null;
  physical_activity: boolean | null;
  vegetables_daily: boolean | null;
  family_diabetes: "none" | "second_degree" | "first_degree" | null;
  updated_at?: string | null;
}

export type Band = "no_action" | "watch" | "discuss";

export interface Prediction {
  condition: "blood_sugar" | "heart" | "blood_pressure";
  status: "computed" | "insufficient" | "not_applicable";
  band: Band | null;
  model_id: string;
  model_version: string;
  drivers: Array<{ name: string; value: string | number; at?: string; latest?: number }>;
  missing: string[];
  computed_at: string;
}

export type VitalKind = "bp" | "glucose" | "weight" | "pulse";

export interface Vital {
  id: string;
  kind: VitalKind;
  value: number;
  value2: number | null; // BP diastolic
  unit: string | null;
  source: "manual" | "voice";
  note: string | null;
  measured_at: string;
}

export interface VitalIn {
  kind: VitalKind;
  value: number;
  value2?: number | null;
  unit?: string | null;
  source?: "manual" | "voice";
  note?: string | null;
  measured_at?: string;
}

export interface VoiceCandidate {
  kind: VitalKind;
  value: number;
  value2: number | null;
  unit: string;
  matched: string;
}

export interface VoiceParse {
  transcript: string;
  language: string;
  engine: string;
  model_id: string;
  candidates: VoiceCandidate[];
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
