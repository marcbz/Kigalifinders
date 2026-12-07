"use client";

import { Checkout, CheckoutElement, WhopElements } from "@whop/elements-react";
import { WHOP_CHECKOUT_PLAN } from "@/lib/site-defaults";
import { warmWhopCheckout } from "@/lib/whop-preload";

interface WhopCheckoutProps {
  plan?: string;
  returnUrl?: string;
  className?: string;
}

/** Reuse one warmed SDK promise so opening the modal does not restart the script fetch. */
const whopElements = warmWhopCheckout();

function CheckoutLoadingFallback() {
  return (
    <div className="min-h-[280px] flex flex-col items-center justify-center gap-3 px-4 py-10 text-center">
      <div className="h-8 w-8 rounded-full border-2 border-gold-500 border-t-transparent animate-spin" />
      <p className="text-sm font-medium text-navy-800 dark:text-white">Loading secure card form…</p>
      <p className="text-xs text-gray-500 dark:text-gray-400 max-w-xs">
        This can take a few seconds on slower connections.
      </p>
    </div>
  );
}

export function WhopCheckout({
  plan = WHOP_CHECKOUT_PLAN,
  returnUrl,
  className = "min-h-[480px] w-full",
}: WhopCheckoutProps) {
  return (
    <div className={className}>
      <WhopElements elements={whopElements}>
        <Checkout
          plan={plan}
          {...(returnUrl ? { returnUrl } : {})}
          fallback={<CheckoutLoadingFallback />}
        >
          <CheckoutElement fallback={<CheckoutLoadingFallback />} />
        </Checkout>
      </WhopElements>
    </div>
  );
}
