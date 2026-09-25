"use client";

import { TextSkeleton } from "@/components/ui/skeleton";
import { useT } from "@/i18n/client";
import { useExplanation } from "@/lib/api/glossary";
import type { Item } from "@/lib/api/types";
import { printedRange } from "@/lib/format";
import { ErrorNote } from "@/features/reports/error-note";
import { EntryDetails } from "./entry-details";

/** The grounded explanation of one value (backend app/explain.py): the
 * vetted glossary entry, and - only once the value is checked - how it
 * compares with the range printed on THIS report plus the matching
 * paragraph. Nothing here is generated; the API returns the glossary text
 * and the comparison, this component only lays them out. */
export function ExplanationPanel({ reportId, item }: { reportId: string; item: Item }) {
  const t = useT();
  const q = useExplanation(reportId, item.id, true);
  if (q.isPending) return <TextSkeleton lines={5} className="mt-3 rounded-2xl border border-border bg-surface px-4 py-3" />;
  if (q.error) return <ErrorNote error={q.error} />;
  const ex = q.data;
  const range = printedRange(item.review, t);
  const status = item.review.status;
  return (
    <div className="mt-3 flex flex-col gap-3 rounded-2xl border border-border bg-surface px-4 py-3" data-testid="explanation">
      <h3 className="font-bold leading-tight">{ex.entry.name}</h3>
      {ex.result ? (
        <div className="rounded-xl bg-accent-soft/40 px-3 py-2" data-testid="explanation-result" data-flag={ex.result.flag}>
          <p className="text-sm font-semibold">
            {ex.result.flag === "none" || !range ? t.explain.result.none : t.explain.result[ex.result.flag](range)}
          </p>
          {ex.result.meaning && <p className="mt-1 text-sm leading-relaxed">{ex.result.meaning}</p>}
          <p className="mt-1 text-xs text-muted">{t.explain.doctorDecides}</p>
        </div>
      ) : (
        <p className="rounded-xl bg-warn-soft px-3 py-2 text-sm font-medium text-warn" data-testid="explanation-gate">
          {status === "rejected" ? t.explain.removed : t.explain.checkFirst}
        </p>
      )}
      <EntryDetails entry={ex.entry} showRanges={false} compact />
    </div>
  );
}
