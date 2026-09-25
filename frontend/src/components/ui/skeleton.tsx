"use client";

import { useT } from "@/i18n/client";
import { cn } from "@/lib/cn";

/** One placeholder block. Loading states are drawn as the shape of what is
 * coming (a card, a row, a line of text) so the screen keeps its layout and
 * nothing jumps when the data lands - never a lone spinner. */
export function Skeleton({ className }: { className?: string }) {
  return <span aria-hidden className={cn("block rounded-lg bg-surface-2 animate-pulse", className)} />;
}

/** Wraps a group of skeletons with one polite "loading" announcement. */
export function SkeletonGroup({ className, children, label }: { className?: string; children: React.ReactNode; label?: string }) {
  const t = useT();
  return (
    <div role="status" aria-live="polite" aria-busy className={className} data-testid="skeleton">
      <span className="sr-only">{label ?? t.loading}</span>
      {children}
    </div>
  );
}

/** Lines of text of varying width. */
export function TextSkeleton({ lines = 3, className }: { lines?: number; className?: string }) {
  const widths = ["w-11/12", "w-4/5", "w-2/3", "w-3/4", "w-1/2"];
  return (
    <SkeletonGroup className={cn("flex flex-col gap-2", className)}>
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} className={cn("h-3.5", widths[i % widths.length])} />
      ))}
    </SkeletonGroup>
  );
}

/** A list card: icon, title line, meta line - the shape of a report row. */
export function RowSkeleton({ className }: { className?: string }) {
  return (
    <span className={cn("flex items-center gap-4 rounded-card border border-border bg-surface p-4 min-h-20", className)}>
      <Skeleton className="size-12 rounded-2xl shrink-0" />
      <span className="flex min-w-0 flex-1 flex-col gap-2">
        <Skeleton className="h-4 w-1/2" />
        <Skeleton className="h-3 w-3/4" />
      </span>
      <Skeleton className="h-6 w-14 rounded-full" />
    </span>
  );
}

/** Several list rows in the grid the real list uses. */
export function ListSkeleton({ rows = 4, className }: { rows?: number; className?: string }) {
  return (
    <SkeletonGroup className={cn("grid gap-3 md:grid-cols-2", className)}>
      {Array.from({ length: rows }, (_, i) => (
        <RowSkeleton key={i} />
      ))}
    </SkeletonGroup>
  );
}

/** A tall card: heading, a body block (chart, form, paragraph). */
export function CardSkeleton({ className, body = "h-40" }: { className?: string; body?: string }) {
  return (
    <span className={cn("flex flex-col gap-3 rounded-card border border-border bg-surface p-5", className)}>
      <Skeleton className="h-5 w-1/3" />
      <Skeleton className="h-3 w-2/3" />
      <Skeleton className={cn("w-full rounded-xl", body)} />
    </span>
  );
}

/** A grid of tall cards in the grid the real grid uses. */
export function CardsSkeleton({ cards = 2, className, body }: { cards?: number; className?: string; body?: string }) {
  return (
    <SkeletonGroup className={cn("grid gap-3 md:grid-cols-2", className)}>
      {Array.from({ length: cards }, (_, i) => (
        <CardSkeleton key={i} body={body} />
      ))}
    </SkeletonGroup>
  );
}
