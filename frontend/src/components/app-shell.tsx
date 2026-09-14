"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { FileText, Home, LineChart, LogOut, Mic, Stethoscope } from "lucide-react";
import { useT } from "@/i18n/client";
import { authClient } from "@/lib/auth/client";
import { forgetToken } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { LanguageGate } from "@/features/language/language-gate";
import { LanguageSwitcher } from "@/features/language/language-switcher";
import { Wordmark } from "./logo";
import { ThemeToggle } from "./theme-toggle";

function useTabs() {
  const t = useT();
  return [
    { href: "/", label: t.nav.home, icon: Home },
    { href: "/reports", label: t.nav.reports, icon: FileText },
    { href: "/speak", label: t.nav.speak, icon: Mic },
    { href: "/trends", label: t.nav.trends, icon: LineChart },
    { href: "/doctor", label: t.nav.doctor, icon: Stethoscope, soon: true },
  ];
}

function Logo() {
  return (
    <Link href="/" className="rounded-full">
      <Wordmark />
    </Link>
  );
}

function UserMenu() {
  const t = useT();
  const { data } = authClient.useSession();
  const name = data?.user?.name ?? data?.user?.email ?? "";
  async function signOut() {
    forgetToken();
    await authClient.signOut();
    // hard navigation: drops every client cache (queries, object URLs, the
    // SDK's session cache) along with the session
    window.location.assign("/auth/sign-in");
  }
  return (
    <div className="flex items-center gap-0.5 sm:gap-2">
      <LanguageSwitcher />
      <ThemeToggle />
      <span className="hidden lg:inline text-sm text-fg/80 max-w-40 truncate">{name}</span>
      <button
        onClick={signOut}
        className="min-h-11 min-w-11 inline-flex items-center gap-2 rounded-full px-3 text-sm font-semibold text-fg/80 hover:bg-surface-2"
      >
        <LogOut className="size-4" aria-hidden />
        <span className="hidden sm:inline">{t.auth.signOut}</span>
        <span className="sr-only sm:hidden">{t.auth.signOut}</span>
      </button>
    </div>
  );
}

/** Mobile: header + bottom tab bar. Desktop: the same tabs move into the
 * header and content widens to a multi-column layout (PLAN section 1). */
export function AppShell({ children }: { children: React.ReactNode }) {
  const t = useT();
  const tabs = useTabs();
  const pathname = usePathname();
  const active = (href: string) => (href === "/" ? pathname === "/" : pathname.startsWith(href));
  return (
    <div className="min-h-dvh flex flex-col">
      <LanguageGate />
      <header className="sticky top-0 z-20 bg-bg/85 backdrop-blur border-b border-border">
        <div className="mx-auto max-w-6xl px-4 h-16 flex items-center justify-between gap-2 md:gap-4">
          <Logo />
          <nav className="hidden md:flex items-center gap-1" aria-label={t.nav.primary}>
            {tabs.map((tab) =>
              tab.soon ? (
                <span
                  key={tab.href}
                  className="min-h-11 inline-flex items-center gap-2 px-3 rounded-full text-sm text-muted"
                  title={t.home.comingSoon}
                >
                  <tab.icon className="size-4" aria-hidden /> {tab.label}
                </span>
              ) : (
                <Link
                  key={tab.href}
                  href={tab.href}
                  aria-current={active(tab.href) ? "page" : undefined}
                  className={cn(
                    "min-h-11 inline-flex items-center gap-2 px-3 rounded-full text-sm font-semibold",
                    active(tab.href) ? "bg-accent-soft text-accent-strong" : "text-fg/80 hover:bg-surface-2",
                  )}
                >
                  <tab.icon className="size-4" aria-hidden /> {tab.label}
                </Link>
              ),
            )}
          </nav>
          <UserMenu />
        </div>
      </header>

      <main className="flex-1 mx-auto w-full max-w-6xl px-4 py-6 pb-28 md:pb-10">{children}</main>

      <nav
        aria-label={t.nav.primary}
        className="md:hidden fixed bottom-0 inset-x-0 z-20 bg-surface border-t border-border pb-[env(safe-area-inset-bottom)]"
      >
        <ul className="grid grid-cols-5">
          {tabs.map((tab) => (
            <li key={tab.href}>
              {tab.soon ? (
                <span className="flex flex-col items-center gap-1 py-2 min-h-16 text-[11px] text-muted">
                  <tab.icon className="size-6" aria-hidden />
                  {tab.label}
                </span>
              ) : (
                <Link
                  href={tab.href}
                  aria-current={active(tab.href) ? "page" : undefined}
                  className={cn(
                    "flex flex-col items-center gap-1 py-2 min-h-16 text-[11px] font-semibold",
                    active(tab.href) ? "text-accent-strong" : "text-fg/80",
                  )}
                >
                  <tab.icon className={cn("size-6", active(tab.href) && "fill-accent-soft")} aria-hidden />
                  {tab.label}
                </Link>
              )}
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
}
