import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { ReportsList } from "@/features/reports/reports-list";
import { strings } from "@/lib/strings";

export const metadata: Metadata = { title: strings.reports.title };

export default function ReportsPage() {
  return (
    <AppShell>
      <ReportsList />
    </AppShell>
  );
}
