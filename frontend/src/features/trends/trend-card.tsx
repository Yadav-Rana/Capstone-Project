"use client";

import { useState, useSyncExternalStore } from "react";
import { CartesianGrid, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { useLocale, useT } from "@/i18n/client";
import { intlLocales, type Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";
import type { TrendFlag, TrendPoint, TrendSeries } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { TestInfo } from "@/features/glossary/test-info";

const noop = () => () => {};
// Recharts measures its container: render the chart only once mounted so
// the server pass never produces a zero-size chart
function useMounted() {
  return useSyncExternalStore(noop, () => true, () => false);
}

function reducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function formatValue(v: number, locale: Locale): string {
  return v.toLocaleString(intlLocales[locale], { maximumFractionDigits: Math.abs(v) >= 100 ? 0 : 2 });
}

const outside = (flag: TrendFlag) => flag === "low" || flag === "high";

/** 3-5 round tick values (1/2/2.5/5 x 10^n steps) covering [lo, hi]. */
function niceTicks(lo: number, hi: number): number[] {
  const span = hi - lo || Math.abs(hi) || 1;
  const raw = span / 3;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  const ticks: number[] = [];
  for (let v = Math.floor(lo / step) * step; v <= hi + step * 0.999; v += step) {
    ticks.push(Number(v.toFixed(10)));
  }
  return ticks;
}

type Datum = TrendPoint & { t: number };

/** In-range: a solid dot with a surface ring. Outside the printed range: a
 * larger hollow diamond - shape as well as colour, so the flag never rests
 * on telling sage from amber (the pair is too close for red-green CVD). */
function Dot({ cx, cy, payload }: { cx?: number; cy?: number; payload?: Datum }) {
  if (cx == null || cy == null || !payload) return <g />;
  if (outside(payload.flag)) {
    const r = 7;
    return (
      <path
        d={`M${cx},${cy - r} L${cx + r},${cy} L${cx},${cy + r} L${cx - r},${cy} Z`}
        fill="var(--surface)"
        stroke="var(--warn)"
        strokeWidth={2.5}
      />
    );
  }
  return <circle cx={cx} cy={cy} r={4.5} fill="var(--accent)" stroke="var(--surface)" strokeWidth={2} />;
}

function ChartTooltip({
  active,
  payload,
  unit,
  t,
  locale,
}: {
  active?: boolean;
  payload?: Array<{ payload: Datum }>;
  unit: string;
  t: Dictionary;
  locale: Locale;
}) {
  const d = active ? payload?.[0]?.payload : undefined;
  if (!d) return null;
  return (
    <div className="rounded-xl border border-border bg-surface px-3 py-2 text-sm shadow-card">
      <p className="text-xs text-muted">{formatDate(d.at, locale)}</p>
      <p className="font-bold tabular-nums">
        {formatValue(d.value, locale)} <span className="font-normal text-muted">{unit}</span>
      </p>
      {d.flag !== "none" && <p className="text-xs text-fg/80">{t.detail.range[d.flag]}</p>}
    </div>
  );
}

function TrendChart({ series }: { series: TrendSeries }) {
  const t = useT();
  const locale = useLocale();
  const mounted = useMounted();
  const data: Datum[] = series.points.map((p) => ({ ...p, t: new Date(p.at).getTime() }));
  const last = data[data.length - 1];
  // shaded band = the range printed on the latest report (ranges differ by lab)
  const bandLow = last.ref_low ?? undefined;
  const bandHigh = last.ref_high ?? undefined;
  const values = data.map((d) => d.value);
  const lo = Math.min(...values, bandLow ?? Infinity);
  const hi = Math.max(...values, bandHigh ?? -Infinity);
  const pad = (hi - lo) * 0.05 || Math.abs(hi) * 0.05 || 1;
  const ticks = niceTicks(lo - pad, hi + pad);
  const summary = `${series.name}: ${data.map((d) => `${formatDate(d.at, locale)} ${formatValue(d.value, locale)}`).join(", ")} ${series.unit}`;

  return (
    <div className="h-44 w-full" role="img" aria-label={summary}>
      {mounted && (
        <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 320, height: 176 }}>
          <LineChart data={data} margin={{ top: 10, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="var(--border)" />
            {(bandLow != null || bandHigh != null) && (
              <ReferenceArea
                y1={bandLow ?? ticks[0]}
                y2={bandHigh ?? ticks[ticks.length - 1]}
                fill="var(--accent)"
                fillOpacity={0.1}
                stroke="none"
                ifOverflow="extendDomain"
              />
            )}
            <XAxis
              dataKey="t"
              type="number"
              scale="time"
              domain={["dataMin", "dataMax"]}
              ticks={data.length <= 4 ? data.map((d) => d.t) : undefined}
              tickFormatter={(v: number) =>
                new Date(v).toLocaleDateString(intlLocales[locale], { month: "short", year: "2-digit" })
              }
              padding={{ left: 18, right: 18 }}
              tick={{ fontSize: 11, fill: "var(--muted)" }}
              axisLine={{ stroke: "var(--border)" }}
              tickLine={false}
            />
            <YAxis
              domain={[ticks[0], ticks[ticks.length - 1]]}
              ticks={ticks}
              width={44}
              tickFormatter={(v: number) => formatValue(v, locale)}
              tick={{ fontSize: 11, fill: "var(--muted)" }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              cursor={{ stroke: "var(--muted)", strokeWidth: 1, strokeDasharray: "3 3" }}
              content={<ChartTooltip unit={series.unit} t={t} locale={locale} />}
            />
            <Line
              type="linear"
              dataKey="value"
              stroke="var(--accent)"
              strokeWidth={2}
              dot={(props: { cx?: number; cy?: number; payload?: Datum; index?: number }) => (
                <Dot key={props.index} cx={props.cx} cy={props.cy} payload={props.payload} />
              )}
              activeDot={{ r: 6, fill: "var(--accent)", stroke: "var(--surface)", strokeWidth: 2 }}
              isAnimationActive={!reducedMotion()}
              animationDuration={500}
            />
          </LineChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}

function TrendTable({ series }: { series: TrendSeries }) {
  const t = useT();
  const locale = useLocale();
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-xs text-muted">
            <th className="py-1 pr-3 font-semibold">{t.trends.date}</th>
            <th className="py-1 pr-3 font-semibold">{t.trends.value}</th>
            <th className="py-1 font-semibold">{t.detail.rangeLabel}</th>
          </tr>
        </thead>
        <tbody>
          {[...series.points].reverse().map((p, i) => (
            <tr key={i} className="border-t border-border">
              <td className="py-1.5 pr-3 whitespace-nowrap">{formatDate(p.at, locale)}</td>
              <td className="py-1.5 pr-3 tabular-nums font-semibold whitespace-nowrap">
                {formatValue(p.value, locale)} <span className="font-normal text-muted">{series.unit}</span>
              </td>
              <td className="py-1.5 text-muted">
                {p.ref_low != null || p.ref_high != null
                  ? `${p.ref_low != null ? formatValue(p.ref_low, locale) : "…"} – ${p.ref_high != null ? formatValue(p.ref_high, locale) : "…"}`
                  : t.detail.range.none}
                {outside(p.flag) && <span className="ml-2 text-fg/80">({t.detail.range[p.flag]})</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** One test across every report: latest value, the line with the printed
 * range shaded, and a table view (the chart's accessible twin). */
export function TrendCard({ series }: { series: TrendSeries }) {
  const t = useT();
  const locale = useLocale();
  const [table, setTable] = useState(false);
  const last = series.points[series.points.length - 1];
  const many = series.points.length >= 2;
  return (
    <Card className="p-4 flex flex-col gap-3" data-testid={`trend-series-${series.code}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-bold leading-tight">{series.name}</h3>
          <p className="text-xs text-muted mt-0.5">
            {t.trends.categories[series.category] ?? series.category} · {t.trends.resultsCount(series.points.length)}
          </p>
        </div>
        <div className="text-right shrink-0">
          <p className="text-xs text-muted">
            {t.trends.latest} · {formatDate(last.at, locale)}
          </p>
          <p className="text-xl font-bold tabular-nums leading-tight" data-testid="trend-latest">
            {formatValue(last.value, locale)} <span className="text-sm font-normal text-muted">{series.unit}</span>
          </p>
        </div>
      </div>
      {outside(last.flag) && (
        <Badge tone="warn" className="self-start">
          {t.detail.range[last.flag]}
        </Badge>
      )}
      {many ? (
        <>
          {table ? <TrendTable series={series} /> : <TrendChart series={series} />}
          <div className="flex items-center justify-between gap-3">
            {!table && (last.ref_low != null || last.ref_high != null) ? (
              <p className="text-xs text-muted">{t.trends.shadedRange}</p>
            ) : (
              <span />
            )}
            <button
              type="button"
              onClick={() => setTable((v) => !v)}
              className="min-h-11 shrink-0 rounded-full px-3 text-sm font-semibold text-accent-strong hover:bg-surface-2"
            >
              {table ? t.trends.showChart : t.trends.showTable}
            </button>
          </div>
        </>
      ) : (
        <p className="text-sm text-muted">{t.trends.oneResult}</p>
      )}
      <TestInfo code={series.code} />
    </Card>
  );
}
