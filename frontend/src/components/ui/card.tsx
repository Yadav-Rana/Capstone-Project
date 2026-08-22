import { cn } from "@/lib/cn";

export function Card({
  className,
  children,
  ...rest
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("bg-white rounded-card border border-cream-200 shadow-[0_1px_2px_rgba(30,37,25,0.04)]", className)}
      {...rest}
    >
      {children}
    </div>
  );
}
