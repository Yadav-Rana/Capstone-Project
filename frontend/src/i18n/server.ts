import { cookies, headers } from "next/headers";
import { LOCALE_COOKIE, isLocale, negotiateLocale, type Locale } from "./config";
import { dictionaries, type Dictionary } from "./dictionaries";

/** The request's locale plus where it came from: the browser's saved
 * choice (cookie) or a guess from Accept-Language. A guess may be replaced
 * by the account's saved language after login; a cookie never is. */
export async function resolveLocale(): Promise<{ locale: Locale; fromCookie: boolean }> {
  const saved = (await cookies()).get(LOCALE_COOKIE)?.value;
  if (isLocale(saved)) return { locale: saved, fromCookie: true };
  return { locale: negotiateLocale((await headers()).get("accept-language")), fromCookie: false };
}

/** Server Components, metadata and Server Actions only - client code reads
 * it from useLocale(). */
export async function getLocale(): Promise<Locale> {
  return (await resolveLocale()).locale;
}

export async function getDictionary(): Promise<Dictionary> {
  return dictionaries[await getLocale()];
}
