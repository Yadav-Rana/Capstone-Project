"use client";

import { useT } from "@/i18n/client";
import type { GlossaryEntry } from "@/lib/api/types";

/** The vetted text of one glossary entry, as-is: what / why / (high, low) /
 * affects, and the MedlinePlus page(s) it was written from. Shared by the
 * glossary screen, the trend cards and the per-value explanation panel;
 * the caller decides whether the high/low paragraphs are shown. */
export function EntryDetails({
  entry,
  showRanges = true,
  compact = false,
}: {
  entry: GlossaryEntry;
  showRanges?: boolean;
  compact?: boolean;
}) {
  const t = useT();
  const h = compact ? "text-xs font-semibold text-fg/80" : "text-sm font-semibold";
  const p = compact ? "text-sm leading-relaxed" : "leading-relaxed";
  return (
    <div className="flex flex-col gap-3">
      <section>
        <h4 className={h}>{t.explain.what}</h4>
        <p className={p}>{entry.what}</p>
      </section>
      <section>
        <h4 className={h}>{t.explain.why}</h4>
        <p className={p}>{entry.why}</p>
      </section>
      {showRanges && (
        <>
          <section>
            <h4 className={h}>{t.glossary.high}</h4>
            <p className={p}>{entry.high}</p>
          </section>
          <section>
            <h4 className={h}>{t.glossary.low}</h4>
            <p className={p}>{entry.low}</p>
          </section>
        </>
      )}
      <section>
        <h4 className={h}>{t.explain.affects}</h4>
        <p className={p}>{entry.affects}</p>
      </section>
      <Sources entry={entry} />
    </div>
  );
}

/** "hemoglobin-test" / "dengue.html" -> "hemoglobin test" / "dengue": each
 * link gets the page's own name, so two sources are never two identical
 * links (screen readers read link text, not hrefs). */
function pageName(url: string): string {
  const slug = url.split("/").filter(Boolean).pop() ?? url;
  return slug.replace(/\.html?$/, "").replace(/-/g, " ");
}

export function Sources({ entry }: { entry: GlossaryEntry }) {
  const t = useT();
  return (
    <p className="text-xs text-muted">
      {t.explain.source}: {t.explain.sourceName}
      {" – "}
      {entry.sources.map((url, i) => (
        <span key={url}>
          {i > 0 && " · "}
          <a href={url} target="_blank" rel="noopener noreferrer" className="underline decoration-dotted underline-offset-2 hover:text-fg">
            {pageName(url)}
          </a>
        </span>
      ))}
    </p>
  );
}
