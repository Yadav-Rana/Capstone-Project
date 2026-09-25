"use client";

import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { Page, PageHeader, Section } from "@/components/page";
import { useLocale, useT } from "@/i18n/client";
import type { Dictionary } from "@/i18n/dictionaries";
import { useVitals } from "@/lib/api/vitals";
import type { Vital } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { ErrorNote } from "@/features/reports/error-note";
import { TrendResults } from "@/features/trends/trend-results";
import { PrecautionsSection } from "./precautions-section";

function vitalText(v: Vital, t: Dictionary): string {
  const name = t.speak.vitalKind[v.kind] ?? v.kind;
  const value = v.value2 != null ? `${v.value}/${v.value2}` : `${v.value}`;
  return `${name} · ${value}${v.unit ? ` ${v.unit}` : ""}`;
}

export function TrendsScreen() {
  const t = useT();
  const locale = useLocale();
  const s = t.trends;
  const vitals = useVitals();
  return (
    <Page className="gap-8">
      <PageHeader title={s.title} lead={s.lead} />

      <TrendResults />

      <PrecautionsSection />

      <Section title={s.logged} aria-label={s.logged}>
        {vitals.isPending && (
          <SkeletonGroup className="flex flex-col gap-2">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-12 rounded-2xl" />
            ))}
          </SkeletonGroup>
        )}
        {vitals.error && <ErrorNote error={vitals.error} />}
        {vitals.data && vitals.data.length === 0 && <p className="text-muted">{s.noVitals}</p>}
        <ul className="flex flex-col gap-2">
          {(vitals.data ?? []).map((v) => (
            <li
              key={v.id}
              className="flex items-center justify-between gap-3 rounded-2xl border border-border bg-surface px-4 py-3"
            >
              <span className="font-semibold">{vitalText(v, t)}</span>
              <span className="text-xs text-muted">{formatDate(v.measured_at, locale)}</span>
            </li>
          ))}
        </ul>
      </Section>
    </Page>
  );
}
