"use server";

import { redirect } from "next/navigation";
import { auth } from "@/lib/auth/server";
import { getDictionary, getLocale } from "@/i18n/server";
import type { AuthState } from "@/features/auth/auth-form";

export async function signUpWithEmail(_prev: AuthState, formData: FormData): Promise<AuthState> {
  const { error } = await auth.signUp.email({
    name: String(formData.get("name") ?? "").trim(),
    email: String(formData.get("email") ?? "").trim(),
    password: String(formData.get("password") ?? ""),
  });
  if (error) {
    // the auth server's messages are English-only
    const fallback = (await getDictionary()).auth.signUpFailed;
    return { error: (await getLocale()) === "en" && error.message ? error.message : fallback };
  }
  redirect("/");
}
