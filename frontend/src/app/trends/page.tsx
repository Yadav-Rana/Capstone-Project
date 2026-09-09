import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { TrendsScreen } from "@/features/predictions/trends-screen";
import { strings } from "@/lib/strings";

export const metadata: Metadata = { title: strings.trends.title };

export default function TrendsPage() {
  return (
    <AppShell>
      <TrendsScreen />
    </AppShell>
  );
}
