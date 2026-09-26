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
  ...rest
}: {
  tone?: Tone;
  className?: string;
  children: React.ReactNode;
} & React.HTMLAttributes<HTMLSpanElement>) {
  // rest carries data-testid and aria-* through (see components/page.tsx)
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold whitespace-nowrap",
        tones[tone],
        className,
      )}
      {...rest}
    >
      {children}
    </span>
  );
}
