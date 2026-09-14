import type { Metadata } from "next";
import { LanguageScreen } from "@/features/language/language-screen";
import { getDictionary } from "@/i18n/server";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getDictionary()).language.title };
}

export default async function LanguagePage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { next } = await searchParams;
  return <LanguageScreen next={typeof next === "string" ? next : "/"} />;
}
