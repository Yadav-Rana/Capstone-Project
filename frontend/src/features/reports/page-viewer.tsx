"use client";

import { Spinner } from "@/components/ui/spinner";
import { usePageImage } from "@/lib/api/reports";
import type { Item, Page } from "@/lib/api/types";
import { cn } from "@/lib/cn";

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
}: {
  reportId: string;
  page: Page;
  items: Item[];
  activeIndex: number | null;
  onActivate: (index: number | null) => void;
  busy?: boolean;
}) {
  const image = usePageImage(reportId, page.page_index, page.width != null);
  const ratio = page.width && page.height ? `${page.width} / ${page.height}` : "3 / 4";
  return (
    <div
      className="relative w-full rounded-card overflow-hidden bg-cream-100 border border-cream-200"
      style={{ aspectRatio: ratio }}
      data-testid="page-viewer"
    >
      {image.data ? (
        // eslint-disable-next-line @next/next/no-img-element -- object URL from an authenticated fetch
        <img src={image.data} alt={`Page ${page.page_index + 1}`} className="absolute inset-0 size-full" />
      ) : (
        <div className="absolute inset-0 grid place-items-center">
          <Spinner />
        </div>
      )}
      {items.map((it) => {
        const [x0, y0, x1, y1] = it.box;
        const active = it.item_index === activeIndex;
        return (
          <button
            key={it.item_index}
            type="button"
            aria-label={`${it.name}: ${it.value ?? ""} ${it.unit ?? ""}`}
            onMouseEnter={() => onActivate(it.item_index)}
            onMouseLeave={() => onActivate(null)}
            onFocus={() => onActivate(it.item_index)}
            onBlur={() => onActivate(null)}
            onClick={() => onActivate(active ? null : it.item_index)}
            className={cn(
              "absolute rounded-sm border-2 transition-colors",
              active ? "border-sage-600 bg-sage-500/25" : "border-sage-500/60 bg-sage-400/10 hover:bg-sage-400/25",
            )}
            style={{
              left: `${x0 / 10}%`,
              top: `${y0 / 10}%`,
              width: `${(x1 - x0) / 10}%`,
              height: `${(y1 - y0) / 10}%`,
            }}
            data-testid="item-box"
          />
        );
      })}
      {busy && (
        <div className="absolute inset-0 bg-cream-50/70 grid place-items-center">
          <Spinner />
        </div>
      )}
    </div>
  );
}
