"use client";

import { useEffect, useRef, useSyncExternalStore } from "react";
import { flushSync } from "react-dom";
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

type ViewTransitionDocument = Document & {
  startViewTransition?: (update: () => void) => { ready: Promise<void>; finished: Promise<void> };
};

/**
 * Circular reveal of the new theme, growing from where the user clicked
 * (View Transitions API: the new page snapshot is clipped to an expanding
 * circle over the old one, so light->dark and dark->light both read as the
 * new look spreading out from the button). Browsers without the API, and
 * users who prefer reduced motion, get the plain swap.
 */
function revealTheme(apply: () => void, x: number, y: number) {
  const doc = document as ViewTransitionDocument;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce || typeof doc.startViewTransition !== "function") {
    apply();
    return;
  }
  const root = document.documentElement;
  // the far corner decides the radius that covers the whole viewport
  const radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
  // colour transitions must be off while the snapshots are taken, otherwise
  // the "new" snapshot is captured mid-fade and shows the old colours
  root.classList.add("theme-switching");
  const transition = doc.startViewTransition(() => flushSync(apply));
  transition.ready
    .then(() => {
      root.animate(
        { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
        { duration: 650, easing: "cubic-bezier(0.2, 0.8, 0.2, 1)", pseudoElement: "::view-transition-new(root)" },
      );
    })
    .catch(() => {});
  transition.finished.finally(() => root.classList.remove("theme-switching"));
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

  function toggle(e: React.MouseEvent<HTMLButtonElement>) {
    const next = dark ? "light" : "dark";
    // keyboard activation reports (0,0): grow from the button itself then
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX || rect.left + rect.width / 2;
    const y = e.clientY || rect.top + rect.height / 2;
    revealTheme(() => {
      // next-themes applies the class in an effect; set it here too so the
      // snapshot inside the view transition already shows the new theme
      document.documentElement.classList.toggle("dark", next === "dark");
      document.documentElement.style.colorScheme = next;
      setTheme(next);
    }, x, y);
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
