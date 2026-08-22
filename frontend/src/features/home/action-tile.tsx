import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import { strings } from "@/lib/strings";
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
  const inner = (
    <>
      <span
        aria-hidden
        className={cn(
          "size-14 rounded-2xl grid place-items-center",
          soon ? "bg-cream-200 text-ink-500" : "bg-sage-600 text-white",
        )}
      >
        <Icon className="size-7" />
      </span>
      <span className="flex flex-col gap-0.5">
        <span className="text-lg font-bold leading-tight">{title}</span>
        <span className="text-sm text-ink-500">{soon ? strings.home.comingSoon : hint}</span>
      </span>
    </>
  );
  const cls =
    "flex items-center gap-4 p-5 min-h-24 rounded-tile border bg-white transition-colors " +
    (soon
      ? "border-cream-200 text-ink-500 cursor-default"
      : "border-cream-200 hover:border-sage-300 hover:bg-sage-50 active:bg-sage-100");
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
