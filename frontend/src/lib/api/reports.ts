"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiBlob, apiJson, apiRequest } from "./client";
import type { ExtractQueued, PageItems, Report, ReportDetail } from "./types";

export const keys = {
  reports: ["reports"] as const,
  report: (id: string) => ["reports", id] as const,
  items: (id: string, signature: string) => ["reports", id, "items", signature] as const,
  pageImage: (id: string, index: number) => ["reports", id, "page-image", index] as const,
};

/** True while something on the report is still being worked on. */
export function isBusy(r: ReportDetail | Report | undefined): boolean {
  if (!r) return false;
  if (r.status === "uploaded" || r.status === "processing") return true;
  return "pages" in r && r.pages.some((p) => p.status === "extracting");
}

/** Scanned pages that POST /extract would pick up. */
export function eligiblePages(r: ReportDetail | undefined): number {
  if (!r || r.status !== "done") return 0;
  return r.pages.filter((p) => p.kind === "scanned" && (p.status === "pending" || p.status === "failed")).length;
}

export function useReports() {
  return useQuery({
    queryKey: keys.reports,
    queryFn: () => apiJson<Report[]>("/reports"),
  });
}

/** Pages that may still change on their own (queued or running). */
export function hasUnsettledPages(r: ReportDetail | undefined): boolean {
  return !!r && r.pages.some((p) => p.status === "pending" || p.status === "extracting");
}

/**
 * @param pollUntil epoch ms: keep polling until then even when nothing looks
 * busy. POST /extract answers 202 BEFORE its background task flips pages to
 * "extracting", so a refetch right after can still see "pending" - without a
 * grace window polling would stop and the finished read never show up.
 */
export function useReport(id: string, pollUntil = 0) {
  return useQuery({
    queryKey: keys.report(id),
    queryFn: () => apiJson<ReportDetail>(`/reports/${id}`),
    refetchInterval: (q) => {
      const r = q.state.data;
      if (!r || isBusy(r)) return 2000;
      if (Date.now() < pollUntil && hasUnsettledPages(r)) return 2000;
      return false;
    },
  });
}

/** Items per page. `signature` changes whenever a page status changes, so a
 * page finishing extraction refetches without manual invalidation. */
export function useItems(report: ReportDetail | undefined) {
  const signature = report ? report.pages.map((p) => `${p.page_index}:${p.status}`).join(",") : "";
  return useQuery({
    queryKey: keys.items(report?.id ?? "", signature),
    queryFn: () => apiJson<PageItems[]>(`/reports/${report!.id}/items`),
    enabled: !!report && report.status === "done",
    staleTime: 60_000,
  });
}

/** The rendered page PNG as an object URL (the API needs the bearer header,
 * so a plain <img src> can't fetch it). */
export function usePageImage(reportId: string, index: number, enabled: boolean) {
  return useQuery({
    queryKey: keys.pageImage(reportId, index),
    queryFn: async () => URL.createObjectURL(await apiBlob(`/reports/${reportId}/pages/${index}/image`)),
    enabled,
    staleTime: Infinity,
    gcTime: 10 * 60_000,
  });
}

export function useUploadReport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (file: File): Promise<{ report: Report; duplicate: boolean }> => {
      const body = new FormData();
      body.append("file", file, file.name);
      // the API answers 200 for a re-upload of identical bytes, 201 for new
      const res = await apiRequest("/reports", { method: "POST", body });
      return { report: (await res.json()) as Report, duplicate: res.status === 200 };
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.reports }),
  });
}

export function useExtract(reportId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiJson<ExtractQueued>(`/reports/${reportId}/extract`, { method: "POST" }),
    onSettled: () => qc.invalidateQueries({ queryKey: keys.report(reportId) }),
  });
}
