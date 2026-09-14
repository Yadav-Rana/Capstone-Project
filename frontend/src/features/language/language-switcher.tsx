"use client";

import { Languages } from "lucide-react";
import { useApplyLocale, useLocale, useT } from "@/i18n/client";
import { isLocale, localeNames, locales, type Locale } from "@/i18n/config";
import { useSavePreferences } from "@/lib/api/preferences";
import { cn } from "@/lib/cn";

/** Compact language picker for the top bar. A native <select>: large tap
 * target, the OS picker on phones, and every option named in its own script.
 * `persist` also saves the choice to the account (signed-in screens only). */
export function LanguageSwitcher({ persist = true, className }: { persist?: boolean; className?: string }) {
  const t = useT();
  const locale = useLocale();
  const apply = useApplyLocale();
  const save = useSavePreferences();

  function change(next: Locale) {
    if (next === locale) return;
    if (persist) save.mutate(next);
    apply(next);
  }

  return (
    <label className={cn("relative inline-flex items-center rounded-full hover:bg-surface-2", className)}>
      <span className="sr-only">{t.language.label}</span>
      <Languages className="pointer-events-none absolute left-3 size-4 text-fg/70" aria-hidden />
      <select
        value={locale}
        onChange={(e) => isLocale(e.target.value) && change(e.target.value)}
        className="min-h-11 cursor-pointer appearance-none rounded-full bg-transparent pl-9 pr-3 text-sm font-semibold text-fg/80"
        data-testid="language-switcher"
      >
        {locales.map((l) => (
          <option key={l} value={l} lang={l} className="bg-surface text-fg">
            {localeNames[l]}
          </option>
        ))}
      </select>
    </label>
  );
}
