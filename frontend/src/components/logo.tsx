import { cn } from "@/lib/cn";

/**
 * The Sehat Sathi mark: a leaf (health, growth) whose midrib is a pulse line
 * (the values we track). One SVG, reused everywhere - header, auth screens,
 * favicon (src/app/icon.svg) and the PWA icons rendered from it.
 */
export function LogoMark({
  className,
  title = "Sehat Sathi",
  decorative = false,
}: {
  className?: string;
  title?: string;
  /** true when a text label sits next to it (avoids "Sehat Sathi Sehat Sathi" for screen readers) */
  decorative?: boolean;
}) {
  return (
    <svg
      viewBox="0 0 64 64"
      role={decorative ? undefined : "img"}
      aria-label={decorative ? undefined : title}
      aria-hidden={decorative || undefined}
      className={cn("shrink-0", className)}
    >
      <rect width="64" height="64" rx="16" fill="var(--accent)" />
      <path
        d="M33 9c12.5 6.4 17.8 20.6 9 36.6-2 3.6-4.7 6.6-8.2 9.4C21.2 48.6 16.7 34.2 24.4 20 26.5 16 29.4 12.3 33 9Z"
        fill="var(--accent-fg)"
      />
      <path
        d="M22 36h5.2l2.6-6.4 4.4 12.6 2.8-8.2H43"
        fill="none"
        stroke="var(--accent)"
        strokeWidth="3.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 sm:gap-2.5 font-bold text-accent-strong whitespace-nowrap", className)}>
      <LogoMark className="size-8 sm:size-9" decorative />
      <span className="text-base sm:text-lg tracking-tight">Sehat Sathi</span>
    </span>
  );
}
