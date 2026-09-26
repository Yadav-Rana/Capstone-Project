"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { AlertTriangle, Check, Mic, Square, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { Page, PageHeader, Section } from "@/components/page";
import { voiceStore } from "@/lib/voice-store";
import { useLocale, useT } from "@/i18n/client";
import { isLocale, localeNames, locales } from "@/i18n/config";
import type { Dictionary } from "@/i18n/dictionaries";
import { useLogVital, useVitals, useVoiceParse, type SpeakLanguage } from "@/lib/api/vitals";
import type { Vital, VoiceCandidate, VoiceParse } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/cn";
import { ErrorNote } from "@/features/reports/error-note";
import { useConsentGiven } from "@/features/consent/consent-gate";

const LANGUAGE_KEY = "speak.language";

// the speaking language lives outside React: localStorage when allowed, this
// module variable when storage is blocked. Unset = speak in the UI language.
let chosenLanguage: SpeakLanguage | null = null;
const languageListeners = new Set<() => void>();

function subscribeLanguage(onChange: () => void) {
  languageListeners.add(onChange);
  return () => {
    languageListeners.delete(onChange);
  };
}

function storedLanguage(): SpeakLanguage | null {
  if (chosenLanguage) return chosenLanguage;
  try {
    const saved = localStorage.getItem(LANGUAGE_KEY);
    return isLocale(saved) ? saved : null;
  } catch {
    return null;
  }
}

function chooseLanguage(l: SpeakLanguage) {
  chosenLanguage = l;
  try {
    localStorage.setItem(LANGUAGE_KEY, l);
  } catch {
    /* storage blocked - chosenLanguage still holds it for this visit */
  }
  languageListeners.forEach((notify) => notify());
}

function pickMime(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined;
  return ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus"].find((type) =>
    MediaRecorder.isTypeSupported(type),
  );
}

function vitalText(t: Dictionary, kind: string, value: number, value2: number | null, unit?: string | null): string {
  const name = t.speak.vitalKind[kind] ?? kind;
  const v = value2 != null ? `${value}/${value2}` : `${value}`;
  return `${name} · ${v}${unit ? ` ${unit}` : ""}`;
}

function CandidateRow({
  candidate,
  transcript,
  onDone,
}: {
  candidate: VoiceCandidate;
  transcript: string;
  onDone: () => void;
}) {
  const t = useT();
  const log = useLogVital();
  const [state, setState] = useState<"open" | "saved">("open");
  async function confirm() {
    await log.mutateAsync({
      kind: candidate.kind,
      value: candidate.value,
      value2: candidate.value2,
      unit: candidate.unit,
      source: "voice",
      note: transcript,
    });
    setState("saved");
  }
  // a reading that cannot be real is never offered for saving (the API
  // would refuse it): the user is asked to record it again
  if (candidate.check) {
    return (
      <Card className="p-4 flex flex-col gap-2 border-bad/30" data-testid="voice-candidate" data-check="impossible">
        <div className="flex items-center gap-3">
          <span className="min-w-0 flex-1 font-semibold">
            {vitalText(t, candidate.kind, candidate.value, candidate.value2, candidate.unit)}
          </span>
          <Badge tone="bad">
            <AlertTriangle className="size-3.5" aria-hidden /> {t.review.check.badge}
          </Badge>
          <Button type="button" variant="ghost" onClick={onDone} className="min-h-11 px-3 text-sm">
            <X className="size-4" aria-hidden /> {t.speak.dismiss}
          </Button>
        </div>
        <p className="text-sm text-bad">{t.speak.impossible}</p>
      </Card>
    );
  }
  return (
    <Card className="p-4 flex items-center gap-3" data-testid="voice-candidate">
      <span className="min-w-0 flex-1 font-semibold">
        {vitalText(t, candidate.kind, candidate.value, candidate.value2, candidate.unit)}
      </span>
      {state === "saved" ? (
        <Badge tone="sage">
          <Check className="size-3.5" aria-hidden /> {t.speak.savedOne}
        </Badge>
      ) : (
        <>
          <Button type="button" onClick={confirm} disabled={log.isPending} className="min-h-11 px-4 text-sm">
            {t.speak.confirm}
          </Button>
          <Button type="button" variant="ghost" onClick={onDone} disabled={log.isPending} className="min-h-11 px-3 text-sm">
            <X className="size-4" aria-hidden /> {t.speak.dismiss}
          </Button>
        </>
      )}
      {log.error && <ErrorNote error={log.error} />}
    </Card>
  );
}

