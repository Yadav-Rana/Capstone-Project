"use client";

import { useCallback } from "react";
import { useLocale, useT } from "@/i18n/client";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";
import { ApiError } from "@/lib/api/client";

function describe(error: unknown, t: Dictionary, locale: Locale): string {
  if (!(error instanceof ApiError)) return t.errors.generic;
  switch (error.status) {
    case 0:
      return t.errors.offline;
    case 401:
      return t.errors.signedOut;
    case 404:
      return t.errors.notFound;
    case 413:
      return t.errors.tooBig;
    case 415:
      return t.errors.badType;
    case 429:
    case 503:
      return t.errors.busy;
  }
  // the API's own detail text is English - shown only to English readers
  if (locale === "en" && error.detail) return error.detail;
  return error.status === 422 ? t.errors.invalid : t.errors.generic;
}

export function useErrorMessage() {
  const t = useT();
  const locale = useLocale();
  return useCallback((error: unknown) => describe(error, t, locale), [t, locale]);
}

export function ErrorNote({ error }: { error: unknown }) {
  const message = useErrorMessage();
  return (
    <p role="alert" className="rounded-2xl bg-bad-soft text-bad px-4 py-3 text-sm font-medium">
      {message(error)}
    </p>
  );
}
