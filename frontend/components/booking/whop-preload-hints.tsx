import { allWhopPreloadHints } from "@/lib/whop-preload";

/** Resource hints so Whop SDK + card iframes start fetching before the modal opens. */
export function WhopPreloadHints() {
  return (
    <>
      {allWhopPreloadHints().map((hint) =>
        "as" in hint && hint.as ? (
          <link key={`${hint.rel}-${hint.href}`} rel={hint.rel} href={hint.href} as={hint.as} />
        ) : (
          <link key={`${hint.rel}-${hint.href}`} rel={hint.rel} href={hint.href} crossOrigin="anonymous" />
        ),
      )}
    </>
  );
}
