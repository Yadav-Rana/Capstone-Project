"use client";

import { useState } from "react";
import { BookOpen } from "lucide-react";
import { TextSkeleton } from "@/components/ui/skeleton";
import { useT } from "@/i18n/client";
import { useGlossary } from "@/lib/api/glossary";
import { EntryDetails } from "./entry-details";

/** "About this test" for a trend card: the glossary entry for the series'
 * LOINC code, opened on demand. Every value on a trend card is already
 * checked, so the high/low paragraphs are shown too. */
export function TestInfo({ code }: { code: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const g = useGlossary();
  const entry = g.data?.entries.find((e) => e.code === code);
  return (
    <div className="flex flex-col gap-2">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="min-h-11 self-start inline-flex items-center gap-2 rounded-full px-3 text-sm font-semibold text-accent-strong hover:bg-surface-2"
        data-testid="test-info-toggle"
      >
        <BookOpen className="size-4" aria-hidden /> {t.explain.about}
      </button>
      {open && (
        <div className="rounded-2xl bg-surface-2/60 px-4 py-3" data-testid="test-info">
          {g.isPending && <TextSkeleton lines={4} />}
          {entry && <EntryDetails entry={entry} compact />}
        </div>
      )}
    </div>
  );
}
