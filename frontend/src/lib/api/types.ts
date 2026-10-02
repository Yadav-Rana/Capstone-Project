// Mirrors backend/app/schemas.py - the JSON the API returns.

import type { Locale } from "@/i18n/config";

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

export interface RedactedBox {
  box: [number, number, number, number]; // 0-1000 of the page image, like item boxes
  reason: string; // patient / name / id / contact / ... (":row" = the value next to a label)
}

/** What was painted over before this page's image left the server. The
 * masked PNG itself is the page image with `sent=true`. */
export interface Redaction {
  version: string;
  engine: string;
  lines: number; // printed lines the OCR found on the page
  boxes: RedactedBox[];
  seconds: number;
}

export interface Page {
  id: string;
  page_index: number; // 0-based
  kind: PageKind;
  width: number | null; // rendered PNG pixels
  height: number | null;
  text_chars: number | null;
  status: PageStatus;
  redaction: Redaction | null; // null until the page was first sent
}

export interface ReportDetail extends Report {
  pages: Page[];
}

export interface ExtractQueued {
  report_id: string;
  queued_pages: number;
}

export type ReviewStatus = "unreviewed" | "confirmed" | "corrected" | "rejected";
export type ReviewAction = "confirmed" | "corrected" | "rejected" | "reset";

/** A value that cannot be real as it reads (backend app/plausibility.py).
 * "impossible" carries the possible span in the test's usual unit (null for
 * a blood-pressure pair that cannot be real as a pair); "range_reversed"
 * means the printed range reads low above high. */
export interface Check {
  problem: "impossible" | "range_reversed";
  low: number | null;
  high: number | null;
  unit: string | null;
}

/** The user's verdict on one value + its EFFECTIVE fields (corrected ones
 * after a correction, the extracted ones otherwise). */
export interface Review {
  status: ReviewStatus;
  name: string | null;
  value: string | null;
  unit: string | null;
  ref_low: string | null;
  ref_high: string | null;
  reviewed_at: string | null;
  check: Check | null; // on the effective fields
  kept_unusual: boolean; // kept as printed past the check
}

export interface ReviewIn {
  action: ReviewAction;
  name?: string;
  value?: string;
  unit?: string;
  ref_low?: string;
  ref_high?: string;
  keep_unusual?: boolean; // required to confirm/correct into a flagged value
}

export interface ConfirmPageResult {
  confirmed: number;
  needs_look: number; // flagged values left for the user to look at one by one
}

/** 422 detail when a value cannot be real (review or vitals). */
export interface ImplausibleDetail {
  code: "implausible";
  message: string;
  check: Check;
}

export interface Item {
  id: string;
  item_index: number;
  kind: string;
  name: string;
  value: string | null;
  unit: string | null;
  ref_low: string | null;
  ref_high: string | null;
  box: [number, number, number, number] | null; // x0,y0,x1,y1 in 0-1000 of the page image; null = added by the user
  confidence: number | null;
  raw_text: string | null;
  loinc_code: string | null;
  added_by_user: boolean; // typed in by the user: a value the reader missed
  review: Review;
}

export interface AddItemIn {
  name: string;
  value: string;
  unit?: string;
  ref_low?: string;
  ref_high?: string;
  keep_unusual?: boolean;
}

/** The answer to the consent notice. The screen is due whenever `version`
 * differs from `current` (never asked, or the notice changed since). */
export interface Consent {
  version: string | null;
  given: boolean;
  current: string;
  answered_at: string | null;
}

export interface Preferences {
  locale: Locale | null; // null = not chosen yet (first login)
  consent: Consent;
}

export type DeletionReason = "privacy" | "not_useful" | "hard_to_use" | "other_app" | "other";

/** An open request to erase the whole account (done by hand). */
export interface DeletionRequest {
  id: string;
  reason: DeletionReason;
  note: string | null;
  email: string | null; // where the reply will go
  status: "open";
  created_at: string;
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
  check: Check | null; // cannot be real - saving it would be refused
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

// -- trends (checked values grouped by LOINC code) ---------------------------

export type TrendFlag = "in" | "low" | "high" | "none";

export interface TrendPoint {
  at: string;
  value: number; // in the series' canonical unit
  ref_low: number | null; // the printed range, converted alike
  ref_high: number | null;
  report_id: string;
  flag: TrendFlag;
}

export interface TrendSeries {
  code: string; // LOINC
  name: string;
  category: string;
  unit: string;
  points: TrendPoint[];
}

export interface Trends {
  series: TrendSeries[];
  unmapped: Array<{ name: string; count: number }>;
  unchecked: number;
  skipped_units: number;
  skipped_unusual: number; // kept as printed, but cannot be real
  mapping_version: string;
}

// -- glossary & grounded explanations (backend app/glossary, app/explain) ----

export interface GlossaryEntry {
  code: string; // LOINC
  category: string;
  unit: string;
  name: string;
  what: string;
  why: string;
  high: string; // what a result ABOVE the printed range can go with
  low: string; // ... BELOW
  affects: string;
  sources: string[]; // MedlinePlus pages the entry was written from
}

export interface Glossary {
  version: string;
  locale: Locale;
  entries: GlossaryEntry[];
}

export interface ExplanationResult {
  flag: TrendFlag; // the checked value against the range printed on its report
  value: string | null;
  unit: string | null;
  ref_low: string | null;
  ref_high: string | null;
  meaning: string | null; // entry.high / entry.low, null when in range or no range
}

/** result is null until the value is confirmed or corrected. */
export interface Explanation {
  code: string;
  checked: boolean;
  version: string;
  entry: GlossaryEntry;
  result: ExplanationResult | null;
}
