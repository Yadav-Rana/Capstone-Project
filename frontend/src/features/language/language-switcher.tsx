"use client";

import { useEffect, useId, useRef, useState } from "react";
import { Check, ChevronDown, Languages } from "lucide-react";
import { useApplyLocale, useLocale, useT } from "@/i18n/client";
import { localeNames, locales, type Locale } from "@/i18n/config";
import { dictionaries } from "@/i18n/dictionaries";
import { useSavePreferences } from "@/lib/api/preferences";
import { cn } from "@/lib/cn";

/**
 * Language picker for the top bar: a button that opens a small listbox
 * styled like the rest of the app (the native <select> looked foreign next
 * to the theme toggle). Every option is named in its own script with
 * "Language" in that language underneath, so it works for someone who
 * cannot read the current one. Keyboard: Enter/Space/arrows open, arrows
 * move, Enter picks, Escape closes; click outside or Tab closes.
 * `persist` also saves the choice to the account (signed-in screens only).
 */
export function LanguageSwitcher({ persist = true, className }: { persist?: boolean; className?: string }) {
  const t = useT();
  const locale = useLocale();
  const apply = useApplyLocale();
  const save = useSavePreferences();
  const [open, setOpen] = useState(false);
  const [focused, setFocused] = useState<Locale>(locale);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const listId = useId();

  function choose(next: Locale) {
    setOpen(false);
    button.current?.focus();
    if (next === locale) return;
    if (persist) save.mutate(next);
    apply(next);
  }

  function show(start: Locale = locale) {
    setFocused(start);
    setOpen(true);
  }

  // close on an outside click or when focus leaves the control
  useEffect(() => {
    if (!open) return;
    function onPointer(e: PointerEvent) {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    }
    function onFocus(e: FocusEvent) {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("focusin", onFocus);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("focusin", onFocus);
    };
  }, [open]);

  // the focused option is the one the keyboard is on; keep it in view
  useEffect(() => {
    if (open) root.current?.querySelector<HTMLElement>(`[data-locale="${focused}"]`)?.focus();
  }, [open, focused]);

  function move(delta: 1 | -1) {
    const i = locales.indexOf(focused);
    setFocused(locales[(i + delta + locales.length) % locales.length]);
  }

  function onButtonKey(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp" || e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      show(e.key === "ArrowUp" ? locales[locales.length - 1] : locale);
    }
  }

  function onListKey(e: React.KeyboardEvent) {
    switch (e.key) {
      case "ArrowDown":
        e.preventDefault();
        move(1);
        break;
      case "ArrowUp":
        e.preventDefault();
        move(-1);
        break;
      case "Home":
        e.preventDefault();
        setFocused(locales[0]);
        break;
      case "End":
        e.preventDefault();
        setFocused(locales[locales.length - 1]);
        break;
      case "Enter":
      case " ":
        e.preventDefault();
        choose(focused);
        break;
      case "Escape":
        e.preventDefault();
        setOpen(false);
        button.current?.focus();
        break;
      case "Tab":
        setOpen(false);
        break;
    }
  }

  return (
    <div ref={root} className={cn("relative", className)}>
      <button
        ref={button}
        type="button"
        onClick={() => (open ? setOpen(false) : show())}
        onKeyDown={onButtonKey}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        aria-label={`${t.language.label}: ${localeNames[locale]}`}
        data-testid="language-switcher"
        data-locale={locale}
        className={cn(
          "min-h-11 inline-flex items-center gap-1.5 rounded-full pl-3 pr-2.5 text-sm font-semibold text-fg/80 transition-colors hover:bg-surface-2",
          open && "bg-surface-2",
        )}
      >
        <Languages className="size-4 shrink-0 text-fg/70" aria-hidden />
        <span lang={locale}>{localeNames[locale]}</span>
        <ChevronDown className={cn("size-4 shrink-0 text-fg/60 transition-transform duration-200", open && "rotate-180")} aria-hidden />
      </button>

      {open && (
        <ul
          id={listId}
          role="listbox"
          aria-label={t.language.label}
          aria-activedescendant={`${listId}-${focused}`}
          onKeyDown={onListKey}
          className="absolute right-0 top-full z-30 mt-2 min-w-48 rounded-2xl border border-border bg-surface p-1.5 shadow-card motion-safe:animate-pop"
          data-testid="language-menu"
        >
          {locales.map((l) => {
            const selected = l === locale;
            return (
              <li
                key={l}
                id={`${listId}-${l}`}
                role="option"
                aria-selected={selected}
                tabIndex={l === focused ? 0 : -1}
                lang={l}
                data-locale={l}
                data-testid={`language-option-${l}`}
                onClick={() => choose(l)}
                onMouseEnter={() => setFocused(l)}
                className={cn(
                  "flex min-h-12 cursor-pointer items-center justify-between gap-4 rounded-xl px-3 outline-none transition-colors",
                  "focus-visible:bg-surface-2 hover:bg-surface-2",
                  selected && "bg-accent-soft text-accent-strong hover:bg-accent-soft focus-visible:bg-accent-soft",
                )}
              >
                <span className="flex flex-col leading-tight">
                  <span className="font-semibold">{localeNames[l]}</span>
                  <span className={cn("text-xs", selected ? "text-accent-strong/80" : "text-muted")}>{dictionaries[l].language.label}</span>
                </span>
                {selected && <Check className="size-4 shrink-0" aria-hidden />}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
