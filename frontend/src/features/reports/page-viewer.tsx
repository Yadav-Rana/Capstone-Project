"use client";

import { Spinner } from "@/components/ui/spinner";
import { useT } from "@/i18n/client";
import { usePageImage } from "@/lib/api/reports";
import type { Item, Page, ReviewStatus } from "@/lib/api/types";
import { cn } from "@/lib/cn";

// the box colour tells the verify state at a glance: amber = still to check
const boxTone: Record<ReviewStatus, string> = {
  unreviewed: "border-warn/80 bg-warn/10 hover:bg-warn/25",
  confirmed: "border-accent/70 bg-accent/10 hover:bg-accent/25",
  corrected: "border-info/80 bg-info/10 hover:bg-info/25",
  rejected: "border-muted/60 border-dashed bg-transparent hover:bg-surface-2/40",
};

/** The page image with every item's evidence box drawn over it. Boxes are
 * 0-1000 contract space on the rendered PNG (same for text-layer and
 * scanned pages), so percentages map them regardless of display size. */
export function PageViewer({
  reportId,
  page,
  items,
  activeIndex,
  onActivate,
  busy,
  sent = false,
}: {
  reportId: string;
  page: Page;
  items: Item[];
  activeIndex: number | null;
  onActivate: (index: number | null) => void;
  busy?: boolean;
  sent?: boolean; // show the masked copy that left the server
}) {
  const t = useT();
  const image = usePageImage(reportId, page.page_index, page.width != null, sent);
  const ratio = page.width && page.height ? `${page.width} / ${page.height}` : "3 / 4";
  return (
    <div
      className="relative w-full rounded-card overflow-hidden bg-surface-2 border border-border"
      style={{ aspectRatio: ratio }}
      data-testid="page-viewer"
      data-sent={sent}
    >
      {image.data ? (
        // eslint-disable-next-line @next/next/no-img-element -- object URL from an authenticated fetch
        <img src={image.data} alt={t.detail.page(page.page_index)} className="absolute inset-0 size-full" />
      ) : (
        <div className="absolute inset-0 grid place-items-center">
          <Spinner />
        </div>
      )}
      {items.map((it) => {
        const [x0, y0, x1, y1] = it.box;
        const active = it.item_index === activeIndex;
        const r = it.review;
        return (
          <button
            key={it.item_index}
            type="button"
            aria-label={`${r.name ?? it.name}: ${r.value ?? ""} ${r.unit ?? ""} (${t.review.status[r.status]})`}
            onMouseEnter={() => onActivate(it.item_index)}
            onMouseLeave={() => onActivate(null)}
            onFocus={() => onActivate(it.item_index)}
            onBlur={() => onActivate(null)}
            onClick={() => onActivate(active ? null : it.item_index)}
            className={cn(
              "absolute rounded-sm border-2 transition-colors",
              active ? "border-accent bg-accent/30 ring-2 ring-accent/40" : boxTone[r.status],
            )}
            style={{
              left: `${x0 / 10}%`,
              top: `${y0 / 10}%`,
              width: `${(x1 - x0) / 10}%`,
              height: `${(y1 - y0) / 10}%`,
            }}
            data-testid="item-box"
            data-review={r.status}
          />
        );
      })}
      {busy && (
        <div className="absolute inset-0 bg-bg/70 grid place-items-center">
          <Spinner />
        </div>
      )}
    </div>
  );
}
