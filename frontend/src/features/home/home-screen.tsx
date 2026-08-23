"use client";

import Link from "next/link";
import { LineChart, Mic, Stethoscope, Upload } from "lucide-react";
import { authClient } from "@/lib/auth/client";
import { useReports } from "@/lib/api/reports";
import { strings } from "@/lib/strings";
import { ActionTile } from "./action-tile";
import { ReportCard } from "@/features/reports/report-card";
import { Spinner } from "@/components/ui/spinner";
import { ErrorNote } from "@/features/reports/error-note";
import { useReveal } from "@/lib/motion";

export function HomeScreen() {
  const { data: session } = authClient.useSession();
  const reports = useReports();
  const recent = reports.data?.slice(0, 4) ?? [];
  const tiles = useReveal<HTMLElement>();
  const list = useReveal<HTMLUListElement>(recent.length);
  return (
    <div className="flex flex-col gap-8">
      <section>
        <h1 className="text-3xl font-bold">{strings.home.greeting(session?.user?.name)}</h1>
        <p className="text-muted mt-1">{strings.home.prompt}</p>
      </section>

      <section ref={tiles} className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label={strings.home.prompt}>
        <ActionTile href="/reports/upload" icon={Upload} {...strings.home.upload} />
        <ActionTile href="/speak" icon={Mic} {...strings.home.speak} soon />
        <ActionTile href="/trends" icon={LineChart} {...strings.home.trends} soon />
        <ActionTile href="/doctor" icon={Stethoscope} {...strings.home.doctor} soon />
      </section>

      <section className="flex flex-col gap-3">
        <div className="flex items-baseline justify-between">
          <h2 className="text-xl font-bold">{strings.home.recent}</h2>
          {recent.length > 0 && (
            <Link href="/reports" className="text-sm font-semibold text-accent-strong min-h-11 inline-flex items-center">
              {strings.home.seeAll}
            </Link>
          )}
        </div>
        {reports.isPending && <Spinner />}
        {reports.error && <ErrorNote error={reports.error} />}
        {reports.data && recent.length === 0 && <p className="text-muted">{strings.home.none}</p>}
        <ul ref={list} className="grid gap-3 md:grid-cols-2">
          {recent.map((r) => (
            <li key={r.id}>
              <ReportCard report={r} />
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
