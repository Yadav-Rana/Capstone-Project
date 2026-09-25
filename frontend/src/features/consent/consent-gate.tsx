"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { usePreferences } from "@/lib/api/preferences";

/** Runs on every signed-in screen, renders nothing: once a language is
 * saved, an account that has not answered the CURRENT consent notice
 * (never asked, or the notice changed) is sent to it. Either answer
 * counts - "Not now" is remembered too, so the screen never nags. */
export function ConsentGate() {
  const prefs = usePreferences();
  const router = useRouter();
  const pathname = usePathname();
  const consent = prefs.data?.consent;
  const due = !!prefs.data && prefs.data.locale !== null && !!consent && consent.version !== consent.current;

  useEffect(() => {
    if (due) router.replace(`/consent?next=${encodeURIComponent(pathname)}`);
  }, [due, pathname, router]);

  return null;
}

/** May this account's data be sent to outside services right now? */
export function useConsentGiven(): boolean | undefined {
  const prefs = usePreferences();
  return prefs.data ? prefs.data.consent.given : undefined;
}
