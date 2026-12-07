import { loadWhop, preloadHints, SDK_URL } from "@whop/elements";

/** Shared loader promise — Whop caches this; calling again is cheap. */
export function warmWhopCheckout() {
  return loadWhop();
}

export { preloadHints, SDK_URL };
