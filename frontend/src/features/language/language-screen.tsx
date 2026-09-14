"use client";

import { useRouter } from "next/navigation";
import { Check } from "lucide-react";
import { LogoMark } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { useApplyLocale, useLocale, useT } from "@/i18n/client";
import { localeNames, locales } from "@/i18n/config";
import { dictionaries } from "@/i18n/dictionaries";
import { useSavePreferences } from "@/lib/api/preferences";
import { cn } from "@/lib/cn";
import { useReveal } from "@/lib/motion";
import { ErrorNote } from "@/features/reports/error-note";

/** Only same-site paths: `next` comes from the URL. */
function safeNext(next: string): string {
  return next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/language") ? next : "/";
}

/** First screen after login. Each option is written in its own language,
 * with "Choose your language" in that language underneath, so it works for
 * someone who cannot read the others. Tapping one switches the screen right
 * away; Continue saves it to the account. */
export function LanguageScreen({ next }: { next: string }) {
  const t = useT();
  const locale = useLocale();
  const apply = useApplyLocale();
  const save = useSavePreferences();
  const router = useRouter();
  const list = useReveal<HTMLDivElement>();

  async function done() {
    try {
      await save.mutateAsync(locale);
      router.replace(safeNext(next));
    } catch {
      /* save.error renders below */
    }
  }

  return (
    <main className="min-h-dvh flex items-center justify-center p-6">
      <div className="w-full max-w-md flex flex-col gap-5">
        <div className="text-center">
          <LogoMark className="mx-auto size-14 mb-3" decorative />
          <h1 className="text-2xl font-bold">{t.language.title}</h1>
          <p className="text-muted mt-1">{t.language.lead}</p>
        </div>

        <div ref={list} role="group" aria-label={t.language.label} className="flex flex-col gap-3">
          {locales.map((l) => (
            <button
              key={l}
              type="button"
              lang={l}
              aria-pressed={l === locale}
              onClick={() => l !== locale && apply(l)}
              className={cn(
                "min-h-20 rounded-tile border-2 px-5 py-3 flex items-center justify-between gap-4 text-left transition-colors",
                l === locale ? "border-accent bg-accent-soft" : "border-border bg-surface hover:border-accent/50",
              )}
            >
              <span className="flex flex-col">
                <span className="text-xl font-bold">{localeNames[l]}</span>
                <span className="text-sm text-muted">{dictionaries[l].language.title}</span>
              </span>
              {l === locale && (
                <span className="size-8 rounded-full bg-accent text-accent-fg grid place-items-center shrink-0" aria-hidden>
                  <Check className="size-5" />
                </span>
              )}
            </button>
          ))}
        </div>

        {save.error && <ErrorNote error={save.error} />}

        <Button size="lg" onClick={done} disabled={save.isPending} data-testid="language-continue">
          {save.isPending ? t.language.saving : t.language.continue}
        </Button>
      </div>
    </main>
  );
}
