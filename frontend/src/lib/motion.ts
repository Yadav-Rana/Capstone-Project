"use client";

import { useLayoutEffect, useRef } from "react";
import { animate, stagger } from "animejs";

function reducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Staggered fade-up of a container's children when it mounts (or when `key`
 * changes). Seasoning, not the meal: ~400 ms, respects reduced-motion, and
 * the layout never depends on it. Runs in a layout effect so the start
 * state is applied before the first paint (no flash).
 */
export function useReveal<T extends HTMLElement>(key: unknown = null) {
  const ref = useRef<T>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || reducedMotion()) return;
    const targets = Array.from(el.children) as HTMLElement[];
    if (targets.length === 0) return;
    const anim = animate(targets, {
      opacity: [0, 1],
      translateY: [10, 0],
      delay: stagger(45),
      duration: 420,
      ease: "outCubic",
    });
    return () => {
      anim.cancel();
      for (const t of targets) {
        t.style.opacity = "";
        t.style.transform = "";
      }
    };
  }, [key]);
  return ref;
}

/** Quick press feedback for tappable tiles/buttons (scale dip and back). */
export function pressFeedback(el: HTMLElement | null) {
  if (!el || reducedMotion()) return;
  animate(el, { scale: [1, 0.97, 1], duration: 220, ease: "outQuad" });
}
