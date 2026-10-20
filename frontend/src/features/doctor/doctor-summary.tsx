"use client";

import { Printer } from "lucide-react";
import { Button } from "@/components/ui/button";
import { CardSkeleton } from "@/components/ui/skeleton";
import { Page, PageHeader } from "@/components/page";
import { useLocale, useT } from "@/i18n/client";
import { authClient } from "@/lib/auth/client";
import { usePredictions, useProfile } from "@/lib/api/predictions";
import { useReports } from "@/lib/api/reports";
import { useTrends } from "@/lib/api/trends";
import { useVitals } from "@/lib/api/vitals";
import type { TrendPoint, TrendSeries } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { ErrorNote } from "@/features/reports/error-note";
import { formatValue } from "@/features/trends/trend-card";

const outside = (p: TrendPoint) => p.flag === "low" || p.flag === "high";

// short sections never split across pages; a long one (the test history)
// must be allowed to, or the browser pushes it whole onto the next page and
// leaves the first one mostly blank - its rows still never split
function Section({ title, long = false, children }: { title: string; long?: boolean; children: React.ReactNode }) {
  return (
    <section className={`flex flex-col gap-2 ${long ? "" : "break-inside-avoid"}`}>
      <h2 className="text-base font-bold border-b border-border pb-1 break-after-avoid">{title}</h2>
      {children}
    </section>
  );
}

const th = "py-1.5 pr-3 text-left text-xs font-semibold text-muted";
const td = "py-1.5 pr-3 align-top";

/** A doctor-legible one-pager (PROJECT_OVERVIEW contribution 4): flagged
 * latest values, every test's latest vs previous, recent logged readings,
 * precaution bands and the reports it came from. Built from CHECKED values
 * only, printed through the browser ("Save as PDF") so every script shapes
 * correctly. */
