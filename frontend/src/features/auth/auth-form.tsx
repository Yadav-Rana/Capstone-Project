"use client";

import Link from "next/link";
import { useActionState } from "react";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n/client";
import { LogoMark } from "@/components/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { LanguageSwitcher } from "@/features/language/language-switcher";
import { useReveal } from "@/lib/motion";
import { PasswordField } from "./password-field";

export type AuthState = { error: string } | null;
type Action = (prev: AuthState, formData: FormData) => Promise<AuthState>;

const field =
  "min-h-12 w-full rounded-2xl border border-border bg-surface px-4 text-base placeholder:text-muted/70 " +
  "focus:border-accent";

export function AuthForm({ mode, action }: { mode: "sign-in" | "sign-up"; action: Action }) {
  const t = useT();
  const [state, formAction, pending] = useActionState(action, null);
  const reveal = useReveal<HTMLFormElement>(mode);
  const signUp = mode === "sign-up";
  const passwordId = `${mode}-password`;
  return (
    <main className="min-h-dvh flex items-center justify-center p-6">
      {/* top-right, together: language (this browser only before sign-in -
          the account choice comes after login) and theme */}
      <div className="fixed top-3 right-3 z-20 flex items-center gap-1">
        <LanguageSwitcher persist={false} />
        <ThemeToggle />
      </div>
      <form ref={reveal} action={formAction} className="w-full max-w-sm flex flex-col gap-4" noValidate={false}>
        <div className="text-center mb-2">
          <LogoMark className="mx-auto size-16 mb-3" decorative />
          <h1 className="text-2xl font-bold">{t.appName}</h1>
          <p className="text-muted text-sm mt-1">{t.tagline}</p>
        </div>

        {signUp && (
          <label className="flex flex-col gap-1 text-sm font-semibold">
            {t.auth.name}
            <input name="name" autoComplete="name" required className={field} suppressHydrationWarning />
          </label>
        )}
        <label className="flex flex-col gap-1 text-sm font-semibold">
          {t.auth.email}
          {/* suppressHydrationWarning: password managers / mail extensions decorate these inputs before React hydrates (seen: data-temp-mail-org) */}
          <input name="email" type="email" autoComplete="email" required inputMode="email" className={field} suppressHydrationWarning />
        </label>
        <div className="flex flex-col gap-1 text-sm font-semibold">
          <label htmlFor={passwordId}>{t.auth.password}</label>
          <PasswordField
            id={passwordId}
            name="password"
            autoComplete={signUp ? "new-password" : "current-password"}
            required
            minLength={8}
            className={field}
            suppressHydrationWarning
          />
          {signUp && <span className="text-xs font-normal text-muted">{t.auth.passwordHint}</span>}
        </div>

        {state?.error && (
          <p role="alert" className="rounded-2xl bg-bad-soft text-bad px-4 py-3 text-sm font-medium">
            {state.error}
          </p>
        )}

        <Button type="submit" size="lg" disabled={pending}>
          {pending ? t.auth.working : signUp ? t.auth.signUp : t.auth.signIn}
        </Button>

        <p className="text-center text-sm text-muted">
          {signUp ? t.auth.haveAccount : t.auth.noAccount}{" "}
          <Link href={signUp ? "/auth/sign-in" : "/auth/sign-up"} className="font-semibold text-accent-strong">
            {signUp ? t.auth.signIn : t.auth.signUp}
          </Link>
        </p>
      </form>
    </main>
  );
}
