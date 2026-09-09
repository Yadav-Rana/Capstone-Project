import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { ProfileForm } from "@/features/profile/profile-form";
import { strings } from "@/lib/strings";

export const metadata: Metadata = { title: strings.profile.title };

export default function ProfilePage() {
  return (
    <AppShell>
      <ProfileForm />
    </AppShell>
  );
}
