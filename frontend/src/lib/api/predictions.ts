"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiJson } from "./client";
import type { Prediction, Profile } from "./types";

export const keys = {
  predictions: ["predictions"] as const,
  profile: ["profile"] as const,
};

export function usePredictions() {
  return useQuery({
    queryKey: keys.predictions,
    queryFn: () => apiJson<Prediction[]>("/predictions"),
    staleTime: 30_000,
  });
}

export function useProfile() {
  return useQuery({
    queryKey: keys.profile,
    queryFn: () => apiJson<Profile>("/profile"),
  });
}

export function useSaveProfile() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (profile: Profile) =>
      apiJson<Profile>("/profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(profile),
      }),
    onSuccess: (saved) => {
      qc.setQueryData(keys.profile, saved);
      // the profile feeds the precaution cards - recompute them
      qc.invalidateQueries({ queryKey: keys.predictions });
    },
  });
}
