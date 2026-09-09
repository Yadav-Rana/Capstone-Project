"use client";

import { Spinner } from "@/components/ui/spinner";
import { useVitals } from "@/lib/api/vitals";
import type { Vital } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { strings } from "@/lib/strings";
import { ErrorNote } from "@/features/reports/error-note";
import { PrecautionsSection } from "./precautions-section";

function vitalText(v: Vital): string {
  const name = strings.speak.vitalKind[v.kind] ?? v.kind;
  const value = v.value2 != null ? `${v.value}/${v.value2}` : `${v.value}`;
  return `${name} · ${value}${v.unit ? ` ${v.unit}` : ""}`;
}

export function TrendsScreen() {
  const s = strings.trends;
  const vitals = useVitals();
  return (
    <div className="flex flex-col gap-8">
      <section>
        <h1 className="text-3xl font-bold">{s.title}</h1>
        <p className="text-muted mt-1">{s.lead}</p>
      </section>

      <PrecautionsSection />

      <section className="flex flex-col gap-2" aria-label={s.logged}>
        <h2 className="text-xl font-bold">{s.logged}</h2>
        {vitals.isPending && <Spinner />}
        {vitals.error && <ErrorNote error={vitals.error} />}
        {vitals.data && vitals.data.length === 0 && <p className="text-muted">{s.noVitals}</p>}
        <ul className="flex flex-col gap-2">
          {(vitals.data ?? []).map((v) => (
            <li
              key={v.id}
              className="flex items-center justify-between gap-3 rounded-2xl border border-border bg-surface px-4 py-3"
            >
              <span className="font-semibold">{vitalText(v)}</span>
              <span className="text-xs text-muted">{formatDate(v.measured_at)}</span>
            </li>
          ))}
        </ul>
        {(vitals.data?.length ?? 0) > 0 && <p className="text-xs text-muted">{s.chartsSoon}</p>}
      </section>
    </div>
  );
}
