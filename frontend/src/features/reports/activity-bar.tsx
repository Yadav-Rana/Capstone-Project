"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useMutationState } from "@tanstack/react-query";
import { CheckCircle2, UploadCloud } from "lucide-react";
import { useT } from "@/i18n/client";
import { UPLOAD_KEY } from "@/lib/api/reports";
import type { Report } from "@/lib/api/types";

const SHOW_DONE_MS = 8_000;

type Upload = { status: string; file: string; report?: Report; duplicate?: boolean; submittedAt: number };

/**
 * A slim strip under the header for work that outlives its screen: an
 * upload started on the Upload page keeps going when the user moves on,
 * and this is where they see it finish and can open the report. Rendered
 * only while there is something to show, so it costs no layout otherwise.
 */
export function ActivityBar() {
  const t = useT();
  const uploads = useMutationState<Upload>({
    filters: { mutationKey: UPLOAD_KEY },
    select: (m) => ({
      status: m.state.status,
      file: (m.state.variables as File | undefined)?.name ?? "",
      report: (m.state.data as { report: Report } | undefined)?.report,
      // identical bytes: the API returned the existing report, so say so here -
      // the upload screen is already gone by the time this is shown
      duplicate: (m.state.data as { duplicate?: boolean } | undefined)?.duplicate,
      submittedAt: m.state.submittedAt,
    }),
  });
  // a finished upload stays visible for a grace period, then a timer
  // (not the render) marks it expired
  const [expired, setExpired] = useState<number[]>([]);
  useEffect(() => {
    const timers = uploads
      .filter((u) => u.status === "success" && !expired.includes(u.submittedAt))
      .map((u) => setTimeout(() => setExpired((e) => [...e, u.submittedAt]), Math.max(0, u.submittedAt + SHOW_DONE_MS - Date.now())));
    return () => timers.forEach(clearTimeout);
  }, [uploads, expired]);
  const pending = uploads.filter((u) => u.status === "pending");
  const recent = uploads.filter((u) => u.status === "success" && u.report && !expired.includes(u.submittedAt));
  if (pending.length === 0 && recent.length === 0) return null;

  return (
    <div role="status" aria-live="polite" className="border-b border-border bg-accent-soft/60 print:hidden" data-testid="activity-bar">
      <ul className="mx-auto max-w-6xl px-4 flex flex-col gap-1 py-2 text-sm">
        {pending.map((u, i) => (
          <li key={`p${i}`} className="flex items-center gap-2 min-h-8">
            <UploadCloud className="size-4 shrink-0 text-accent-strong animate-pulse" aria-hidden />
            <span className="truncate">{t.activity.uploading(u.file)}</span>
          </li>
        ))}
        {recent.map((u, i) => (
          <li key={`d${i}`} className="flex items-center gap-2 min-h-8">
            <CheckCircle2 className="size-4 shrink-0 text-accent-strong" aria-hidden />
            <span className="truncate" data-testid={u.duplicate ? "activity-duplicate" : undefined}>
              {u.duplicate ? t.activity.duplicate(u.file) : t.activity.uploaded(u.file)}
            </span>
            <Link href={`/reports/${u.report!.id}`} className="font-semibold text-accent-strong underline underline-offset-2 shrink-0">
              {t.activity.open}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
