import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { ProfileForm } from "@/features/profile/profile-form";
import { getDictionary } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getDictionary()).profile.title };
}

export default function ProfilePage() {
  return (
    <AppShell>
      <ProfileForm />
    </AppShell>
  );
}
