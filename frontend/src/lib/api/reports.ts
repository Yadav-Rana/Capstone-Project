"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, apiBlob, apiJson, apiRequest } from "./client";
import { keys as predictionKeys } from "./predictions";
import { keys as trendKeys } from "./trends";
import type {
  AddItemIn,
  Check,
  ConfirmPageResult,
  ExtractQueued,
  ImplausibleDetail,
  Item,
  PageItems,
  Report,
  ReportDetail,
  Review,
  ReviewIn,
} from "./types";

export const keys = {
  reports: ["reports"] as const,
  report: (id: string) => ["reports", id] as const,
  items: (id: string, signature: string) => ["reports", id, "items", signature] as const,
  pageImage: (id: string, index: number, sent: boolean) =>
    ["reports", id, "page-image", index, sent ? "sent" : "original"] as const,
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
 * so a plain <img src> can't fetch it). `sent` asks for the masked copy
 * that actually left the server instead. */
export function usePageImage(reportId: string, index: number, enabled: boolean, sent = false) {
  return useQuery({
    queryKey: keys.pageImage(reportId, index, sent),
    queryFn: async () =>
      URL.createObjectURL(await apiBlob(`/reports/${reportId}/pages/${index}/image${sent ? "?sent=true" : ""}`)),
    enabled,
    staleTime: Infinity,
    gcTime: 10 * 60_000,
  });
}

/** Keyed so the upload keeps going - and stays visible in the activity
 * bar - when the user leaves the upload screen before it finishes. */
export const UPLOAD_KEY = ["upload"] as const;

export function useUploadReport() {
  const qc = useQueryClient();
  return useMutation({
    mutationKey: UPLOAD_KEY,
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

/** Verify-and-correct one value. The answer (the new verdict) is written
 * straight into the cached items so the row updates without a refetch. */
export function useReviewItem(reportId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ itemId, ...body }: ReviewIn & { itemId: string }) =>
      apiJson<Review>(`/reports/${reportId}/items/${itemId}/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: (review, { itemId }) => {
      qc.setQueriesData<PageItems[]>({ queryKey: itemsPrefix(reportId) }, (pages) =>
        pages?.map((p) => ({ ...p, items: p.items.map((i) => (i.id === itemId ? { ...i, review } : i)) })),
      );
      // checked values feed the precaution cards, the trend charts and
      // the value's own explanation (interpretation only once checked)
      qc.invalidateQueries({ queryKey: predictionKeys.predictions });
      qc.invalidateQueries({ queryKey: trendKeys.trends });
      qc.invalidateQueries({ queryKey: ["explanation", reportId] });
    },
    onError: (e) => {
      // 409: the page was read again - its values are new, reload them
      if (e instanceof ApiError && e.status === 409) {
        qc.invalidateQueries({ queryKey: keys.report(reportId), exact: true });
        qc.invalidateQueries({ queryKey: itemsPrefix(reportId) });
      }
    },
  });
}

const itemsPrefix = (reportId: string) => [...keys.report(reportId), "items"] as const;

/** Add a value the reader missed to one page. It comes back checked, so it
 * is appended straight into the cached list; the views it feeds refetch. */
export function useAddItem(reportId: string, pageIndex: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: AddItemIn) =>
      apiJson<Item>(`/reports/${reportId}/pages/${pageIndex}/items`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    onSuccess: (item) => {
      qc.setQueriesData<PageItems[]>({ queryKey: itemsPrefix(reportId) }, (pages) =>
        pages?.map((p) => (p.page_index === pageIndex ? { ...p, items: [...p.items, item] } : p)),
      );
      qc.invalidateQueries({ queryKey: predictionKeys.predictions });
      qc.invalidateQueries({ queryKey: trendKeys.trends });
    },
  });
}

/** The check an API refusal carried: a value that cannot be real. */
export function implausibleCheck(error: unknown): Check | null {
  if (!(error instanceof ApiError) || error.status !== 422 || error.code !== "implausible") return null;
  return (error.data as unknown as ImplausibleDetail).check ?? null;
}

/** Confirm every still-unchecked value on one page (values that cannot be
 * real are left for the user: `needs_look`). */
export function useConfirmPage(reportId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (pageIndex: number) =>
      apiJson<ConfirmPageResult>(`/reports/${reportId}/pages/${pageIndex}/confirm`, { method: "POST" }),
    // returning the refetch keeps the button busy until the rows show it
    onSuccess: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: itemsPrefix(reportId) }),
        qc.invalidateQueries({ queryKey: predictionKeys.predictions }),
        qc.invalidateQueries({ queryKey: trendKeys.trends }),
        qc.invalidateQueries({ queryKey: ["explanation", reportId] }),
      ]),
  });
}

/** Delete a report (soft: the API hides it everywhere). Every view that could
 * still show it - the list, trends, precautions, the doctor summary - is
 * updated or refetched. The report's own cached queries are NOT dropped
 * here: its page is still mounted and would refetch into a 404; call
 * forgetReport once that page is gone. */
export function useDeleteReport(reportId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiRequest(`/reports/${reportId}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.setQueryData<Report[]>(keys.reports, (list) => list?.filter((r) => r.id !== reportId));
      qc.invalidateQueries({ queryKey: keys.reports, exact: true });
      qc.invalidateQueries({ queryKey: predictionKeys.predictions });
      qc.invalidateQueries({ queryKey: trendKeys.trends });
    },
  });
}

/** Drop a deleted report's cached detail, items and page images. */
export function forgetReport(qc: ReturnType<typeof useQueryClient>, reportId: string) {
  qc.removeQueries({ queryKey: keys.report(reportId) });
}

export function useExtract(reportId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiJson<ExtractQueued>(`/reports/${reportId}/extract`, { method: "POST" }),
    onSettled: () => qc.invalidateQueries({ queryKey: keys.report(reportId) }),
  });
}
