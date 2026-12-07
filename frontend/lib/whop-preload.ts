import { loadWhop, preloadHints, SDK_URL } from "@whop/elements";

/** Shared loader promise — Whop caches this; calling again is cheap. */
export function warmWhopCheckout() {
  return loadWhop();
}

/**
 * Extra origins Whop card fields commonly hit (Stripe-backed iframes).
 * Safe no-ops if unused; speeds card UI when they are needed.
 */
export const WHOP_PAYMENT_PRECONNECTS = [
  "https://cdn.whop.com",
  "https://js.stripe.com",
  "https://api.stripe.com",
  "https://m.stripe.network",
  "https://hooks.stripe.com",
] as const;

export function allWhopPreloadHints() {
  const sdkHints = preloadHints();
  const seen = new Set(sdkHints.map((h) => `${h.rel}:${h.href}`));
  const extras = WHOP_PAYMENT_PRECONNECTS.filter((href) => !seen.has(`preconnect:${href}`)).map(
    (href) => ({ rel: "preconnect" as const, href }),
  );
  return [...sdkHints, ...extras];
}

export { preloadHints, SDK_URL };
