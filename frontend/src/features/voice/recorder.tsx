"use client";

import { useEffect, useRef, useState } from "react";
import { Check, Mic, Square, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { useLogVital, useVitals, useVoiceParse } from "@/lib/api/vitals";
import type { Vital, VoiceCandidate, VoiceParse } from "@/lib/api/types";
import { formatDate } from "@/lib/format";
import { strings } from "@/lib/strings";
import { cn } from "@/lib/cn";
import { ErrorNote } from "@/features/reports/error-note";

function pickMime(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined;
  return ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus"].find((t) =>
    MediaRecorder.isTypeSupported(t),
  );
}

function vitalText(kind: string, value: number, value2: number | null, unit?: string | null): string {
  const name = strings.speak.vitalKind[kind] ?? kind;
  const v = value2 != null ? `${value}/${value2}` : `${value}`;
  return `${name} · ${v}${unit ? ` ${unit}` : ""}`;
}

function CandidateRow({
  candidate, transcript, onDone,
}: {
  candidate: VoiceCandidate;
  transcript: string;
  onDone: () => void;
}) {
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
  return (
    <Card className="p-4 flex items-center gap-3" data-testid="voice-candidate">
      <span className="min-w-0 flex-1 font-semibold">
        {vitalText(candidate.kind, candidate.value, candidate.value2, candidate.unit)}
      </span>
      {state === "saved" ? (
        <Badge tone="sage">
          <Check className="size-3.5" aria-hidden /> {strings.speak.savedOne}
        </Badge>
      ) : (
        <>
          <Button type="button" onClick={confirm} disabled={log.isPending} className="min-h-11 px-4 text-sm">
            {strings.speak.confirm}
          </Button>
          <Button type="button" variant="ghost" onClick={onDone} disabled={log.isPending} className="min-h-11 px-3 text-sm">
            <X className="size-4" aria-hidden /> {strings.speak.dismiss}
          </Button>
        </>
      )}
      {log.error && <ErrorNote error={log.error} />}
    </Card>
  );
}

export function VoiceRecorder() {
  const s = strings.speak;
  const parse = useVoiceParse();
  const vitals = useVitals();
  const [recording, setRecording] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [result, setResult] = useState<VoiceParse | null>(null);
  const [dismissed, setDismissed] = useState<number[]>([]);
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const supported = typeof window !== "undefined" && !!navigator.mediaDevices && typeof MediaRecorder !== "undefined";

  useEffect(() => () => recorder.current?.stream.getTracks().forEach((t) => t.stop()), []);

  async function start() {
    setProblem(null);
    setResult(null);
    setDismissed([]);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mime = pickMime();
      const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      chunks.current = [];
      rec.ondataavailable = (e) => e.data.size > 0 && chunks.current.push(e.data);
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunks.current, { type: rec.mimeType || "audio/webm" });
        try {
          setResult(await parse.mutateAsync(blob));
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

  const candidates = result?.candidates.filter((_, i) => !dismissed.includes(i)) ?? [];
  const recent = vitals.data?.slice(0, 6) ?? [];

  return (
    <div className="flex flex-col gap-6 max-w-xl">
      <div>
        <h1 className="text-3xl font-bold">{s.title}</h1>
        <p className="text-muted mt-1">{s.lead}</p>
      </div>

      {!supported && <p role="alert" className="text-bad font-medium">{s.unsupported}</p>}

      {supported && (
        <div className="flex flex-col items-center gap-3 py-4">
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
            <p className="mt-1">{result.transcript || "…"}</p>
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
          {candidates.length === 0 && result.candidates.length > 0 && null}
          <Button type="button" variant="secondary" onClick={start} className="self-start">
            {s.tryAgain}
          </Button>
        </section>
      )}

      <section className="flex flex-col gap-2" aria-label={s.recent}>
        <h2 className="text-xl font-bold">{s.recent}</h2>
        {vitals.isPending && <Spinner />}
        {vitals.error && <ErrorNote error={vitals.error} />}
        {vitals.data && recent.length === 0 && <p className="text-muted">{strings.trends.noVitals}</p>}
        <ul className="flex flex-col gap-2">
          {recent.map((v: Vital) => (
            <li key={v.id} className="flex items-center justify-between gap-3 rounded-2xl border border-border bg-surface px-4 py-3">
              <span className="font-semibold">{vitalText(v.kind, v.value, v.value2, v.unit)}</span>
              <span className="text-xs text-muted">
                {formatDate(v.measured_at)} · {v.source === "voice" ? s.sourceVoice : s.sourceManual}
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
