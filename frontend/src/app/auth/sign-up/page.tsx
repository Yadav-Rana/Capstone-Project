import type { Metadata } from "next";
import { AuthForm } from "@/features/auth/auth-form";
import { getDictionary } from "@/i18n/server";
import { signUpWithEmail } from "./actions";

export async function generateMetadata(): Promise<Metadata> {
  return { title: (await getDictionary()).auth.signUp };
}

export default function SignUpPage() {
  return <AuthForm mode="sign-up" action={signUpWithEmail} />;
}
