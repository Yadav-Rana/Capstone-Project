import type { Metadata } from "next";
import { AuthForm } from "@/features/auth/auth-form";
import { getDictionary } from "@/i18n/server";
import { signInWithEmail } from "./actions";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getDictionary()).auth.signIn };
}

export default function SignInPage() {
  return <AuthForm mode="sign-in" action={signInWithEmail} />;
}
