"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowLeft, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { ApiError } from "@/lib/api/client";
import { eligiblePages, useExtract, useItems, useReport } from "@/lib/api/reports";
import type { Page, PageItems } from "@/lib/api/types";
import { formatBytes, formatDate } from "@/lib/format";
import { strings } from "@/lib/strings";
import { cn } from "@/lib/cn";
import { ErrorNote, errorMessage } from "./error-note";
import { ItemsList } from "./items-list";
import { PageViewer } from "./page-viewer";
import { PageStatusPill, ReportStatusPill } from "./status-pill";

function PageTabs({
  pages,
  selected,
  onSelect,
}: {
  pages: Page[];
  selected: number;
  onSelect: (i: number) => void;
}) {
  if (pages.length <= 1) return null;
  return (
    <div role="tablist" aria-label="Pages" className="flex gap-2 overflow-x-auto -mx-1 px-1 pb-1">
      {pages.map((p) => (
        <button
          key={p.id}
          role="tab"
          aria-selected={p.page_index === selected}
          onClick={() => onSelect(p.page_index)}
          className={cn(
            "min-h-12 shrink-0 rounded-full border px-4 text-sm font-semibold inline-flex items-center gap-2",
            p.page_index === selected ? "bg-sage-600 text-white border-sage-600" : "bg-white border-cream-200 text-ink-700",
          )}
        >
          {strings.detail.page(p.page_index)}
          <span
            className={cn(
              "size-2 rounded-full",
              p.status === "extracted" ? "bg-sage-300" : p.status === "failed" ? "bg-bad-700" : "bg-warn-700",
            )}
            aria-hidden
          />
        </button>
      ))}
    </div>
  );
}

export function ReportDetail({ id }: { id: string }) {
  // after queueing a read, poll for up to 2 min even before pages turn busy
  const [pollUntil, setPollUntil] = useState(0);
  const report = useReport(id, pollUntil);
  const items = useItems(report.data);
  const extract = useExtract(id);
  const [selected, setSelected] = useState(0);
  const [active, setActive] = useState<number | null>(null);
  // transient notices ("Reading 2 pages…") only show while a page is busy
  const [notice, setNotice] = useState<{ text: string; transient: boolean } | null>(null);
  const busy = report.data?.pages.some((p) => p.status === "extracting") ?? false;
  const shownNotice = notice && (!notice.transient || busy) ? notice.text : null;

  if (report.isPending) return <Spinner label="Loading report…" />;
  if (report.error) return <ErrorNote error={report.error} />;
  const r = report.data;
  const pages = [...r.pages].sort((a, b) => a.page_index - b.page_index);
  const page = pages.find((p) => p.page_index === selected) ?? pages[0];
  const pageItems: PageItems | undefined = items.data?.find((p) => p.page_index === page?.page_index);
  const eligible = eligiblePages(r);

  async function runExtract() {
    setNotice(null);
    try {
      const res = await extract.mutateAsync();
      if (res.queued_pages > 0) setPollUntil(Date.now() + 120_000);
      setNotice({ text: strings.detail.queued(res.queued_pages), transient: res.queued_pages > 0 });
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && e.detail.includes("re-queued")) {
        setNotice({ text: strings.detail.stalled, transient: false });
      } else {
        setNotice({ text: errorMessage(e), transient: false });
      }
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <Link href="/reports" className="inline-flex items-center gap-1 text-sm font-semibold text-sage-700 min-h-11">
        <ArrowLeft className="size-4" aria-hidden /> {strings.reports.back}
      </Link>

      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold break-words">{r.filename}</h1>
          <p className="text-sm text-ink-500">
            {formatDate(r.created_at)}
            {r.page_count != null && ` · ${strings.reports.pages(r.page_count)}`}
            {` · ${formatBytes(r.byte_size)}`}
          </p>
        </div>
        <ReportStatusPill status={r.status} />
      </header>

      {(r.status === "uploaded" || r.status === "processing") && (
        <Card className="p-5">
          <Spinner label={strings.detail.readingPages} />
        </Card>
      )}

      {r.status === "failed" && (
        <Card className="p-5 border-bad-100">
          <p className="font-semibold text-bad-700">{strings.detail.failed}</p>
          {r.error && <p className="text-sm text-ink-500 mt-1 break-words">{r.error}</p>}
        </Card>
      )}

      {r.status === "done" && page && (
        <>
          {eligible > 0 && (
            <Card className="p-4 flex flex-wrap items-center justify-between gap-3 bg-sage-50 border-sage-200">
              <p className="font-medium">{strings.status.page.pending}: {strings.reports.pages(eligible)}</p>
              <Button onClick={runExtract} disabled={extract.isPending || busy} data-testid="extract-button">
                <Sparkles className="size-5" aria-hidden /> {strings.detail.readAll(eligible)}
              </Button>
            </Card>
          )}
          {shownNotice && (
            <p role="status" className="text-sm font-medium text-ink-700">
              {shownNotice}
            </p>
          )}

          <PageTabs pages={pages} selected={page.page_index} onSelect={(i) => { setSelected(i); setActive(null); }} />

          <div className="grid gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] items-start">
            <div className="flex flex-col gap-2">
              <div className="flex items-center gap-2 text-sm text-ink-500">
                <span>{strings.detail.kind[page.kind] ?? page.kind}</span>
                <PageStatusPill status={page.status} />
              </div>
              <PageViewer
                reportId={r.id}
                page={page}
                items={pageItems?.items ?? []}
                activeIndex={active}
                onActivate={setActive}
                busy={page.status === "extracting"}
              />
            </div>

            <div className="lg:sticky lg:top-20">
              {page.status === "extracting" && <Spinner label={strings.detail.extracting} />}
              {page.status === "failed" && (
                <Card className="p-4 flex flex-col gap-3">
                  <p className="text-bad-700 font-medium">{strings.detail.pageFailed}</p>
                  <Button variant="secondary" onClick={runExtract} disabled={extract.isPending}>
                    {strings.detail.tryAgain}
                  </Button>
                </Card>
              )}
              {page.status === "pending" && page.kind === "scanned" && (
                <Card className="p-4 flex flex-col gap-3">
                  <p className="text-ink-700">{strings.status.page.pending}</p>
                  <Button onClick={runExtract} disabled={extract.isPending || busy}>
                    <Sparkles className="size-5" aria-hidden /> {strings.detail.readWithAi}
                  </Button>
                </Card>
              )}
              {items.error && <ErrorNote error={items.error} />}
              {page.status === "extracted" && pageItems && (
                <ItemsList page={pageItems} activeIndex={active} onActivate={setActive} />
              )}
              {page.status === "extracted" && !pageItems && items.isPending && <Spinner />}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
