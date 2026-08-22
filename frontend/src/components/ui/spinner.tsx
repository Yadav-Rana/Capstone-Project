import { cn } from "@/lib/cn";

export function Spinner({ className, label }: { className?: string; label?: string }) {
  return (
    <span role="status" aria-live="polite" className={cn("inline-flex items-center gap-2", className)}>
      <span
        aria-hidden
        className="size-5 rounded-full border-[3px] border-sage-200 border-t-sage-600 animate-spin"
      />
      {label ? <span className="text-ink-700">{label}</span> : <span className="sr-only">Loading</span>}
    </span>
  );
}
