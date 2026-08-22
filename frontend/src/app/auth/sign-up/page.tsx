import type { Metadata } from "next";
import { AuthForm } from "@/features/auth/auth-form";
import { strings } from "@/lib/strings";
import { signUpWithEmail } from "./actions";

export const metadata: Metadata = { title: strings.auth.signUp };

export default function SignUpPage() {
  return <AuthForm mode="sign-up" action={signUpWithEmail} />;
}
