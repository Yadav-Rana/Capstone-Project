"use client";

import { useState } from "react";
import { ChevronDown, Search } from "lucide-react";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { Page, PageHeader } from "@/components/page";
import { useT } from "@/i18n/client";
import { useGlossary } from "@/lib/api/glossary";
import type { GlossaryEntry } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { ErrorNote } from "@/features/reports/error-note";
import { EntryDetails } from "./entry-details";

function matches(entry: GlossaryEntry, needle: string): boolean {
  const n = needle.trim().toLowerCase();
  if (!n) return true;
  return entry.name.toLowerCase().includes(n) || entry.code === n;
}

/** Browse every glossary entry: search by name, filter by body system,
 * expand one to read it. Static vetted content in the interface language. */
export function GlossaryScreen() {
  const t = useT();
  const g = useGlossary();
  const [needle, setNeedle] = useState("");
  const [category, setCategory] = useState("all");
  const entries = g.data?.entries ?? [];
  const categories = [...new Set(entries.map((e) => e.category))];
  const active = categories.includes(category) ? category : "all";
  const shown = entries.filter((e) => (active === "all" || e.category === active) && matches(e, needle));

  return (
    <Page width="reading" className="gap-5">
      <PageHeader title={t.glossary.title} lead={t.glossary.lead} />
      {g.isPending && (
        <SkeletonGroup className="flex flex-col gap-5">
          <Skeleton className="h-12 rounded-2xl" />
          <span className="flex gap-2">
            {[0, 1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-11 w-24 rounded-full" />
            ))}
          </span>
          <span className="flex flex-col gap-2">
            {[0, 1, 2, 3, 4, 5].map((i) => (
              <Skeleton key={i} className="h-16 rounded-2xl" />
            ))}
          </span>
        </SkeletonGroup>
      )}
      {g.error && <ErrorNote error={g.error} />}
      {g.data && (
        <>
          <label className="flex items-center gap-2 rounded-2xl border border-border bg-surface px-4 min-h-12 focus-within:border-accent">
            <Search className="size-5 text-muted shrink-0" aria-hidden />
            <input
              type="search"
              value={needle}
              onChange={(e) => setNeedle(e.target.value)}
              placeholder={t.glossary.searchHint}
              aria-label={t.glossary.search}
              className="w-full bg-transparent text-base outline-none"
              data-testid="glossary-search"
            />
          </label>
          <div className="flex gap-2 overflow-x-auto -mx-1 px-1 pb-1" role="group" aria-label={t.trends.filterLabel}>
            {["all", ...categories].map((c) => (
              <button
                key={c}
                type="button"
                aria-pressed={active === c}
                onClick={() => setCategory(c)}
                className={cn(
                  "min-h-11 shrink-0 rounded-full border px-4 text-sm font-semibold",
                  active === c ? "bg-accent text-accent-fg border-accent" : "bg-surface border-border text-fg/80 hover:bg-surface-2",
                )}
              >
                {t.trends.categories[c] ?? c}
              </button>
            ))}
          </div>
          <p className="text-sm text-muted" aria-live="polite">
            {t.glossary.count(shown.length)}
          </p>
          {shown.length === 0 ? (
            <p className="text-muted">{t.glossary.noMatch}</p>
          ) : (
            <ul className="flex flex-col gap-2" data-testid="glossary-list">
              {shown.map((e) => (
                <li key={e.code}>
                  <details className="group rounded-2xl border border-border bg-surface open:border-accent" data-testid={`glossary-${e.code}`}>
                    <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 min-h-14 rounded-2xl [&::-webkit-details-marker]:hidden">
                      <span>
                        <span className="font-bold">{e.name}</span>
                        <span className="block text-xs text-muted">
                          {t.trends.categories[e.category] ?? e.category} · {e.unit}
                        </span>
                      </span>
                      <ChevronDown className="size-5 shrink-0 text-muted transition-transform group-open:rotate-180" aria-hidden />
                    </summary>
                    <div className="px-4 pb-4">
                      <EntryDetails entry={e} />
                    </div>
                  </details>
                </li>
              ))}
            </ul>
          )}
          <p className="text-xs text-muted">{t.glossary.disclaimer}</p>
        </>
      )}
    </Page>
  );
}
