"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { EyeOff, Lock, Send, Stethoscope, UserCheck } from "lucide-react";
import { LogoMark } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { useT } from "@/i18n/client";
import { useAnswerConsent, usePreferences } from "@/lib/api/preferences";
import { useReveal } from "@/lib/motion";
import { ErrorNote } from "@/features/reports/error-note";

/** Only same-site paths: `next` comes from the URL. */
function safeNext(next: string): string {
  return next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/consent") && !next.startsWith("/language")
    ? next
    : "/";
}

/** A masked page, drawn with CSS so the screen shows the idea without a
 * real report: the identifier rows are black bars, the test row stays. */
function MaskedSample() {
  const t = useT().consent.sample;
  const bar = "inline-block h-3 rounded-sm bg-fg align-middle";
  return (
    <figure className="rounded-tile border border-border bg-surface p-4 text-xs" aria-label={t.label}>
      <div className="flex flex-col gap-1.5 border-b border-border pb-2">
        <p>
          <span className="text-muted">{t.patient}: </span>
          <span className={bar} style={{ width: "42%" }} aria-hidden />
        </p>
        <p>
          <span className="text-muted">{t.age}: </span>
          <span className={bar} style={{ width: "18%" }} aria-hidden />
          <span className="ml-4 text-muted">{t.doctor}: </span>
          <span className={bar} style={{ width: "26%" }} aria-hidden />
        </p>
      </div>
      <div className="mt-2 grid grid-cols-[1fr_auto_auto] gap-x-4 font-medium">
        <span>{t.test}</span>
        <span>{t.value}</span>
        <span className="text-muted">{t.range}</span>
      </div>
      <figcaption className="mt-2 text-muted">{t.label}</figcaption>
    </figure>
  );
}

function Section({ icon: Icon, title, children }: { icon: typeof Send; title: string; children: React.ReactNode }) {
  return (
    <section className="flex gap-3">
      <span aria-hidden className="size-9 shrink-0 rounded-xl bg-accent-soft text-accent-strong grid place-items-center">
        <Icon className="size-4" />
      </span>
      <div className="min-w-0 flex flex-col gap-1.5">
        <h2 className="font-semibold leading-snug">{title}</h2>
        {children}
      </div>
    </section>
  );
}

/**
 * The consent notice - shown once after the language screen and again
 * whenever the notice changes, reachable any time from Profile. Both
 * answers are saved at the version shown, so "Not now" is remembered and
 * the app keeps working with what stays on the server (digital PDFs,
 * typed readings); the API refuses to send anything until "I agree".
 */
export function ConsentScreen({ next }: { next: string }) {
  const t = useT();
  const prefs = usePreferences();
  const answer = useAnswerConsent();
  const router = useRouter();
  const list = useReveal<HTMLDivElement>();
  const consent = prefs.data?.consent;
  const p = "text-sm leading-relaxed text-fg/85";

  async function decide(given: boolean) {
    if (!consent) return;
    try {
      await answer.mutateAsync({ version: consent.current, given });
      router.replace(safeNext(next));
    } catch {
      /* answer.error renders below */
    }
  }

  return (
    <main className="min-h-dvh flex items-center justify-center p-6">
      <div className="w-full max-w-lg flex flex-col gap-6">
        <div className="text-center">
          <LogoMark className="mx-auto size-14 mb-3" decorative />
          <h1 className="text-2xl font-bold">{t.consent.title}</h1>
          <p className="text-muted mt-1">{t.consent.lead}</p>
        </div>

        {consent?.given && <p className="text-sm text-center text-accent-strong font-medium">{t.consent.currentlyAgreed}</p>}

        <div ref={list} className="flex flex-col gap-5">
          <Section icon={Send} title={t.consent.leaves.title}>
            <p className={p}>{t.consent.leaves.scan}</p>
            <p className={p}>{t.consent.leaves.voice}</p>
            <p className={p}>{t.consent.leaves.purpose}</p>
          </Section>
          <Section icon={EyeOff} title={t.consent.masked.title}>
            <p className={p}>{t.consent.masked.body}</p>
            <MaskedSample />
            <p className="text-xs text-muted">{t.consent.masked.limit}</p>
          </Section>
          <Section icon={Lock} title={t.consent.stays.title}>
            <p className={p}>{t.consent.stays.body}</p>
          </Section>
          <Section icon={Stethoscope} title={t.consent.notAdvice.title}>
            <p className={p}>{t.consent.notAdvice.body}</p>
          </Section>
          <Section icon={UserCheck} title={t.consent.rights.title}>
            <p className={p}>{t.consent.rights.body}</p>
            <p className={p}>{t.consent.rights.deletion}</p>
            {/* only once answered: before that, the gate would bring the
                user straight back here */}
            {consent?.version != null && (
              <Link
                href="/profile#delete-account"
                className="self-start text-sm font-semibold text-accent-strong underline underline-offset-4 min-h-11 inline-flex items-center"
              >
                {t.consent.rights.deletionLink}
              </Link>
            )}
          </Section>
        </div>

        {prefs.error && <ErrorNote error={prefs.error} />}
        {answer.error && <ErrorNote error={answer.error} />}

        {consent ? (
          <div className="flex flex-col gap-3">
            <Button size="lg" onClick={() => decide(true)} disabled={answer.isPending} data-testid="consent-agree">
              {answer.isPending ? t.consent.saving : t.consent.agree}
            </Button>
            <Button size="lg" variant="secondary" onClick={() => decide(false)} disabled={answer.isPending} data-testid="consent-decline">
              {t.consent.decline}
            </Button>
          </div>
        ) : (
          !prefs.error && (
            <SkeletonGroup className="flex flex-col gap-3">
              <Skeleton className="h-14 rounded-full" />
              <Skeleton className="h-14 rounded-full" />
            </SkeletonGroup>
          )
        )}
      </div>
    </main>
  );
}
