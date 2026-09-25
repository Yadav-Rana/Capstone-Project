"use client";

import { CardsSkeleton } from "@/components/ui/skeleton";
import { usePredictions } from "@/lib/api/predictions";
import { useT } from "@/i18n/client";
import { useReveal } from "@/lib/motion";
import { ErrorNote } from "@/features/reports/error-note";
import { PrecautionCard } from "./precaution-card";

/** The three precaution cards + the mandatory framing text. Used on the
 * Trends page and under a processed report. */
export function PrecautionsSection({ heading = true }: { heading?: boolean }) {
  const predictions = usePredictions();
  const grid = useReveal<HTMLDivElement>(predictions.data?.length ?? 0);
  const s = useT().precautions;
  return (
    <section className="flex flex-col gap-3" aria-label={s.title}>
      {heading && (
        <div>
          <h2 className="text-xl font-bold">{s.title}</h2>
          <p className="text-sm text-muted mt-0.5">{s.lead}</p>
        </div>
      )}
      {predictions.isPending && <CardsSkeleton cards={3} className="xl:grid-cols-3" body="h-24" />}
      {predictions.error && <ErrorNote error={predictions.error} />}
      {predictions.data && (
        <>
          <div ref={grid} className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {predictions.data.map((p) => (
              <PrecautionCard key={p.condition} prediction={p} />
            ))}
          </div>
          <p className="text-xs text-muted">{s.unverifiedNote}</p>
          <p className="text-xs text-muted">{s.disclaimer}</p>
        </>
      )}
    </section>
  );
}
