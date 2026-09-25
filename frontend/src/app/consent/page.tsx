import type { Metadata } from "next";
import { ConsentScreen } from "@/features/consent/consent-screen";
import { getDictionary } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getDictionary()).consent.title };
}

export default async function ConsentPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { next } = await searchParams;
  return <ConsentScreen next={typeof next === "string" ? next : "/"} />;
}
