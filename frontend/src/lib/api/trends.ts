"use client";

import { useQuery } from "@tanstack/react-query";
import { apiJson } from "./client";
import type { Trends } from "./types";

export const keys = {
  trends: ["trends"] as const,
};

/** Checked lab values grouped by LOINC code across every report. */
export function useTrends() {
  return useQuery({
    queryKey: keys.trends,
    queryFn: () => apiJson<Trends>("/trends"),
  });
}
