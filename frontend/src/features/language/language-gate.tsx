"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useApplyLocale, useLocale, useLocaleChosenHere } from "@/i18n/client";
import { usePreferences } from "@/lib/api/preferences";

/** Runs on every signed-in screen, renders nothing:
 * - no language saved on the account yet -> the language screen (first login);
 * - this browser never chose one (no cookie, the locale is a guess) -> adopt
 *   the account's language (signing in on a new device).
 * A browser that has chosen is never overridden: its cookie wins, so a
 * late or stale answer from the API cannot flip the screen back. */
export function LanguageGate() {
  const prefs = usePreferences();
  const locale = useLocale();
  const chosenHere = useLocaleChosenHere();
  const apply = useApplyLocale();
  const router = useRouter();
  const pathname = usePathname();
  const saved = prefs.data?.locale;

  useEffect(() => {
    if (prefs.data === undefined) return; // loading, or the API is unreachable
    if (saved === null) router.replace(`/language?next=${encodeURIComponent(pathname)}`);
    else if (saved && !chosenHere && saved !== locale) apply(saved);
  }, [prefs.data, saved, chosenHere, locale, pathname, router, apply]);

  return null;
}
