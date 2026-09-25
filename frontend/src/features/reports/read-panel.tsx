"use client";

import Link from "next/link";
import { Check, RotateCcw, ShieldOff, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

import { useT } from "@/i18n/client";
import type { Page, PageItems } from "@/lib/api/types";
import { ErrorNote } from "./error-note";
import { ItemsList } from "./items-list";

/** Placeholder rows shaped like the values list, so the panel shows what is
 * coming instead of a lone spinner while the engine works. */
function SkeletonRows() {
  return (
    <ul aria-hidden className="flex flex-col gap-2 animate-pulse">
      {[0.8, 0.6, 0.7].map((w, i) => (
        <li key={i} className="rounded-2xl bg-surface-2/70 px-4 py-3">
          <div className="flex items-center justify-between gap-3">
            <span className="h-4 rounded bg-border" style={{ width: `${w * 100}%` }} />
            <span className="h-6 w-12 rounded bg-border" />
          </div>
          <span className="mt-2 block h-3 w-24 rounded bg-border/70" />
        </li>
      ))}
    </ul>
  );
}

/**
 * The right-hand panel of the report page: the ONE place a page's next step
 * lives. Every page state renders something substantive here - pending
 * (what the AI read gives you + the button), reading (progress + skeleton),
 * failed (why + retry) and read (the values list).
 */
export function ReadPanel({
  reportId,
  page,
  pageItems,
  itemsError,
  itemsPending,
  eligible,
  busy,
  extractPending,
  onExtract,
  notice,
  activeIndex,
  onActivate,
  consented,
}: {
  reportId: string;
  page: Page;
  pageItems: PageItems | undefined;
  itemsError: unknown;
  itemsPending: boolean;
  eligible: number;
  busy: boolean;
  extractPending: boolean;
  onExtract: () => void;
  notice: string | null;
  activeIndex: number | null;
  onActivate: (i: number | null) => void;
  consented: boolean | undefined; // undefined while preferences load
}) {
  const s = useT().detail;
  const noticeEl = notice && (
    <p role="status" className="text-sm font-medium text-fg/80">
      {notice}
    </p>
  );

  if (page.status === "extracting") {
    return (
      <Card className="p-5 flex flex-col gap-4" data-testid="read-panel">
        <div className="flex items-start gap-3">
          <span aria-hidden className="mt-0.5 size-8 shrink-0 rounded-full bg-accent-soft text-accent-strong grid place-items-center animate-pulse">
            <Sparkles className="size-4" />
          </span>
          <div>
            <h2 className="text-lg font-bold leading-snug">{s.panel.readingTitle}</h2>
            <p className="text-sm text-muted mt-1">{s.panel.readingLead}</p>
          </div>
        </div>
        <SkeletonRows />
      </Card>
    );
  }

  if (page.status === "failed") {
    return (
      <Card className="p-5 flex flex-col gap-4 border-bad/30" data-testid="read-panel">
        <div>
          <h2 className="text-lg font-bold text-bad leading-snug">{s.pageFailed}</h2>
          <p className="text-sm text-muted mt-1">{s.panel.failedLead}</p>
        </div>
        <Button variant="secondary" onClick={onExtract} disabled={extractPending || busy} data-testid="extract-button">
          <RotateCcw className="size-5" aria-hidden /> {s.tryAgain}
        </Button>
        {noticeEl}
      </Card>
    );
  }

  if (page.status === "pending") {
    if (page.kind !== "scanned") {
      return (
        <Card className="p-5" data-testid="read-panel">
          <p className="text-muted">{s.panel.digitalPending}</p>
          {noticeEl}
        </Card>
      );
    }
    if (consented === false) {
      return (
        <Card className="p-5 flex flex-col gap-4" data-testid="read-panel">
          <div className="flex items-start gap-3">
            <ShieldOff className="size-6 mt-0.5 shrink-0 text-muted" aria-hidden />
            <div>
              <h2 className="text-lg font-bold leading-snug">{s.panel.needConsentTitle}</h2>
              <p className="text-sm text-muted mt-1">{s.panel.needConsentLead}</p>
            </div>
          </div>
          <Link
            href={`/consent?next=/reports/${reportId}`}
            className="min-h-12 inline-flex items-center justify-center rounded-full bg-accent-soft px-5 font-semibold text-accent-strong"
            data-testid="consent-needed"
          >
            {s.panel.needConsentLink}
          </Link>
          {noticeEl}
        </Card>
      );
    }
    return (
      <Card className="p-5 flex flex-col gap-4" data-testid="read-panel">
        <div>
          <h2 className="text-lg font-bold leading-snug">{s.panel.pendingTitle}</h2>
          <p className="text-sm text-muted mt-1">{s.panel.pendingLead}</p>
        </div>
        <ul className="flex flex-col gap-2 text-sm">
          {s.panel.pendingBullets.map((b) => (
            <li key={b} className="flex items-start gap-2">
              <Check className="size-4 mt-0.5 shrink-0 text-accent" aria-hidden />
              <span>{b}</span>
            </li>
          ))}
        </ul>
        <Button size="lg" onClick={onExtract} disabled={extractPending || busy} data-testid="extract-button">
          <Sparkles className="size-5" aria-hidden /> {eligible > 1 ? s.readAll(eligible) : s.readWithAi}
        </Button>
        <p className="text-xs text-muted">
          {s.panel.pendingTime}
          {eligible > 1 && ` ${s.panel.multi(eligible)}`}
        </p>
        {noticeEl}
      </Card>
    );
  }

  // extracted
  if (itemsError) return <ErrorNote error={itemsError} />;
  if (!pageItems) {
    return (
      <Card className="p-5" data-testid="read-panel">
        {itemsPending ? (
          <span role="status" aria-live="polite" className="flex flex-col gap-3">
            <span className="sr-only">{s.loadingValues}</span>
            <SkeletonRows />
          </span>
        ) : (
          <p className="text-muted">{s.noItems}</p>
        )}
      </Card>
    );
  }
  return (
    <Card className="p-4 sm:p-5" data-testid="read-panel">
      <ItemsList reportId={reportId} pageInfo={page} page={pageItems} activeIndex={activeIndex} onActivate={onActivate} />
      {noticeEl}
    </Card>
  );
}
