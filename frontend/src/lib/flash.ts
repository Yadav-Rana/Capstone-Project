"use client";

import { useEffect, useState } from "react";

/**
 * A one-screen notice carried across a client-side navigation ("Report
 * deleted." after leaving the deleted report for the list). Lives outside
 * React like lib/voice-store. The screen that shows it copies it into its
 * own state and clears the store, so it is seen once and never comes back
 * on a later visit (StrictMode's second effect pass keeps the state).
 */
let message: string | null = null;

export function setFlash(text: string | null) {
  message = text;
}

export function useFlash(): string | null {
  const [text] = useState(() => message);
  useEffect(() => {
    message = null;
  }, []);
  return text;
}
