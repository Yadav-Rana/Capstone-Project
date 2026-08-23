"use client";

import { useEffect, useRef, useSyncExternalStore } from "react";
import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { animate } from "animejs";
import { cn } from "@/lib/cn";
import { strings } from "@/lib/strings";

const THEME_COLOR = { light: "#4f7a45", dark: "#111611" } as const;

const noop = () => () => {};
// the theme is only known on the client (localStorage) - render the toggle
// after hydration so server and client markup agree
function useMounted() {
  return useSyncExternalStore(noop, () => true, () => false);
}

export function ThemeToggle({ className }: { className?: string }) {
  const { theme, setTheme } = useTheme();
  const mounted = useMounted();
  const icon = useRef<HTMLSpanElement>(null);
  // server render + hydration pass know no theme: treat them as light so
  // every attribute matches, then switch once mounted
  const dark = mounted && theme === "dark";

  // keep the browser chrome (PWA title bar, mobile status bar) in sync
  useEffect(() => {
    if (!mounted) return;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", dark ? THEME_COLOR.dark : THEME_COLOR.light);
  }, [dark, mounted]);

  function toggle() {
    setTheme(dark ? "light" : "dark");
    if (icon.current && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      animate(icon.current, { rotate: [0, 360], scale: [1, 0.7, 1], duration: 450, ease: "outBack" });
    }
  }

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={dark ? strings.theme.toLight : strings.theme.toDark}
      title={dark ? strings.theme.toLight : strings.theme.toDark}
      data-testid="theme-toggle"
      data-theme={mounted ? theme : undefined}
      className={cn(
        "min-h-11 min-w-11 inline-flex items-center justify-center rounded-full text-fg/80 hover:bg-surface-2",
        className,
      )}
    >
      <span ref={icon} className="inline-flex" aria-hidden>
        {dark ? <Sun className="size-5" /> : <Moon className="size-5" />}
      </span>
    </button>
  );
}
