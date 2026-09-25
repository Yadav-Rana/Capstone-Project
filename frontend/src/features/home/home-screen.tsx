"use client";

import Link from "next/link";
import { BookOpen, LineChart, Mic, Stethoscope, Upload } from "lucide-react";
import { authClient } from "@/lib/auth/client";
import { useReports } from "@/lib/api/reports";
import { useT } from "@/i18n/client";
import { ActionTile } from "./action-tile";
import { ReportCard } from "@/features/reports/report-card";
import { ListSkeleton } from "@/components/ui/skeleton";
import { Page, PageHeader, Section } from "@/components/page";
import { ErrorNote } from "@/features/reports/error-note";
import { useReveal } from "@/lib/motion";

export function HomeScreen() {
  const t = useT();
  const { data: session } = authClient.useSession();
  const reports = useReports();
  const recent = reports.data?.slice(0, 4) ?? [];
  const tiles = useReveal<HTMLElement>();
  const list = useReveal<HTMLUListElement>(recent.length);
  return (
    <Page className="gap-8">
      <PageHeader title={t.home.greeting(session?.user?.name)} lead={t.home.prompt} />

      <section ref={tiles} className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label={t.home.prompt}>
        <ActionTile href="/reports/upload" icon={Upload} {...t.home.upload} />
        <ActionTile href="/speak" icon={Mic} {...t.home.speak} />
        <ActionTile href="/trends" icon={LineChart} {...t.home.trends} />
        <ActionTile href="/doctor" icon={Stethoscope} {...t.home.doctor} />
      </section>

      <Section
        title={t.home.recent}
        action={
          recent.length > 0 && (
            <Link href="/reports" className="text-sm font-semibold text-accent-strong min-h-11 inline-flex items-center">
              {t.home.seeAll}
            </Link>
          )
        }
      >
        {reports.isPending && <ListSkeleton rows={2} />}
        {reports.error && <ErrorNote error={reports.error} />}
        {reports.data && recent.length === 0 && <p className="text-muted">{t.home.none}</p>}
        <ul ref={list} className="grid gap-3 md:grid-cols-2">
          {recent.map((r) => (
            <li key={r.id}>
              <ReportCard report={r} />
            </li>
          ))}
        </ul>
      </Section>

      <section>
        <Link
          href="/glossary"
          className="flex min-h-16 items-center gap-4 rounded-card border border-border bg-surface px-4 py-3 shadow-card hover:bg-surface-2"
          data-testid="home-glossary"
        >
          <span className="inline-flex size-11 shrink-0 items-center justify-center rounded-full bg-accent-soft text-accent-strong">
            <BookOpen className="size-6" aria-hidden />
          </span>
          <span>
            <span className="block font-bold">{t.home.glossary.title}</span>
            <span className="text-sm text-muted">{t.home.glossary.hint}</span>
          </span>
        </Link>
      </section>
    </Page>
  );
}
