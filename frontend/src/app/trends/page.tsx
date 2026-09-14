import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { TrendsScreen } from "@/features/predictions/trends-screen";
import { getDictionary } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getDictionary()).trends.title };
}

export default function TrendsPage() {
  return (
    <AppShell>
      <TrendsScreen />
    </AppShell>
  );
}
