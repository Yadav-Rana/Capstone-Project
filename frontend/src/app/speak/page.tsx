import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { VoiceRecorder } from "@/features/voice/recorder";
import { strings } from "@/lib/strings";

export const metadata: Metadata = { title: strings.speak.title };

export default function SpeakPage() {
  return (
    <AppShell>
      <VoiceRecorder />
    </AppShell>
  );
}
