import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { ReportsList } from "@/features/reports/reports-list";
import { getDictionary } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getDictionary()).reports.title };
}

export default function ReportsPage() {
  return (
    <AppShell>
      <ReportsList />
    </AppShell>
  );
}
