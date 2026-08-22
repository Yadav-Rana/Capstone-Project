"use client";

import Link from "next/link";
import { useActionState } from "react";
import { Button } from "@/components/ui/button";
import { strings } from "@/lib/strings";

export type AuthState = { error: string } | null;
type Action = (prev: AuthState, formData: FormData) => Promise<AuthState>;

const field =
  "min-h-12 w-full rounded-2xl border border-cream-300 bg-white px-4 text-base placeholder:text-ink-500/70 " +
  "focus:border-sage-500";

export function AuthForm({ mode, action }: { mode: "sign-in" | "sign-up"; action: Action }) {
  const [state, formAction, pending] = useActionState(action, null);
  const signUp = mode === "sign-up";
  return (
    <main className="min-h-dvh flex items-center justify-center p-6">
      <form action={formAction} className="w-full max-w-sm flex flex-col gap-4" noValidate={false}>
        <div className="text-center mb-2">
          <div aria-hidden className="mx-auto size-14 rounded-2xl bg-sage-600 grid place-items-center mb-3">
            <span className="size-6 rounded-full bg-cream-50" />
          </div>
          <h1 className="text-2xl font-bold">{strings.appName}</h1>
          <p className="text-ink-500 text-sm mt-1">{strings.tagline}</p>
        </div>

        {signUp && (
          <label className="flex flex-col gap-1 text-sm font-semibold">
            {strings.auth.name}
            <input name="name" autoComplete="name" required className={field} suppressHydrationWarning />
          </label>
        )}
        <label className="flex flex-col gap-1 text-sm font-semibold">
          {strings.auth.email}
          {/* suppressHydrationWarning: password managers / mail extensions decorate these inputs before React hydrates (seen: data-temp-mail-org) */}
          <input name="email" type="email" autoComplete="email" required inputMode="email" className={field} suppressHydrationWarning />
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold">
          {strings.auth.password}
          <input
            name="password"
            type="password"
            autoComplete={signUp ? "new-password" : "current-password"}
            required
            minLength={8}
            className={field}
            suppressHydrationWarning
          />
          {signUp && <span className="text-xs font-normal text-ink-500">{strings.auth.passwordHint}</span>}
        </label>

        {state?.error && (
          <p role="alert" className="rounded-2xl bg-bad-100 text-bad-700 px-4 py-3 text-sm font-medium">
            {state.error}
          </p>
        )}

        <Button type="submit" size="lg" disabled={pending}>
          {pending ? strings.auth.working : signUp ? strings.auth.signUp : strings.auth.signIn}
        </Button>

        <p className="text-center text-sm text-ink-500">
          {signUp ? strings.auth.haveAccount : strings.auth.noAccount}{" "}
          <Link href={signUp ? "/auth/sign-in" : "/auth/sign-up"} className="font-semibold text-sage-700">
            {signUp ? strings.auth.signIn : strings.auth.signUp}
          </Link>
        </p>
      </form>
    </main>
  );
}
