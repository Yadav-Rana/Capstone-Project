"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiJson, apiRequest } from "./client";
import type { DeletionReason, DeletionRequest } from "./types";

export const keys = {
  deletionRequest: ["account", "deletion-request"] as const,
};

/** The account's open deletion request, or null. */
export function useDeletionRequest() {
  return useQuery({
    queryKey: keys.deletionRequest,
    queryFn: () => apiJson<DeletionRequest | null>("/account/deletion-request"),
  });
}

/** Ask for the whole account to be erased; the API returns the request
 * already open instead of making a second one. */
export function useRequestDeletion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { reason: DeletionReason; note: string | null }) =>
      apiJson<DeletionRequest>("/account/deletion-request", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: (data) => qc.setQueryData(keys.deletionRequest, data),
  });
}

export function useWithdrawDeletion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiRequest("/account/deletion-request", { method: "DELETE" }),
    onSuccess: () => qc.setQueryData(keys.deletionRequest, null),
  });
}
