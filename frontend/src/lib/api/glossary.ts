"use client";

import { useQuery } from "@tanstack/react-query";
import { useLocale } from "@/i18n/client";
import { apiJson } from "./client";
import type { Explanation, Glossary } from "./types";

export const keys = {
  glossary: (locale: string) => ["glossary", locale] as const,
  explanation: (reportId: string, itemId: string, locale: string) => ["explanation", reportId, itemId, locale] as const,
};

/** The vetted glossary in the interface language - static content, kept
 * for the session (a language switch re-renders the tree with a new key). */
export function useGlossary() {
  const locale = useLocale();
  return useQuery({
    queryKey: keys.glossary(locale),
    queryFn: () => apiJson<Glossary>(`/glossary?locale=${locale}`),
    staleTime: 60 * 60_000,
  });
}

/** One value's grounded explanation; fetched only when its panel is open.
 * useReviewItem invalidates ["explanation", reportId] after every verdict,
 * so the interpretation appears the moment a value is checked. */
export function useExplanation(reportId: string, itemId: string, enabled: boolean) {
  const locale = useLocale();
  return useQuery({
    queryKey: keys.explanation(reportId, itemId, locale),
    queryFn: () => apiJson<Explanation>(`/reports/${reportId}/items/${itemId}/explanation?locale=${locale}`),
    enabled,
    staleTime: 5 * 60_000,
  });
}
