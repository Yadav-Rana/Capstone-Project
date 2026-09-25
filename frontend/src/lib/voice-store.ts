import type { Locale } from "@/i18n/config";
import type { VoiceParse } from "@/lib/api/types";

/** The last thing Speak heard, kept outside React so it survives leaving
 * the screen (also mid-processing: the mutation's onSuccess writes here).
 * Module scope on purpose: one tab, one "last heard". */
export type Heard = { result: VoiceParse; language: Locale; dismissed: number[] };

let heard: Heard | null = null;
const listeners = new Set<() => void>();

export const voiceStore = {
  get: (): Heard | null => heard,
  set(next: Heard | null) {
    heard = next;
    listeners.forEach((notify) => notify());
  },
  subscribe(onChange: () => void) {
    listeners.add(onChange);
    return () => {
      listeners.delete(onChange);
    };
  },
};
