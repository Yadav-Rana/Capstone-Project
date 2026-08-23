"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ReactLenis } from "lenis/react";
import { ThemeProvider } from "next-themes";
import { useState } from "react";
import { ApiError } from "@/lib/api/client";

export function Providers({ children }: { children: React.ReactNode }) {
  // one client per browser tab; created lazily so SSR never shares state
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 10_000,
            // a 4xx is a real answer (404 = not yours, 401 = sign in) - don't hammer
            retry: (count, err) =>
              !(err instanceof ApiError && err.status < 500) && count < 2,
            refetchOnWindowFocus: true,
          },
        },
      }),
  );
  return (
    // light by default, the user's toggle persists in localStorage, and the
    // OS colour scheme is ignored on purpose (enableSystem=false)
    <ThemeProvider attribute="class" defaultTheme="light" enableSystem={false} storageKey="sehat-theme" disableTransitionOnChange={false}>
      {/* Lenis smooth scrolling on the document; touch scrolling stays native */}
      <ReactLenis root options={{ lerp: 0.11, wheelMultiplier: 1, smoothWheel: true }}>
        <QueryClientProvider client={client}>{children}</QueryClientProvider>
      </ReactLenis>
    </ThemeProvider>
  );
}
