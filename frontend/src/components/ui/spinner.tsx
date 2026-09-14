"use client";

import { useT } from "@/i18n/client";
import { cn } from "@/lib/cn";

export function Spinner({ className, label }: { className?: string; label?: string }) {
  const t = useT();
  return (
    <span role="status" aria-live="polite" className={cn("inline-flex items-center gap-2", className)}>
      <span
        aria-hidden
        className="size-5 rounded-full border-[3px] border-accent/30 border-t-accent animate-spin"
      />
      {label ? <span className="text-fg/80">{label}</span> : <span className="sr-only">{t.loading}</span>}
    </span>
  );
}