export function DoctorSummary() {
  const t = useT();
  const s = t.doctor;
  const locale = useLocale();
  const { data: session } = authClient.useSession();
  const trends = useTrends();
  const vitals = useVitals();
  const predictions = usePredictions();
  const profile = useProfile();
  const reports = useReports();

  const pending = trends.isPending || vitals.isPending || predictions.isPending || profile.isPending || reports.isPending;
  const error = trends.error ?? vitals.error ?? predictions.error ?? profile.error ?? reports.error;
  const header = (
    <PageHeader
      className="print:hidden"
      title={s.title}
      lead={s.lead}
      action={
        <Button onClick={() => window.print()} disabled={pending || !!error} data-testid="doctor-print">
          <Printer className="size-5" aria-hidden /> {s.print}
        </Button>
      }
    />
  );
  // the header stays put while the sheet loads, so the tab switch does not
  // collapse the page to a dot and jump back
  if (pending || error) {
    return (
      <Page width="reading" className="gap-5">
        {header}
        {error ? <ErrorNote error={error} /> : <CardSkeleton body="h-96" />}
      </Page>
    );
  }

  const series = trends.data!.series;
  const flagged = series.filter((x) => outside(x.points[x.points.length - 1]));
  const p = profile.data!;
  const age = p.birth_year ? new Date().getFullYear() - p.birth_year : null;
  const range = (pt: TrendPoint) =>
    pt.ref_low != null || pt.ref_high != null
      ? `${pt.ref_low != null ? formatValue(pt.ref_low, locale) : "…"} – ${pt.ref_high != null ? formatValue(pt.ref_high, locale) : "…"}`
      : "—";
  const valueCell = (x: TrendSeries, pt: TrendPoint | undefined) =>
    pt ? (
      <>
        <span className="font-semibold tabular-nums">{formatValue(pt.value, locale)}</span>{" "}
        <span className="text-muted">{x.unit}</span>
        {outside(pt) && <span className="ml-1 font-semibold">({pt.flag === "high" ? "↑" : "↓"} {t.detail.range[pt.flag]})</span>}
        <span className="block text-xs text-muted">{formatDate(pt.at, locale)}</span>
      </>
    ) : (
      "—"
    );
  const recentVitals = (vitals.data ?? []).slice(0, 8);
  const computed = (predictions.data ?? []).filter((x) => x.status === "computed" && x.band);
  const usedReports = new Set(series.flatMap((x) => x.points.map((pt) => pt.report_id)));
  const reportList = (reports.data ?? []).filter((r) => usedReports.has(r.id));

  return (
    <Page width="reading" className="gap-5" data-testid="doctor-summary">
      {header}

      <article className="flex flex-col gap-5 rounded-card border border-border bg-surface p-5 print:border-0 print:p-0 print:rounded-none">
        <header className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h2 className="text-xl font-bold">{s.heading}</h2>
            <p className="text-sm">
              <span className="text-muted">{s.patient}: </span>
              <span className="font-semibold">{session?.user?.name ?? ""}</span>
              {age != null && ` · ${s.age(age)}`}
              {p.sex && ` · ${s.sex[p.sex]}`}
            </p>
          </div>
          <p className="text-xs text-muted">{s.prepared(formatDate(new Date().toISOString(), locale))}</p>
        </header>
        <p className="text-xs text-muted">{s.source}</p>
        {trends.data!.unchecked > 0 && <p className="text-xs text-muted">{s.unchecked(trends.data!.unchecked)}</p>}

        {series.length === 0 ? (
          <p className="text-muted">{s.empty}</p>
        ) : (
          <>
            <Section title={s.flagged}>
              {flagged.length === 0 ? (
                <p className="text-sm">{s.noFlagged}</p>
              ) : (
                <ul className="flex flex-col gap-1 text-sm" data-testid="doctor-flagged">
                  {flagged.map((x) => {
                    const last = x.points[x.points.length - 1];
                    return (
                      <li key={x.code}>
                        <span className="font-semibold">{x.name}</span>: {valueCell(x, last)}
                        <span className="text-xs text-muted">
                          {t.detail.rangeLabel}: {range(last)}
                        </span>
                      </li>
                    );
                  })}
                </ul>
              )}
            </Section>

            <Section title={s.history} long>
              <div className="overflow-x-auto">
                <table className="w-full text-sm" data-testid="doctor-history">
                  <thead>
                    <tr>
                      <th className={th}>{s.test}</th>
                      <th className={th}>{s.latest}</th>
                      <th className={th}>{s.previous}</th>
                      <th className={th}>{t.detail.rangeLabel}</th>
                      <th className={th}>{s.results}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {series.map((x) => {
                      const last = x.points[x.points.length - 1];
                      const prev = x.points.length > 1 ? x.points[x.points.length - 2] : undefined;
                      return (
                        <tr key={x.code} className="border-t border-border break-inside-avoid">
                          <td className={`${td} font-semibold`}>{x.name}</td>
                          <td className={td}>{valueCell(x, last)}</td>
                          <td className={td}>{valueCell(x, prev)}</td>
                          <td className={`${td} text-muted whitespace-nowrap`}>{range(last)}</td>
                          <td className={`${td} tabular-nums`}>{x.points.length}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Section>
          </>
        )}

        <Section title={s.vitals}>
          {recentVitals.length === 0 ? (
            <p className="text-sm text-muted">{s.noVitals}</p>
          ) : (
            <ul className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
              {recentVitals.map((v) => (
                <li key={v.id} className="flex justify-between gap-3">
                  <span>
                    {t.speak.vitalKind[v.kind] ?? v.kind}:{" "}
                    <span className="font-semibold tabular-nums">{v.value2 != null ? `${v.value}/${v.value2}` : v.value}</span>
                    {v.unit && <span className="text-muted"> {v.unit}</span>}
                  </span>
                  <span className="text-xs text-muted">{formatDate(v.measured_at, locale)}</span>
                </li>
              ))}
            </ul>
          )}
        </Section>

        {computed.length > 0 && (
          <Section title={s.precautions}>
            <ul className="flex flex-col gap-1 text-sm">
              {computed.map((x) => (
                <li key={x.condition}>
                  <span className="font-semibold">{t.precautions.condition[x.condition]}</span>:{" "}
                  {t.precautions.bands[x.band!]}{" "}
                  <span className="text-xs text-muted">({x.model_id})</span>
                </li>
              ))}
            </ul>
          </Section>
        )}

        {reportList.length > 0 && (
          <Section title={s.reports}>
            <ul className="flex flex-col gap-0.5 text-sm">
              {reportList.map((r) => (
                <li key={r.id}>
                  {r.filename} <span className="text-xs text-muted">· {formatDate(r.created_at, locale)}</span>
                </li>
              ))}
            </ul>
          </Section>
        )}

        <p className="text-xs text-muted border-t border-border pt-2">{s.disclaimer}</p>
      </article>
    </Page>
  );
}
