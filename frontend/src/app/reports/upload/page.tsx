import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { UploadForm } from "@/features/reports/upload-form";
import { strings } from "@/lib/strings";

export const metadata: Metadata = { title: strings.upload.title };

export default function UploadPage() {
  return (
    <AppShell>
      <UploadForm />
    </AppShell>
  );
}
