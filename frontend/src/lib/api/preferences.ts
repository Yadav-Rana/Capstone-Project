"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Locale } from "@/i18n/config";
import { apiJson } from "./client";
import type { Preferences } from "./types";

export const keys = {
  preferences: ["preferences"] as const,
};

export function usePreferences() {
  return useQuery({
    queryKey: keys.preferences,
    queryFn: () => apiJson<Preferences>("/preferences"),
    staleTime: 5 * 60_000,
  });
}

// Saves go out one at a time, in the order they were made, so quick switches
// (pa -> hi -> en) end with the last choice stored. Module scope on purpose:
// the chain must survive the component (and query client) re-rendering
// around a language change.
let lastSave: Promise<unknown> = Promise.resolve();

function saveInOrder(locale: Locale): Promise<Preferences> {
  const next = lastSave.catch(() => undefined).then(() =>
    apiJson<Preferences>("/preferences", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ locale }),
    }),
  );
  lastSave = next;
  return next;
}

export function useSavePreferences() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: saveInOrder,
    // written up front so the first-login gate sees a chosen language at once
    onMutate: (locale) =>
      qc.setQueryData<Preferences>(keys.preferences, (old) => (old ? { ...old, locale } : old)),
    onError: () => qc.invalidateQueries({ queryKey: keys.preferences }),
  });
}

/** Answer the consent notice (yes or no) at the version the screen showed;
 * the API refuses an outdated version, so a stale tab can never agree to
 * a notice it has not seen. */
export function useAnswerConsent() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { version: string; given: boolean }) =>
      apiJson<Preferences>("/preferences/consent", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: (data) => qc.setQueryData<Preferences>(keys.preferences, data),
  });
}
