import type { MetadataRoute } from "next";
import { en as strings } from "@/i18n/dictionaries/en";

// PWA manifest (installable on Android/desktop Chrome). English: the manifest
// is fetched once at install time, not per locale. Offline shell via a
// service worker is a later slice; the manifest is the day-one piece.
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: strings.appName,
    short_name: strings.appName,
    description: strings.tagline,
    start_url: "/",
    display: "standalone",
    background_color: "#fcfaf5",
    theme_color: "#6b8f5e",
    lang: "en",
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      {
        src: "/icons/icon-512-maskable.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}
