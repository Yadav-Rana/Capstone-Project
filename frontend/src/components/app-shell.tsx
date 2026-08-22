"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { FileText, Home, LineChart, LogOut, Mic, Stethoscope } from "lucide-react";
import { authClient } from "@/lib/auth/client";
import { forgetToken } from "@/lib/api/client";
import { strings } from "@/lib/strings";
import { cn } from "@/lib/cn";

const tabs = [
  { href: "/", label: strings.nav.home, icon: Home },
  { href: "/reports", label: strings.nav.reports, icon: FileText },
  { href: "/speak", label: strings.nav.speak, icon: Mic, soon: true },
  { href: "/trends", label: strings.nav.trends, icon: LineChart, soon: true },
  { href: "/doctor", label: strings.nav.doctor, icon: Stethoscope, soon: true },
];

function Logo() {
  return (
    <Link href="/" className="flex items-center gap-2 font-bold text-sage-800 text-lg">
      <span aria-hidden className="size-8 rounded-xl bg-sage-600 grid place-items-center">
        <span className="size-3.5 rounded-full bg-cream-50" />
      </span>
      {strings.appName}
    </Link>
  );
}

function UserMenu() {
  const router = useRouter();
  const { data } = authClient.useSession();
  const name = data?.user?.name ?? data?.user?.email ?? "";
  async function signOut() {
    forgetToken();
    await authClient.signOut();
    router.replace("/auth/sign-in");
    router.refresh();
  }
  return (
    <div className="flex items-center gap-3">
      <span className="hidden sm:inline text-sm text-ink-700 max-w-40 truncate">{name}</span>
      <button
        onClick={signOut}
        className="min-h-11 min-w-11 inline-flex items-center gap-2 rounded-full px-3 text-sm font-semibold text-ink-700 hover:bg-cream-200"
      >
        <LogOut className="size-4" aria-hidden />
        <span className="hidden sm:inline">{strings.auth.signOut}</span>
        <span className="sr-only sm:hidden">{strings.auth.signOut}</span>
      </button>
    </div>
  );
}

/** Mobile: header + bottom tab bar. Desktop: the same tabs move into the
 * header and content widens to a multi-column layout (PLAN section 1). */
export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const active = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));
  return (
    <div className="min-h-dvh flex flex-col">
      <header className="sticky top-0 z-20 bg-cream-50/90 backdrop-blur border-b border-cream-200">
        <div className="mx-auto max-w-6xl px-4 h-16 flex items-center justify-between gap-4">
          <Logo />
          <nav className="hidden md:flex items-center gap-1" aria-label="Primary">
            {tabs.map((t) =>
              t.soon ? (
                <span
                  key={t.href}
                  className="min-h-11 inline-flex items-center gap-2 px-3 rounded-full text-sm text-ink-500"
                  title={strings.home.comingSoon}
                >
                  <t.icon className="size-4" aria-hidden /> {t.label}
                </span>
              ) : (
                <Link
                  key={t.href}
                  href={t.href}
                  aria-current={active(t.href) ? "page" : undefined}
                  className={cn(
                    "min-h-11 inline-flex items-center gap-2 px-3 rounded-full text-sm font-semibold",
                    active(t.href) ? "bg-sage-100 text-sage-900" : "text-ink-700 hover:bg-cream-200",
                  )}
                >
                  <t.icon className="size-4" aria-hidden /> {t.label}
                </Link>
              ),
            )}
          </nav>
          <UserMenu />
        </div>
      </header>

      <main className="flex-1 mx-auto w-full max-w-6xl px-4 py-6 pb-28 md:pb-10">{children}</main>

      <nav
        aria-label="Primary"
        className="md:hidden fixed bottom-0 inset-x-0 z-20 bg-white border-t border-cream-200 pb-[env(safe-area-inset-bottom)]"
      >
        <ul className="grid grid-cols-5">
          {tabs.map((t) => (
            <li key={t.href}>
              {t.soon ? (
                <span className="flex flex-col items-center gap-1 py-2 min-h-16 text-[11px] text-ink-500">
                  <t.icon className="size-6" aria-hidden />
                  {t.label}
                </span>
              ) : (
                <Link
                  href={t.href}
                  aria-current={active(t.href) ? "page" : undefined}
                  className={cn(
                    "flex flex-col items-center gap-1 py-2 min-h-16 text-[11px] font-semibold",
                    active(t.href) ? "text-sage-700" : "text-ink-700",
                  )}
                >
                  <t.icon className={cn("size-6", active(t.href) && "fill-sage-100")} aria-hidden />
                  {t.label}
                </Link>
              )}
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
}
