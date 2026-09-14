"use client";

import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { useT } from "@/i18n/client";
import { cn } from "@/lib/cn";

/** Password input with a show/hide toggle. The toggle's accessible name is
 * sr-only text (not aria-label) so `getByLabel("Password")` still resolves
 * to the input alone; the eye button announces as "Show password". */
export function PasswordField({
  id,
  className,
  ...rest
}: Omit<React.InputHTMLAttributes<HTMLInputElement>, "type"> & { id: string }) {
  const t = useT();
  const [shown, setShown] = useState(false);
  return (
    <div className="relative">
      <input id={id} type={shown ? "text" : "password"} className={cn(className, "pr-14")} {...rest} />
      <button
        type="button"
        onClick={() => setShown((s) => !s)}
        aria-controls={id}
        className="absolute inset-y-0 right-1 my-auto size-11 grid place-items-center rounded-full text-muted hover:text-fg hover:bg-surface-2"
        data-testid="password-toggle"
      >
        {shown ? <EyeOff className="size-5" aria-hidden /> : <Eye className="size-5" aria-hidden />}
        <span className="sr-only">{shown ? t.auth.hidePassword : t.auth.showPassword}</span>
      </button>
    </div>
  );
}