export function VoiceRecorder() {
  const t = useT();
  const locale = useLocale();
  const s = t.speak;
  const consented = useConsentGiven();
  const parse = useVoiceParse();
  const vitals = useVitals();
  const [recording, setRecording] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  // what was heard last time lives outside the component (lib/voice-store):
  // leaving Speak while the clip is being understood, or after, and coming
  // back shows the same result and candidates
  const heard = useSyncExternalStore(voiceStore.subscribe, voiceStore.get, () => null);
  const result: VoiceParse | null = heard?.result ?? null;
  const dismissed = heard?.dismissed ?? [];
  const setDismissed = (update: (d: number[]) => number[]) => heard && voiceStore.set({ ...heard, dismissed: update(heard.dismissed) });
  const stored = useSyncExternalStore(subscribeLanguage, storedLanguage, () => null);
  const language: SpeakLanguage = stored ?? locale;
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const supported = typeof window !== "undefined" && !!navigator.mediaDevices && typeof MediaRecorder !== "undefined";

  useEffect(() => () => recorder.current?.stream.getTracks().forEach((track) => track.stop()), []);

  async function start() {
    setProblem(null);
    voiceStore.set(null);
    const spokenIn = language;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mime = pickMime();
      const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      chunks.current = [];
      rec.ondataavailable = (e) => e.data.size > 0 && chunks.current.push(e.data);
      rec.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        const blob = new Blob(chunks.current, { type: rec.mimeType || "audio/webm" });
        try {
          await parse.mutateAsync({ blob, language: spokenIn }); // onSuccess fills the store
        } catch {
          /* parse.error renders below */
        }
      };
      rec.start();
      recorder.current = rec;
      setRecording(true);
    } catch {
      setProblem(s.micDenied);
    }
  }

  function stop() {
    recorder.current?.stop();
    setRecording(false);
  }

  const recent = vitals.data?.slice(0, 6) ?? [];

  return (
    <Page width="reading" className="gap-6">
      <PageHeader title={s.title} lead={s.lead} />

      {!supported && <p role="alert" className="text-bad font-medium">{s.unsupported}</p>}

      {consented !== undefined && (
        <p className="text-sm text-muted" data-testid="speak-privacy">
          {consented ? s.privacyExternal : s.privacyLocal}
        </p>
      )}

      {supported && (
        <div className="flex flex-col items-center gap-3 py-4">
          <div className="flex flex-col items-center gap-2">
            <span className="text-sm font-semibold text-fg/80">{s.languageLabel}</span>
            <div className="flex flex-wrap justify-center gap-2" role="group" aria-label={s.languageLabel}>
              {locales.map((l) => (
                <button
                  key={l}
                  type="button"
                  lang={l}
                  aria-pressed={language === l}
                  onClick={() => chooseLanguage(l)}
                  disabled={recording || parse.isPending}
                  className={cn(
                    "min-h-11 rounded-full border px-5 text-sm font-semibold disabled:opacity-60",
                    language === l
                      ? "bg-accent text-accent-fg border-accent"
                      : "bg-surface border-border text-fg/80 hover:bg-surface-2",
                  )}
                >
                  {localeNames[l]}
                </button>
              ))}
            </div>
          </div>
          <button
            type="button"
            onClick={recording ? stop : start}
            disabled={parse.isPending}
            aria-label={recording ? s.stop : s.start}
            className={cn(
              "size-28 rounded-full grid place-items-center transition-colors shadow-card",
              recording ? "bg-bad text-white animate-pulse" : "bg-accent text-accent-fg hover:bg-accent-strong",
              parse.isPending && "opacity-50 pointer-events-none",
            )}
          >
            {recording ? <Square className="size-10" aria-hidden /> : <Mic className="size-12" aria-hidden />}
          </button>
          <p className="text-sm font-semibold text-fg/80">
            {recording ? s.recording : parse.isPending ? s.processing : s.start}
          </p>
          {parse.isPending && <p className="text-xs text-muted">{s.processingHint}</p>}
        </div>
      )}

      {problem && <p role="alert" className="text-bad font-medium">{problem}</p>}
      {parse.error && <ErrorNote error={parse.error} />}

      {result && (
        <section className="flex flex-col gap-3" aria-label={s.heard}>
          <Card className="p-4">
            <p className="text-xs font-semibold text-muted uppercase tracking-wide">{s.heard}</p>
            <p className="mt-1" lang={result.language}>{result.transcript || "…"}</p>
          </Card>
          {result.candidates.length === 0 ? (
            <p className="text-muted">{s.nothingFound}</p>
          ) : (
            <>
              <h2 className="font-bold">{s.candidates}</h2>
              {result.candidates.map((c, i) =>
                dismissed.includes(i) ? null : (
                  <CandidateRow
                    key={i}
                    candidate={c}
                    transcript={result.transcript}
                    onDone={() => setDismissed((d) => [...d, i])}
                  />
                ),
              )}
            </>
          )}
          <Button type="button" variant="secondary" onClick={start} className="self-start">
            {s.tryAgain}
          </Button>
        </section>
      )}

      <Section title={s.recent} aria-label={s.recent}>
        {vitals.isPending && (
          <SkeletonGroup className="flex flex-col gap-2">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-12 rounded-2xl" />
            ))}
          </SkeletonGroup>
        )}
        {vitals.error && <ErrorNote error={vitals.error} />}
        {vitals.data && recent.length === 0 && <p className="text-muted">{t.trends.noVitals}</p>}
        <ul className="flex flex-col gap-2">
          {recent.map((v: Vital) => (
            <li key={v.id} className="flex items-center justify-between gap-3 rounded-2xl border border-border bg-surface px-4 py-3">
              <span className="font-semibold">{vitalText(t, v.kind, v.value, v.value2, v.unit)}</span>
              <span className="text-xs text-muted">
                {formatDate(v.measured_at, locale)} · {v.source === "voice" ? s.sourceVoice : s.sourceManual}
              </span>
            </li>
          ))}
        </ul>
      </Section>
    </Page>
  );
}
