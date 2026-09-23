import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { GlossaryScreen } from "@/features/glossary/glossary-screen";
import { getDictionary } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getDictionary()).glossary.title };
}

export default function GlossaryPage() {
  return (
    <AppShell>
      <GlossaryScreen />
    </AppShell>
  );
}
