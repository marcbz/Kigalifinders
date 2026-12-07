import { preloadHints } from "@/lib/whop-preload";

/** Resource hints so the browser fetches Whop’s SDK before the checkout modal opens. */
export function WhopPreloadHints() {
  return (
    <>
      {preloadHints().map((hint) =>
        hint.as ? (
          <link key={`${hint.rel}-${hint.href}`} rel={hint.rel} href={hint.href} as={hint.as} />
        ) : (
          <link key={`${hint.rel}-${hint.href}`} rel={hint.rel} href={hint.href} crossOrigin="anonymous" />
        ),
      )}
    </>
  );
}
