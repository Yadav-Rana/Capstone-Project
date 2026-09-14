// Locale settings shared by server and client code. Adding a language =
// one entry here + one dictionary file in ./dictionaries.
export const locales = ["en", "hi", "pa"] as const;
export type Locale = (typeof locales)[number];

export const defaultLocale: Locale = "en";

// per-browser copy of the choice; the account's choice lives in the API
// (GET/POST /preferences) and is synced into this cookie after login
export const LOCALE_COOKIE = "sehat-locale";

/** Each language named in its own script - the picker must be readable
 * by someone who cannot read the current language. */
export const localeNames: Record<Locale, string> = { en: "English", hi: "हिंदी", pa: "ਪੰਜਾਬੀ" };

/** BCP 47 tags for Intl date/number formatting. */
export const intlLocales: Record<Locale, string> = { en: "en-IN", hi: "hi-IN", pa: "pa-IN" };

export function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && (locales as readonly string[]).includes(value);
}

/** Best supported locale for an Accept-Language header ("pa-IN,hi;q=0.8"). */
export function negotiateLocale(acceptLanguage: string | null | undefined): Locale {
  if (!acceptLanguage) return defaultLocale;
  const ranked = acceptLanguage
    .split(",")
    .map((part) => {
      const [tag, ...params] = part.trim().split(";");
      const q = params.map((p) => p.trim()).find((p) => p.startsWith("q="));
      return { base: tag.toLowerCase().split("-")[0], q: q ? Number(q.slice(2)) || 0 : 1 };
    })
    .sort((a, b) => b.q - a.q);
  return ranked.find((r) => r.q > 0 && isLocale(r.base))?.base as Locale | undefined ?? defaultLocale;
}
