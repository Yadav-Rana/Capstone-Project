"use client";

import { Activity, Droplets, HeartPulse } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Badge, type Tone } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { ButtonLink } from "@/components/ui/button";
import { useT } from "@/i18n/client";
import type { Dictionary } from "@/i18n/dictionaries";
import type { Prediction } from "@/lib/api/types";

const bandTone: Record<string, Tone> = { no_action: "sage", watch: "warn", discuss: "bad" };
const icons: Record<Prediction["condition"], LucideIcon> = {
  blood_sugar: Droplets,
  heart: HeartPulse,
  blood_pressure: Activity,
};

function driverLine(d: Prediction["drivers"][number], t: Dictionary): string {
  const s = t.precautions;
  const name = s.driverName[d.name] ?? d.name;
  if (d.name.startsWith("findrisc.")) return `${name} · ${s.points(Number(d.value))}`;
  if (d.name.startsWith("trend.")) {
    const what = s.trendValue[String(d.value)] ?? String(d.value);
    return d.latest != null ? `${name} · ${what} (${s.latest(d.latest)})` : `${name} · ${what}`;
  }
  if (d.value === "yes") return name;
  return `${name} · ${d.value}`;
}

/** One precaution per tracked condition: a band, what drove it, or what is
 * still missing. Never a probability, never a disease label (PLAN §7). */
export function PrecautionCard({ prediction: p }: { prediction: Prediction }) {
  const t = useT();
  const s = t.precautions;
  const Icon = icons[p.condition];
  const computed = p.status === "computed" && p.band != null;
  const missing = p.missing.map((k) => s.missing[k] ?? k);
  const needsProfile = p.missing.some((k) => k.startsWith("profile."));
  const needsReading = p.missing.includes("blood_pressure") || p.missing.includes("series.glucose");
  return (
    <Card className="p-5 flex flex-col gap-3" data-testid={`precaution-${p.condition}`}>
      {/* the band wraps under the title on a narrow card instead of
          squeezing the title into a column of single words */}
      <div className="flex flex-wrap items-start gap-x-3 gap-y-2">
        <span aria-hidden className="size-11 rounded-2xl bg-accent-soft text-accent-strong grid place-items-center shrink-0">
          <Icon className="size-6" />
        </span>
        <div className="min-w-40 flex-1">
          <h3 className="font-bold leading-tight">{s.condition[p.condition]}</h3>
          <p className="text-xs text-muted mt-0.5">{s.conditionHint[p.condition]}</p>
        </div>
        <div className="shrink-0 pt-1">
          {computed ? (
            <Badge tone={bandTone[p.band!]}>{s.bands[p.band!]}</Badge>
          ) : (
            <Badge tone="neutral">{s.status[p.status]}</Badge>
          )}
        </div>
      </div>

      {computed && p.drivers.length > 0 && (
        <div className="text-sm">
          <p className="font-semibold text-fg/80">{s.drivers}</p>
          <ul className="mt-1 flex flex-col gap-0.5 text-muted">
            {p.drivers.map((d, i) => (
              <li key={i}>{driverLine(d, t)}</li>
            ))}
          </ul>
        </div>
      )}

      {p.status === "not_applicable" && p.condition === "heart" && (
        <p className="text-sm text-muted">{s.notApplicableAge}</p>
      )}

      {p.status === "insufficient" && missing.length > 0 && (
        <div className="text-sm">
          <p className="text-muted">{s.missingLead}</p>
          <ul className="mt-1 flex flex-wrap gap-1.5">
            {missing.map((m) => (
              <li key={m}>
                <Badge tone="info">{m}</Badge>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex flex-wrap gap-2">
            {needsProfile && (
              <ButtonLink href="/profile" variant="secondary" className="min-h-11 px-4 text-sm">
                {s.fillProfile}
              </ButtonLink>
            )}
            {needsReading && (
              <ButtonLink href="/speak" variant="ghost" className="min-h-11 px-4 text-sm">
                {s.logReading}
              </ButtonLink>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}
