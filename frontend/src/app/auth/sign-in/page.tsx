import type { Metadata } from "next";
import { AuthForm } from "@/features/auth/auth-form";
import { strings } from "@/lib/strings";
import { signInWithEmail } from "./actions";

export const metadata: Metadata = { title: strings.auth.signIn };

export default function SignInPage() {
  return <AuthForm mode="sign-in" action={signInWithEmail} />;
}
