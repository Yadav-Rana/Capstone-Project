"use client";

import { useState } from "react";
import Link from "next/link";
import { ButtonLink } from "@/components/ui/button";
import { CardsSkeleton } from "@/components/ui/skeleton";
import { useT } from "@/i18n/client";
import { useTrends } from "@/lib/api/trends";
import { cn } from "@/lib/cn";
import { useReveal } from "@/lib/motion";
import { ErrorNote } from "@/features/reports/error-note";
import { TrendCard } from "./trend-card";

/** Every checked lab value, one card per LOINC-grouped test, filterable by
 * body system. Says honestly what is not shown: values still unchecked,
 * names not grouped yet, values whose unit did not fit the test. */
export function TrendResults() {
  const t = useT();
  const s = t.trends;
  const trends = useTrends();
  const [category, setCategory] = useState("all");
  const data = trends.data;
  const categories = data ? [...new Set(data.series.map((x) => x.category))] : [];
  const active = categories.includes(category) ? category : "all";
  const shown = data?.series.filter((x) => active === "all" || x.category === active) ?? [];
  const grid = useReveal<HTMLDivElement>(`${active}:${shown.length}`);

  return (
    <section className="flex flex-col gap-3" aria-label={s.results} data-testid="trend-results">
      <div>
        <h2 className="text-xl font-bold">{s.results}</h2>
        <p className="text-sm text-muted mt-0.5">{s.resultsLead}</p>
      </div>
      {trends.isPending && <CardsSkeleton cards={2} body="h-44" />}
      {trends.error && <ErrorNote error={trends.error} />}
      {data && (
        <>
          {data.unchecked > 0 && (
            <div className="flex flex-wrap items-center gap-3 rounded-2xl bg-warn-soft px-4 py-3" data-testid="trend-unchecked">
              <p className="text-sm font-medium text-warn flex-1 min-w-48">{s.unchecked(data.unchecked)}</p>
              <ButtonLink href="/reports" variant="secondary" className="min-h-11 px-4 text-sm">
                {s.checkNow}
              </ButtonLink>
            </div>
          )}
          {data.series.length === 0 ? (
            <p className="text-muted">{s.noResults}</p>
          ) : (
            <>
              {categories.length > 1 && (
                <div className="flex gap-2 overflow-x-auto -mx-1 px-1 pb-1" role="group" aria-label={s.filterLabel}>
                  {["all", ...categories].map((c) => (
                    <button
                      key={c}
                      type="button"
                      aria-pressed={active === c}
                      onClick={() => setCategory(c)}
                      className={cn(
                        "min-h-11 shrink-0 rounded-full border px-4 text-sm font-semibold",
                        active === c
                          ? "bg-accent text-accent-fg border-accent"
                          : "bg-surface border-border text-fg/80 hover:bg-surface-2",
                      )}
                    >
                      {s.categories[c] ?? c}
                    </button>
                  ))}
                </div>
              )}
              <div ref={grid} className="grid gap-3 md:grid-cols-2 items-start">
                {shown.map((series) => (
                  <TrendCard key={series.code} series={series} />
                ))}
              </div>
            </>
          )}
          {data.unmapped.length > 0 && (
            <p className="text-xs text-muted">{s.unmapped(data.unmapped.map((u) => u.name).join(", "))}</p>
          )}
          {data.skipped_units > 0 && <p className="text-xs text-muted">{s.skippedUnits(data.skipped_units)}</p>}
          {data.skipped_unusual > 0 && <p className="text-xs text-muted">{s.skippedUnusual(data.skipped_unusual)}</p>}
          <Link href="/glossary" className="min-h-11 inline-flex items-center self-start text-sm font-semibold text-accent-strong">
            {s.aboutTests}
          </Link>
        </>
      )}
    </section>
  );
}
