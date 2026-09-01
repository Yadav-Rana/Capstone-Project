"use client";

import { useEffect, useRef } from "react";
import { Badge } from "@/components/ui/badge";
import type { Item, PageItems } from "@/lib/api/types";
import { confidenceLevel, printedRange, rangeStatus } from "@/lib/format";
import { strings } from "@/lib/strings";
import { cn } from "@/lib/cn";
import { useReveal } from "@/lib/motion";

function SourceLine({ page }: { page: PageItems }) {
  const text =
    page.engine === "pdftext" ? strings.detail.source.pdftext : strings.detail.source.ai(page.model_id);
  return (
    <p className="text-sm text-muted">
      {text}
      {page.cached && ` · ${strings.detail.source.cached}`}
    </p>
  );
}

function ItemRow({
  item,
  active,
  onActivate,
}: {
  item: Item;
  active: boolean;
  onActivate: (i: number | null) => void;
}) {
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (active) ref.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [active]);
  const range = rangeStatus(item);
  const printed = printedRange(item);
  const conf = confidenceLevel(item.confidence);
  return (
    <li
      ref={ref}
      onMouseEnter={() => onActivate(item.item_index)}
      onMouseLeave={() => onActivate(null)}
      className={cn(
        "rounded-2xl border px-4 py-3 transition-colors",
        active ? "border-accent bg-accent-soft/50" : "border-transparent bg-surface-2/60",
      )}
      data-testid="item-row"
    >
      <div className="flex items-baseline justify-between gap-3">
        <span className="font-semibold leading-snug">{item.name}</span>
        <span className="text-right whitespace-nowrap">
          <span className="text-xl font-bold tabular-nums">{item.value ?? "—"}</span>
          {item.unit && <span className="ml-1 text-sm text-muted">{item.unit}</span>}
        </span>
      </div>
      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs">
        {printed ? (
          <span className="text-muted">
            {strings.detail.rangeLabel}: {printed}
          </span>
        ) : (
          <span className="text-muted">{strings.detail.range.none}</span>
        )}
        {range === "low" || range === "high" ? (
          <Badge tone="warn">{strings.detail.range[range]}</Badge>
        ) : range === "in" ? (
          <Badge tone="sage">{strings.detail.range.in}</Badge>
        ) : null}
        {conf !== "high" && <Badge tone={conf === "low" ? "bad" : "warn"}>{strings.detail.confidence[conf]}</Badge>}
      </div>
    </li>
  );
}

export function ItemsList({
  page,
  activeIndex,
  onActivate,
}: {
  page: PageItems;
  activeIndex: number | null;
  onActivate: (i: number | null) => void;
}) {
  const list = useReveal<HTMLUListElement>(page.page_id + page.extracted_at);
  return (
    <section className="flex flex-col gap-3" aria-label={strings.detail.values}>
      <div>
        <h2 className="text-lg font-bold">
          {strings.detail.values} <span className="text-muted font-normal">({page.items.length})</span>
        </h2>
        <SourceLine page={page} />
      </div>
      {page.items.length === 0 ? (
        <p className="text-muted">{strings.detail.noItems}</p>
      ) : (
        <ul ref={list} className="flex flex-col gap-2">
          {page.items.map((it) => (
            <ItemRow key={it.item_index} item={it} active={it.item_index === activeIndex} onActivate={onActivate} />
          ))}
        </ul>
      )}
      <p className="text-xs text-muted">{strings.detail.disclaimer}</p>
    </section>
  );
}
