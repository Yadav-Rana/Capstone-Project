import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { VoiceRecorder } from "@/features/voice/recorder";
import { getDictionary } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getDictionary()).speak.title };
}

export default function SpeakPage() {
  return (
    <AppShell>
      <VoiceRecorder />
    </AppShell>
  );
}
