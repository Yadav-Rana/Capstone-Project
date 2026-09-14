"use client";

import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import { useT } from "@/i18n/client";
import { cn } from "@/lib/cn";

/** One of the four big home actions (PLAN: button-first, not chat). */
export function ActionTile({
  href,
  icon: Icon,
  title,
  hint,
  soon,
}: {
  href: string;
  icon: LucideIcon;
  title: string;
  hint: string;
  soon?: boolean;
}) {
  const t = useT();
  const inner = (
    <>
      <span
        aria-hidden
        className={cn(
          "size-14 rounded-2xl grid place-items-center",
          soon ? "bg-surface-2 text-muted" : "bg-accent text-accent-fg",
        )}
      >
        <Icon className="size-7" />
      </span>
      <span className="flex flex-col gap-0.5">
        <span className="text-lg font-bold leading-tight">{title}</span>
        <span className="text-sm text-muted">{soon ? t.home.comingSoon : hint}</span>
      </span>
    </>
  );
  const cls =
    "flex items-center gap-4 p-5 min-h-24 rounded-tile border bg-surface transition-colors " +
    (soon
      ? "border-border text-muted cursor-default"
      : "border-border hover:border-accent/50 hover:bg-accent-soft/40 active:bg-accent-soft");
  return soon ? (
    <div className={cls} aria-disabled>
      {inner}
    </div>
  ) : (
    <Link href={href} className={cls}>
      {inner}
    </Link>
  );
}
