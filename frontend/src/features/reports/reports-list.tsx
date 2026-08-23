"use client";

import { Upload } from "lucide-react";
import { ButtonLink } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import { useReports } from "@/lib/api/reports";
import { strings } from "@/lib/strings";
import { ErrorNote } from "./error-note";
import { ReportCard } from "./report-card";
import { useReveal } from "@/lib/motion";

export function ReportsList() {
  const reports = useReports();
  const list = useReveal<HTMLUListElement>(reports.data?.length ?? 0);
  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-center justify-between gap-4">
        <h1 className="text-3xl font-bold">{strings.reports.title}</h1>
        <ButtonLink href="/reports/upload">
          <Upload className="size-5" aria-hidden /> {strings.reports.upload}
        </ButtonLink>
      </div>
      {reports.isPending && <Spinner />}
      {reports.error && <ErrorNote error={reports.error} />}
      {reports.data?.length === 0 && <p className="text-muted">{strings.reports.empty}</p>}
      <ul ref={list} className="grid gap-3 md:grid-cols-2">
        {reports.data?.map((r) => (
          <li key={r.id}>
            <ReportCard report={r} />
          </li>
        ))}
      </ul>
    </div>
  );
}
