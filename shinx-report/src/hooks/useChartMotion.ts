import { useSyncExternalStore } from "react";

const query = "(prefers-reduced-motion: reduce)";

function subscribe(notify: () => void) {
  const media = window.matchMedia?.(query);
  media?.addEventListener?.("change", notify);
  return () => media?.removeEventListener?.("change", notify);
}

const prefersReducedMotion = () => window.matchMedia?.(query).matches ?? false;

// Explicitly restore the ECharts defaults when the preference changes. ECharts
// merges successive options, and tooltip movement has its own duration in seconds.
const standard = { animation: true, transitionDuration: 0.4 };
const reduced = { animation: false, transitionDuration: 0 };

export function useChartMotion() {
  return useSyncExternalStore(subscribe, prefersReducedMotion) ? reduced : standard;
}
