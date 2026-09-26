"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Eye, EyeOff, Maximize2, Minimize2, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { CardSkeleton, Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { Page as Layout } from "@/components/page";
import { useLocale, useT } from "@/i18n/client";
import { ApiError } from "@/lib/api/client";
import { eligiblePages, forgetReport, isBusy, useDeleteReport, useExtract, useItems, useReport } from "@/lib/api/reports";
import type { Page, PageItems, ReportDetail as Report } from "@/lib/api/types";
import { setFlash } from "@/lib/flash";
import { formatBytes, formatDate } from "@/lib/format";
import { cn } from "@/lib/cn";
import { ErrorNote, useErrorMessage } from "./error-note";
import { PrecautionsSection } from "@/features/predictions/precautions-section";
import { useConsentGiven } from "@/features/consent/consent-gate";
import { PageViewer } from "./page-viewer";
import { ReadPanel } from "./read-panel";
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
  const t = useT();
  if (pages.length <= 1) return null;
  return (
    <div role="tablist" aria-label={t.detail.pages} className="flex gap-2 overflow-x-auto -mx-1 px-1 pb-1">
      {pages.map((p) => (
        <button
          key={p.id}
          role="tab"
          aria-selected={p.page_index === selected}
          onClick={() => onSelect(p.page_index)}
          className={cn(
            "min-h-12 shrink-0 rounded-full border px-4 text-sm font-semibold inline-flex items-center gap-2",
            p.page_index === selected ? "bg-accent text-accent-fg border-accent" : "bg-surface border-border text-fg/80",
          )}
        >
          {t.detail.page(p.page_index)}
          <span
            className={cn(
              "size-2 rounded-full",
              p.status === "extracted" ? "bg-accent" : p.status === "failed" ? "bg-bad" : "bg-warn",
            )}
            aria-hidden
          />
        </button>
      ))}
    </div>
  );
}

/** "Delete report" and its confirmation. The server only hides it (soft
 * delete), but the app offers no way back, so it always asks first. */
function DeleteReport({ report }: { report: Report }) {
  const t = useT();
  const d = t.detail.remove;
  const router = useRouter();
  const qc = useQueryClient();
  const remove = useDeleteReport(report.id);
  const [asking, setAsking] = useState(false);
  // once deleted, the report's cache goes when this page does (earlier,
  // the still-mounted page would refetch it into a 404)
  const deleted = useRef(false);
  const id = report.id;
  useEffect(() => () => {
    if (deleted.current) forgetReport(qc, id);
  }, [qc, id]);
  // the API refuses while a page is being read; say so before it has to
  const busy = isBusy(report) || (remove.error instanceof ApiError && remove.error.status === 409);

  async function confirm() {
    try {
      await remove.mutateAsync();
      deleted.current = true;
      setFlash(t.reports.deleted);
      router.replace("/reports");
    } catch {
      /* remove.error renders below */
    }
  }

  if (!asking) {
    return (
      <Button
        type="button"
        variant="ghost"
        onClick={() => setAsking(true)}
        className="min-h-11 px-3 text-sm text-bad hover:bg-bad-soft"
        data-testid="delete-report"
      >
        <Trash2 className="size-4" aria-hidden /> {d.open}
      </Button>
    );
  }
  return (
    <Card className="p-5 border-bad/30 flex flex-col gap-3" role="alertdialog" aria-labelledby="delete-title" data-testid="delete-confirm">
      <h2 id="delete-title" className="text-lg font-bold">
        {d.title}
      </h2>
      <p className="text-sm text-fg/90">{busy ? d.busy : d.body}</p>
      {remove.error != null && !busy && <ErrorNote error={remove.error} />}
      <div className="flex flex-wrap gap-2">
        {!busy && (
          <Button
            type="button"
            onClick={confirm}
            disabled={remove.isPending}
            className="min-h-11 px-4 text-sm bg-bad text-white hover:bg-bad/90"
            data-testid="delete-confirm-button"
          >
            <Trash2 className="size-4" aria-hidden /> {remove.isPending ? d.working : d.confirm}
          </Button>
        )}
        <Button
          type="button"
          variant="ghost"
          onClick={() => {
            setAsking(false);
            remove.reset();
          }}
          disabled={remove.isPending}
          className="min-h-11 px-4 text-sm"
        >
          {d.cancel}
        </Button>
      </div>
    </Card>
  );
}

