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

export function WhopCheckout({
  plan = WHOP_CHECKOUT_PLAN,
  returnUrl,
  className = "min-h-[480px] w-full",
}: WhopCheckoutProps) {
  return (
    <div className={className}>
      <WhopElements elements={whopElements}>
        <Checkout plan={plan} {...(returnUrl ? { returnUrl } : {})}>
          <CheckoutElement />
        </Checkout>
      </WhopElements>
    </div>
  );
}
