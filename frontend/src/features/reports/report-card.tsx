"use client";

import Link from "next/link";
import { FileText, Image as ImageIcon } from "lucide-react";
import { useLocale, useT } from "@/i18n/client";
import type { Report } from "@/lib/api/types";
import { formatBytes, formatDate } from "@/lib/format";
import { ReportStatusPill } from "./status-pill";

export function ReportCard({ report }: { report: Report }) {
  const t = useT();
  const locale = useLocale();
  const Icon = report.mime_type === "application/pdf" ? FileText : ImageIcon;
  return (
    <Link
      href={`/reports/${report.id}`}
      className="flex items-center gap-4 p-4 min-h-20 rounded-card bg-surface border border-border hover:border-accent/50 hover:bg-accent-soft/40"
    >
      <span aria-hidden className="size-12 rounded-2xl bg-accent-soft text-accent-strong grid place-items-center shrink-0">
        <Icon className="size-6" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block font-semibold truncate">{report.filename}</span>
        <span className="block text-sm text-muted">
          {formatDate(report.created_at, locale)}
          {report.page_count != null && ` · ${t.reports.pages(report.page_count)}`}
          {` · ${formatBytes(report.byte_size)}`}
        </span>
      </span>
      <ReportStatusPill status={report.status} />
    </Link>
  );
}
