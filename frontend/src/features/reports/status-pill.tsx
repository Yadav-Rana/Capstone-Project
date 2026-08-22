import { Badge, type Tone } from "@/components/ui/badge";
import type { PageStatus, ReportStatus } from "@/lib/api/types";
import { strings } from "@/lib/strings";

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
  return <Badge tone={reportTone[status] ?? "neutral"}>{strings.status.report[status] ?? status}</Badge>;
}

export function PageStatusPill({ status }: { status: PageStatus }) {
  return <Badge tone={pageTone[status] ?? "neutral"}>{strings.status.page[status] ?? status}</Badge>;
}
