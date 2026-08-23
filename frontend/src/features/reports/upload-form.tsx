"use client";

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { FileText, Image as ImageIcon, UploadCloud } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useUploadReport } from "@/lib/api/reports";
import { formatBytes } from "@/lib/format";
import { strings } from "@/lib/strings";
import { ErrorNote } from "./error-note";

const ACCEPT = ["application/pdf", "image/jpeg", "image/png"];
const MAX_BYTES = 25 * 1024 * 1024;

export function UploadForm() {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const upload = useUploadReport();

  function choose(f: File | null) {
    setProblem(null);
    setNote(null);
    if (!f) return setFile(null);
    if (!ACCEPT.includes(f.type)) return setProblem(strings.upload.badType);
    if (f.size > MAX_BYTES) return setProblem(strings.upload.tooBig);
    setFile(f);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    const { report, duplicate } = await upload.mutateAsync(file);
    if (duplicate) setNote(strings.upload.duplicate);
    router.push(`/reports/${report.id}`);
  }

  const Icon = file?.type === "application/pdf" ? FileText : ImageIcon;

  return (
    <form onSubmit={submit} className="flex flex-col gap-4 max-w-xl">
      <div>
        <h1 className="text-3xl font-bold">{strings.upload.title}</h1>
        <p className="text-muted mt-1">{strings.upload.lead}</p>
      </div>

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
            {strings.upload.change}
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
          <span className="text-lg font-semibold">{strings.upload.drop}</span>
          <span className="text-sm text-muted">{strings.upload.dropHint}</span>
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
        {upload.isPending ? strings.upload.uploading : strings.upload.submit}
      </Button>
    </form>
  );
}
