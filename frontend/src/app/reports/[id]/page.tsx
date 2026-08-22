import { AppShell } from "@/components/app-shell";
import { ReportDetail } from "@/features/reports/report-detail";

export default async function ReportPage({ params }: PageProps<"/reports/[id]">) {
  const { id } = await params;
  return (
    <AppShell>
      <ReportDetail id={id} />
    </AppShell>
  );
}
