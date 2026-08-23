import { cn } from "@/lib/cn";

export type Tone = "neutral" | "sage" | "info" | "warn" | "bad";

const tones: Record<Tone, string> = {
  neutral: "bg-surface-2 text-fg/80",
  sage: "bg-accent-soft text-accent-strong",
  info: "bg-info-soft text-info",
  warn: "bg-warn-soft text-warn",
  bad: "bg-bad-soft text-bad",
};

export function Badge({
  tone = "neutral",
  className,
  children,
}: {
  tone?: Tone;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold whitespace-nowrap",
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}
