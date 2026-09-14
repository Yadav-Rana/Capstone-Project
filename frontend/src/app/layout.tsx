import type { Metadata, Viewport } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "lenis/dist/lenis.css";
import "./globals.css";
import { Providers } from "./providers";
import { I18nProvider } from "@/i18n/client";
import { dictionaries } from "@/i18n/dictionaries";
import { getLocale, resolveLocale } from "@/i18n/server";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export async function generateMetadata(): Promise<Metadata> {
  const t = dictionaries[await getLocale()];
  return {
    title: { default: t.appName, template: `%s · ${t.appName}` },
    description: t.tagline,
    applicationName: t.appName,
    manifest: "/manifest.webmanifest",
    appleWebApp: { capable: true, statusBarStyle: "default", title: t.appName },
    icons: {
      icon: [{ url: "/icon.svg", type: "image/svg+xml" }, { url: "/favicon.ico", sizes: "48x48" }],
      apple: "/apple-touch-icon.png",
    },
  };
}

export const viewport: Viewport = {
  themeColor: "#4f7a45", // swapped by the theme toggle when dark is chosen
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  // resolved per request (cookie, else Accept-Language) so the first paint
  // is already in the user's language
  const { locale, fromCookie } = await resolveLocale();
  return (
    // suppressHydrationWarning: next-themes sets the theme class on <html>
    // before React hydrates (from localStorage)
    <html
      lang={locale}
      suppressHydrationWarning
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <I18nProvider locale={locale} fromCookie={fromCookie}>
          <Providers>{children}</Providers>
        </I18nProvider>
      </body>
    </html>
  );
}
