import { cn } from "@/lib/cn";

export function Card({
  className,
  children,
  ...rest
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("bg-surface rounded-card border border-border shadow-card", className)}
      {...rest}
    >
      {children}
    </div>
  );
}
