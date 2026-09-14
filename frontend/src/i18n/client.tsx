"use client";

import { createContext, useCallback, useContext, useMemo } from "react";
import { useRouter } from "next/navigation";
import { LOCALE_COOKIE, defaultLocale, type Locale } from "./config";
import { dictionaries, type Dictionary } from "./dictionaries";

const I18nContext = createContext<{ locale: Locale; fromCookie: boolean; t: Dictionary }>({
  locale: defaultLocale,
  fromCookie: false,
  t: dictionaries[defaultLocale],
});

/** The root layout resolves the locale on the server (cookie / header) and
 * hands it down, so the first paint is already in the right language. */
export function I18nProvider({
  locale,
  fromCookie,
  children,
}: {
  locale: Locale;
  fromCookie: boolean;
  children: React.ReactNode;
}) {
  const value = useMemo(() => ({ locale, fromCookie, t: dictionaries[locale] }), [locale, fromCookie]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

/** The dictionary for the current locale. */
export function useT(): Dictionary {
  return useContext(I18nContext).t;
}

export function useLocale(): Locale {
  return useContext(I18nContext).locale;
}

/** True when this browser has chosen a language itself (the cookie exists),
 * false when the locale was only guessed from the browser's languages. */
export function useLocaleChosenHere(): boolean {
  return useContext(I18nContext).fromCookie;
}

export function writeLocaleCookie(locale: Locale) {
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=31536000; samesite=lax`;
}

/** Switch the interface language in place: store the cookie, then
 * re-render the server tree (html lang, page titles) with it. */
export function useApplyLocale() {
  const router = useRouter();
  return useCallback(
    (locale: Locale) => {
      writeLocaleCookie(locale);
      router.refresh();
    },
    [router],
  );
}
