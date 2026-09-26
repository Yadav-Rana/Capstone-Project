"use client";

import { Upload } from "lucide-react";
import { ButtonLink } from "@/components/ui/button";
import { ListSkeleton } from "@/components/ui/skeleton";
import { Page, PageHeader } from "@/components/page";
import { useReports } from "@/lib/api/reports";
import { useT } from "@/i18n/client";
import { ErrorNote } from "./error-note";
import { ReportCard } from "./report-card";
import { useReveal } from "@/lib/motion";
import { useFlash } from "@/lib/flash";

export function ReportsList() {
  const t = useT();
  const reports = useReports();
  const list = useReveal<HTMLUListElement>(reports.data?.length ?? 0);
  const flash = useFlash();
  return (
    <Page className="gap-5">
      <PageHeader
        title={t.reports.title}
        action={
          <ButtonLink href="/reports/upload">
            <Upload className="size-5" aria-hidden /> {t.reports.upload}
          </ButtonLink>
        }
      />
      {flash && (
        <p role="status" className="rounded-2xl bg-accent-soft text-accent-strong px-4 py-3 text-sm font-medium" data-testid="flash">
          {flash}
        </p>
      )}
      {reports.isPending && <ListSkeleton rows={4} />}
      {reports.error && <ErrorNote error={reports.error} />}
      {reports.data?.length === 0 && <p className="text-muted">{t.reports.empty}</p>}
      <ul ref={list} className="grid gap-3 md:grid-cols-2">
        {reports.data?.map((r) => (
          <li key={r.id}>
            <ReportCard report={r} />
          </li>
        ))}
      </ul>
    </Page>
  );
}
