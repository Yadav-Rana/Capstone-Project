import type { Item } from "./api/types";

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatDate(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

/** "13.2", "1,20,000", "<0.5" -> number | null. Values stay strings as
 * printed in the API; this is only for the range comparison. */
export function parseNumber(s: string | null | undefined): number | null {
  if (!s) return null;
  const cleaned = s.replace(/,/g, "").replace(/^[<>≤≥~]\s*/, "").trim();
  if (!/^-?\d+(\.\d+)?$/.test(cleaned)) return null;
  return Number(cleaned);
}

export type RangeStatus = "in" | "low" | "high" | "none";

/** Compare a value with the range PRINTED on the report - never a clinical
 * judgement, just arithmetic on what the lab itself printed. */
export function rangeStatus(item: Item): RangeStatus {
  const v = parseNumber(item.value);
  const lo = parseNumber(item.ref_low);
  const hi = parseNumber(item.ref_high);
  if (v == null || (lo == null && hi == null)) return "none";
  if (lo != null && v < lo) return "low";
  if (hi != null && v > hi) return "high";
  return "in";
}

export function printedRange(item: Item): string | null {
  if (item.ref_low && item.ref_high) return `${item.ref_low} – ${item.ref_high}`;
  if (item.ref_high) return `up to ${item.ref_high}`;
  if (item.ref_low) return `above ${item.ref_low}`;
  return null;
}

export type ConfidenceLevel = "high" | "medium" | "low";

export function confidenceLevel(c: number | null): ConfidenceLevel {
  if (c == null) return "medium";
  if (c >= 0.9) return "high";
  if (c >= 0.7) return "medium";
  return "low";
}
