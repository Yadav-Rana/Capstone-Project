import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { ConsentCard } from "@/features/consent/consent-card";
import { ProfileForm } from "@/features/profile/profile-form";
import { getDictionary } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getDictionary()).profile.title };
}

export default function ProfilePage() {
  return (
    <AppShell>
      <div className="mx-auto w-full max-w-3xl flex flex-col gap-8">
        <ProfileForm />
        <ConsentCard />
      </div>
    </AppShell>
  );
}
