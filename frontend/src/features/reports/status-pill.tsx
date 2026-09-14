"use client";

import { Badge, type Tone } from "@/components/ui/badge";
import { useT } from "@/i18n/client";
import type { PageStatus, ReportStatus } from "@/lib/api/types";

const reportTone: Record<ReportStatus, Tone> = {
  uploaded: "neutral",
  processing: "info",
  done: "sage",
  failed: "bad",
};
const pageTone: Record<PageStatus, Tone> = {
  pending: "warn",
  extracting: "info",
  extracted: "sage",
  failed: "bad",
};

export function ReportStatusPill({ status }: { status: ReportStatus }) {
  const t = useT();
  return <Badge tone={reportTone[status] ?? "neutral"}>{t.status.report[status] ?? status}</Badge>;
}

export function PageStatusPill({ status }: { status: PageStatus }) {
  const t = useT();
  return <Badge tone={pageTone[status] ?? "neutral"}>{t.status.page[status] ?? status}</Badge>;
}
