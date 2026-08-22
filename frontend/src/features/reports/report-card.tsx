import Link from "next/link";
import { FileText, Image as ImageIcon } from "lucide-react";
import type { Report } from "@/lib/api/types";
import { formatBytes, formatDate } from "@/lib/format";
import { strings } from "@/lib/strings";
import { ReportStatusPill } from "./status-pill";

export function ReportCard({ report }: { report: Report }) {
  const Icon = report.mime_type === "application/pdf" ? FileText : ImageIcon;
  return (
    <Link
      href={`/reports/${report.id}`}
      className="flex items-center gap-4 p-4 min-h-20 rounded-card bg-white border border-cream-200 hover:border-sage-300 hover:bg-sage-50"
    >
      <span aria-hidden className="size-12 rounded-2xl bg-sage-100 text-sage-800 grid place-items-center shrink-0">
        <Icon className="size-6" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block font-semibold truncate">{report.filename}</span>
        <span className="block text-sm text-ink-500">
          {formatDate(report.created_at)}
          {report.page_count != null && ` · ${strings.reports.pages(report.page_count)}`}
          {` · ${formatBytes(report.byte_size)}`}
        </span>
      </span>
      <ReportStatusPill status={report.status} />
    </Link>
  );
}
