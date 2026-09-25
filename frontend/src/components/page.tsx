import { cn } from "@/lib/cn";

/**
 * The content column of every screen. Two widths, both centred in the
 * shell: "reading" for forms, notices, the glossary and the doctor sheet
 * (a comfortable line length), "wide" for dashboards and the report page
 * (grids and the page image). Fixed widths per screen stop the layout
 * jumping between tabs; the shell also reserves the scrollbar gutter.
 */
export function Page({
  width = "wide",
  className,
  children,
  ...rest
}: {
  width?: "reading" | "wide";
  className?: string;
  children: React.ReactNode;
} & React.HTMLAttributes<HTMLDivElement>) {
  // rest carries data-testid and aria-* through to the DOM: a hyphenated
  // prop is never a type error in JSX, so dropping it fails silently
  return (
    <div className={cn("mx-auto w-full flex flex-col gap-6", width === "reading" ? "max-w-3xl" : "max-w-6xl", className)} {...rest}>
      {children}
    </div>
  );
}

/** Title + lead + an optional action, laid out the same on every screen so
 * the eye lands in the same place after every tab switch. */
export function PageHeader({
  title,
  lead,
  action,
  className,
}: {
  title: React.ReactNode;
  lead?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <header className={cn("flex flex-wrap items-start justify-between gap-x-6 gap-y-3", className)}>
      <div className="min-w-0 flex-1">
        <h1 className="text-3xl font-bold leading-tight">{title}</h1>
        {lead && <p className="text-muted mt-1 max-w-prose">{lead}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </header>
  );
}

/** A titled block within a page (h2 + lead), used by every section so
 * spacing and type are identical across screens. */
export function Section({
  title,
  lead,
  action,
  children,
  className,
  ...rest
}: {
  title: React.ReactNode;
  lead?: React.ReactNode;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
} & Omit<React.HTMLAttributes<HTMLElement>, "title">) {
  return (
    <section className={cn("flex flex-col gap-3", className)} {...rest}>
      <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-1">
        <div className="min-w-0">
          <h2 className="text-xl font-bold leading-snug">{title}</h2>
          {lead && <p className="text-sm text-muted mt-0.5 max-w-prose">{lead}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}