export function ReportDetail({ id }: { id: string }) {
  const t = useT();
  const locale = useLocale();
  const describeError = useErrorMessage();
  // after queueing a read, poll for up to 2 min even before pages turn busy
  const [pollUntil, setPollUntil] = useState(0);
  const report = useReport(id, pollUntil);
  const items = useItems(report.data);
  const extract = useExtract(id);
  const [selected, setSelected] = useState(0);
  const [active, setActive] = useState<number | null>(null);
  // desktop: cap the page image to the viewport height ("fit") or let it
  // take the full column ("larger") for reading fine print
  const [fit, setFit] = useState(true);
  // the masked copy that actually left the server, instead of the original
  const [showSent, setShowSent] = useState(false);
  const consented = useConsentGiven();
  // only notices that need a human's attention (errors, "nothing to read");
  // progress is shown by the panel's reading state, not by text here
  const [notice, setNotice] = useState<string | null>(null);
  const busy = report.data?.pages.some((p) => p.status === "extracting") ?? false;

  if (report.isPending) {
    return (
      <Layout className="gap-5">
        <Skeleton className="h-5 w-32" />
        <SkeletonGroup className="flex flex-col gap-5" label={t.detail.loadingReport}>
          <span className="flex flex-col gap-2">
            <Skeleton className="h-8 w-1/2" />
            <Skeleton className="h-4 w-1/3" />
          </span>
          <span className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(20rem,24rem)] items-start">
            <Skeleton className="w-full rounded-card aspect-[3/4]" />
            <CardSkeleton body="h-64" />
          </span>
        </SkeletonGroup>
      </Layout>
    );
  }
  if (report.error) return <ErrorNote error={report.error} />;
  const r = report.data;
  const pages = [...r.pages].sort((a, b) => a.page_index - b.page_index);
  const page = pages.find((p) => p.page_index === selected) ?? pages[0];
  const pageItems: PageItems | undefined = items.data?.find((p) => p.page_index === page?.page_index);
  const eligible = eligiblePages(r);
  const aspect = page?.width && page?.height ? page.width / page.height : 3 / 4;

  async function runExtract() {
    setNotice(null);
    try {
      const res = await extract.mutateAsync();
      if (res.queued_pages > 0) setPollUntil(Date.now() + 120_000);
      else setNotice(t.detail.queued(0));
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && e.detail.includes("re-queued")) {
        setNotice(t.detail.stalled);
      } else if (e instanceof ApiError && e.status === 403) {
        setNotice(t.detail.panel.needConsentLead);
      } else {
        setNotice(describeError(e));
      }
    }
  }

  return (
    <Layout className="gap-5">
      <Link href="/reports" className="inline-flex items-center gap-1 text-sm font-semibold text-accent-strong min-h-11 self-start">
        <ArrowLeft className="size-4" aria-hidden /> {t.reports.back}
      </Link>

      <header className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold break-words leading-tight">{r.filename}</h1>
          <p className="text-sm text-muted mt-1">
            {formatDate(r.created_at, locale)}
            {r.page_count != null && ` · ${t.reports.pages(r.page_count)}`}
            {` · ${formatBytes(r.byte_size)}`}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 sm:pt-1">
          {eligible > 0 && (
            <Badge tone="warn">
              {t.status.page.pending}: {t.reports.pages(eligible)}
            </Badge>
          )}
          <ReportStatusPill status={r.status} />
        </div>
      </header>

      {(r.status === "uploaded" || r.status === "processing") && (
        <CardSkeleton body="h-40" />
      )}

      {r.status === "failed" && (
        <Card className="p-5 border-bad/30">
          <p className="font-semibold text-bad">{t.detail.failed}</p>
          {r.error && <p className="text-sm text-muted mt-1 break-words">{r.error}</p>}
        </Card>
      )}

      {r.status === "done" && page && (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(20rem,24rem)] items-start">
          <section className="min-w-0 flex flex-col gap-3" aria-label={t.detail.page(page.page_index)}>
            <PageTabs pages={pages} selected={page.page_index} onSelect={(i) => { setSelected(i); setActive(null); }} />
            <div className="flex items-center justify-between gap-2 min-h-11">
              <div className="flex items-center gap-2 text-sm text-muted">
                <span>{t.detail.kind[page.kind] ?? page.kind}</span>
                <PageStatusPill status={page.status} />
              </div>
              {page.redaction && (
                <button
                  type="button"
                  onClick={() => setShowSent((v) => !v)}
                  aria-pressed={showSent}
                  className="min-h-11 inline-flex items-center gap-2 rounded-full px-3 text-sm font-semibold text-fg/80 hover:bg-surface-2"
                  data-testid="sent-toggle"
                >
                  {showSent ? <Eye className="size-4" aria-hidden /> : <EyeOff className="size-4" aria-hidden />}
                  {showSent ? t.detail.sent.hide : t.detail.sent.show}
                </button>
              )}
              <button
                type="button"
                onClick={() => setFit((f) => !f)}
                className="hidden lg:inline-flex min-h-11 items-center gap-2 rounded-full px-3 text-sm font-semibold text-fg/80 hover:bg-surface-2"
              >
                {fit ? <Maximize2 className="size-4" aria-hidden /> : <Minimize2 className="size-4" aria-hidden />}
                {fit ? t.detail.larger : t.detail.fit}
              </button>
            </div>
            {/* phones: the page scrolls inside a capped frame so the values
                list is never a whole A4 page away; desktop: full column */}
            <div
              className={cn(
                "w-full max-h-[60dvh] overflow-y-auto rounded-card lg:max-h-none lg:overflow-visible",
                fit && "lg:w-[min(100%,calc((100dvh_-_9rem)*var(--ar)))]",
              )}
              style={{ "--ar": aspect.toFixed(4) } as React.CSSProperties}
            >
              <PageViewer
                reportId={r.id}
                page={page}
                items={pageItems?.items ?? []}
                activeIndex={active}
                onActivate={setActive}
                busy={page.status === "extracting"}
                sent={showSent && !!page.redaction}
              />
            </div>
            {showSent && page.redaction && (
              <p className="text-sm text-muted" data-testid="sent-caption">
                {page.redaction.boxes.length ? t.detail.sent.caption(page.redaction.boxes.length) : t.detail.sent.none}
              </p>
            )}
          </section>

          {/* on phones the next step sits above the tall image until the
              page is read; once read, values follow the image naturally */}
          <aside
            className={cn(
              "min-w-0 lg:sticky lg:top-20 lg:max-h-[calc(100dvh-6rem)] lg:overflow-y-auto",
              page.status !== "extracted" && "order-first lg:order-none",
            )}
          >
            <ReadPanel
              reportId={r.id}
              page={page}
              pageItems={pageItems}
              itemsError={items.error}
              itemsPending={items.isPending}
              eligible={eligible}
              busy={busy}
              extractPending={extract.isPending}
              onExtract={runExtract}
              notice={notice}
              activeIndex={active}
              onActivate={setActive}
              consented={consented}
            />
          </aside>
        </div>
      )}

      {/* once anything was read, show what the accumulated record implies */}
      {r.status === "done" && pages.some((p) => p.status === "extracted") && <PrecautionsSection />}

      <div className="border-t border-border pt-4">
        <DeleteReport report={r} />
      </div>
    </Layout>
  );
}
