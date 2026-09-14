"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiJson, apiRequest } from "./client";
import { keys as predictionKeys } from "./predictions";
import type { Locale } from "@/i18n/config";
import type { Vital, VitalIn, VoiceParse } from "./types";

export const keys = {
  vitals: ["vitals"] as const,
};

export function useVitals() {
  return useQuery({
    queryKey: keys.vitals,
    queryFn: () => apiJson<Vital[]>("/vitals"),
  });
}

export function useLogVital() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (vital: VitalIn) =>
      apiJson<Vital>("/vitals", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(vital),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: keys.vitals });
      // a new reading can change the precaution bands
      qc.invalidateQueries({ queryKey: predictionKeys.predictions });
    },
  });
}

export type SpeakLanguage = Locale;

/** Voice clip -> transcript + candidate vitals. Saves nothing: each
 * candidate is confirmed explicitly through useLogVital. */
export function useVoiceParse() {
  return useMutation({
    mutationFn: async ({ blob, language }: { blob: Blob; language: SpeakLanguage }): Promise<VoiceParse> => {
      const body = new FormData();
      const ext = blob.type.includes("ogg") ? "ogg" : "webm";
      body.append("file", blob, `clip.${ext}`);
      body.append("language", language);
      const res = await apiRequest("/vitals/voice", { method: "POST", body });
      return (await res.json()) as VoiceParse;
    },
  });
}
