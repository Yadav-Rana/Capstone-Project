import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { UploadForm } from "@/features/reports/upload-form";
import { getDictionary } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getDictionary()).upload.title };
}

export default function UploadPage() {
  return (
    <AppShell>
      <UploadForm />
    </AppShell>
  );
}
