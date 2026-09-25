"use client";

import { ShieldCheck, ShieldOff } from "lucide-react";
import { ButtonLink } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useLocale, useT } from "@/i18n/client";
import { usePreferences } from "@/lib/api/preferences";
import { formatDate } from "@/lib/format";

/** The account's current answer to the consent notice, on the Profile
 * page: what it means today, when it was given, and the way to change
 * it (the notice itself - the only place an answer is recorded). */
export function ConsentCard() {
  const t = useT().consent.status;
  const locale = useLocale();
  const prefs = usePreferences();
  const consent = prefs.data?.consent;
  if (!consent) return null;
  const Icon = consent.given ? ShieldCheck : ShieldOff;
  return (
    <Card className="p-5 flex flex-col gap-3" data-testid="consent-card" data-given={consent.given}>
      <div className="flex items-start gap-3">
        <span
          aria-hidden
          className={`size-10 shrink-0 rounded-2xl grid place-items-center ${consent.given ? "bg-accent-soft text-accent-strong" : "bg-surface-2 text-muted"}`}
        >
          <Icon className="size-5" />
        </span>
        <div className="min-w-0">
          <h2 className="text-lg font-bold leading-snug">{t.title}</h2>
          <p className="text-sm text-fg/85 mt-1">{consent.given ? t.given : t.notGiven}</p>
          {consent.answered_at && <p className="text-xs text-muted mt-1">{t.answeredOn(formatDate(consent.answered_at, locale))}</p>}
        </div>
      </div>
      <ButtonLink href="/consent?next=/profile" variant="secondary" size="md">
        {consent.version === consent.current ? t.change : t.view}
      </ButtonLink>
    </Card>
  );
}
