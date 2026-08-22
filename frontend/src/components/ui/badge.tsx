import { cn } from "@/lib/cn";

export type Tone = "neutral" | "sage" | "info" | "warn" | "bad";

const tones: Record<Tone, string> = {
  neutral: "bg-cream-200 text-ink-700",
  sage: "bg-sage-100 text-sage-800",
  info: "bg-info-100 text-info-700",
  warn: "bg-warn-100 text-warn-700",
  bad: "bg-bad-100 text-bad-700",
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
