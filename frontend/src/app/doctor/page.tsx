import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { DoctorSummary } from "@/features/doctor/doctor-summary";
import { getDictionary } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getDictionary()).doctor.title };
}

export default function DoctorPage() {
  return (
    <AppShell>
      <DoctorSummary />
    </AppShell>
  );
}
