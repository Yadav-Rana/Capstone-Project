"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { FileText, Image as ImageIcon, UploadCloud } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Page, PageHeader } from "@/components/page";
import { useUploadReport } from "@/lib/api/reports";
import { formatBytes } from "@/lib/format";
import { useT } from "@/i18n/client";
import { useConsentGiven } from "@/features/consent/consent-gate";
import { ErrorNote } from "./error-note";

const ACCEPT = ["application/pdf", "image/jpeg", "image/png"];
const MAX_BYTES = 25 * 1024 * 1024;

export function UploadForm() {
  const t = useT();
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const upload = useUploadReport();
  const consented = useConsentGiven();
  // leaving mid-upload must not yank the user to the report later: the
  // upload itself carries on (keyed mutation, shown in the activity bar)
  // set true in the effect body too: dev Strict Mode runs mount -> cleanup ->
  // mount, and a ref left false there skipped the navigation after upload
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  function choose(f: File | null) {
    setProblem(null);
    setNote(null);
    if (!f) return setFile(null);
    if (!ACCEPT.includes(f.type)) return setProblem(t.upload.badType);
    if (f.size > MAX_BYTES) return setProblem(t.upload.tooBig);
    setFile(f);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    const { report, duplicate } = await upload.mutateAsync(file);
    if (!mounted.current) return;
    if (duplicate) setNote(t.upload.duplicate);
    router.push(`/reports/${report.id}`);
  }

  const Icon = file?.type === "application/pdf" ? FileText : ImageIcon;

  return (
    <Page width="reading" className="gap-4">
    <form onSubmit={submit} className="flex flex-col gap-4">
      <PageHeader title={t.upload.title} lead={t.upload.lead} />
      <p className="text-sm text-muted">{t.upload.privacy}</p>

      {consented === false && (
        <p className="rounded-2xl bg-warn/15 text-fg px-4 py-3 text-sm" data-testid="upload-consent-note">
          {t.upload.needConsent}{" "}
          <Link href="/consent?next=/reports/upload" className="font-semibold underline underline-offset-2">
            {t.consent.status.change}
          </Link>
        </p>
      )}

      <input
        ref={input}
        type="file"
        accept={ACCEPT.join(",")}
        className="sr-only"
        onChange={(e) => choose(e.target.files?.[0] ?? null)}
        data-testid="file-input"
      />

      {file ? (
        <Card className="p-5 flex items-center gap-4">
          <span aria-hidden className="size-12 rounded-2xl bg-accent-soft text-accent-strong grid place-items-center shrink-0">
            <Icon className="size-6" />
          </span>
          <span className="min-w-0 flex-1">
            <span className="block font-semibold truncate">{file.name}</span>
            <span className="block text-sm text-muted">{formatBytes(file.size)}</span>
          </span>
          <Button type="button" variant="ghost" onClick={() => input.current?.click()} disabled={upload.isPending}>
            {t.upload.change}
          </Button>
        </Card>
      ) : (
        <button
          type="button"
          onClick={() => input.current?.click()}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            choose(e.dataTransfer.files?.[0] ?? null);
          }}
          className="rounded-tile border-2 border-dashed border-accent/50 bg-surface hover:bg-accent-soft/40 p-10 min-h-48 flex flex-col items-center justify-center gap-3 text-center"
        >
          <UploadCloud className="size-12 text-accent" aria-hidden />
          <span className="text-lg font-semibold">{t.upload.drop}</span>
          <span className="text-sm text-muted">{t.upload.dropHint}</span>
        </button>
      )}

      {problem && (
        <p role="alert" className="text-bad font-medium">
          {problem}
        </p>
      )}
      {note && <p className="text-fg/80">{note}</p>}
      {upload.error && <ErrorNote error={upload.error} />}

      <Button type="submit" size="lg" disabled={!file || upload.isPending} data-testid="upload-submit">
        {upload.isPending ? t.upload.uploading : t.upload.submit}
      </Button>
    </form>
    </Page>
  );
}
