"use server";

import { redirect } from "next/navigation";
import { auth } from "@/lib/auth/server";
import type { AuthState } from "@/features/auth/auth-form";

export async function signInWithEmail(_prev: AuthState, formData: FormData): Promise<AuthState> {
  const { error } = await auth.signIn.email({
    email: String(formData.get("email") ?? "").trim(),
    password: String(formData.get("password") ?? ""),
  });
  if (error) return { error: error.message || "Could not sign in. Check your email and password." };
  redirect("/");
}
