import type { Metadata } from "next";
import { AppShell } from "@/components/app-shell";
import { DeleteAccountCard } from "@/features/account/delete-account-card";
import { ConsentCard } from "@/features/consent/consent-card";
import { ProfileForm } from "@/features/profile/profile-form";
import { getDictionary } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getDictionary()).profile.title };
}

export default async function ProfilePage() {
  const t = await getDictionary();
  return (
    <AppShell>
      <div className="mx-auto w-full max-w-3xl flex flex-col gap-8">
        <ProfileForm />
        <section aria-labelledby="data-heading" className="flex flex-col gap-4">
          <h2 id="data-heading" className="text-sm font-semibold uppercase tracking-wide text-muted px-1">
            {t.profile.dataHeading}
          </h2>
          <ConsentCard />
          <DeleteAccountCard />
        </section>
      </div>
    </AppShell>
  );
}
