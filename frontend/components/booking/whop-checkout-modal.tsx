"use client";

import { useCallback, useEffect, useId, useState } from "react";
import { X } from "lucide-react";
import { WhopCheckout } from "@/components/booking/whop-checkout";
import { cn } from "@/lib/utils";
import { warmWhopCheckout } from "@/lib/whop-preload";

interface WhopCheckoutModalProps {
  title: string;
  returnUrl: string;
  plan?: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Set true from CTA hover/focus to mount checkout immediately. */
  preferMount?: boolean;
}

/**
 * Pre-mounts the Whop checkout (with real size, off-screen) so card iframes
 * and the checkout session warm up before the visitor opens the popup.
 * Stays mounted after close so reopen is instant.
 */
export function WhopCheckoutModal({
  title,
  returnUrl,
  plan,
  open,
  onOpenChange,
  preferMount = false,
}: WhopCheckoutModalProps) {
  const titleId = useId();
  const [mounted, setMounted] = useState(false);

  const ensureMounted = useCallback(() => {
    void warmWhopCheckout();
    setMounted(true);
  }, []);

  // Warm SDK immediately; mount the live checkout shortly after (or on idle).
  useEffect(() => {
    void warmWhopCheckout();

    let idleId: number | undefined;
    let timerId: ReturnType<typeof setTimeout> | undefined;

    const mount = () => setMounted(true);

    if (typeof window !== "undefined" && "requestIdleCallback" in window) {
      idleId = window.requestIdleCallback(mount, { timeout: 1200 });
    } else {
      timerId = setTimeout(mount, 600);
    }

    return () => {
      if (idleId != null && "cancelIdleCallback" in window) {
        window.cancelIdleCallback(idleId);
      }
      if (timerId != null) clearTimeout(timerId);
    };
  }, []);

  // Open or CTA intent → mount immediately (don't wait for idle).
  useEffect(() => {
    if (open || preferMount) ensureMounted();
  }, [open, preferMount, ensureMounted]);


  useEffect(() => {
    if (!open) return;

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onOpenChange(false);
    };

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKeyDown);

    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open, onOpenChange]);

  if (!mounted) {
    return null;
  }

  return (
    <div
      className={cn(
        "fixed",
        open
          ? "inset-0 z-[80] flex items-end sm:items-center justify-center p-0 sm:p-6"
          // Keep real width/height off-screen so Whop card iframes actually initialize.
          : "left-[-10000px] top-0 z-[-1] w-[min(100vw,32rem)] min-h-[640px] overflow-hidden opacity-0 pointer-events-none",
      )}
      aria-hidden={!open}
    >
      {open ? (
        <button
          type="button"
          className="absolute inset-0 bg-navy-900/70 backdrop-blur-sm"
          aria-label="Close checkout"
          onClick={() => onOpenChange(false)}
        />
      ) : null}

      <div
        role="dialog"
        aria-modal={open}
        aria-labelledby={titleId}
        className={cn(
          "relative z-10 w-full sm:max-w-lg bg-white dark:bg-navy-900 shadow-2xl border border-gray-100 dark:border-navy-700",
          open
            ? "max-h-[92vh] overflow-y-auto rounded-t-2xl sm:rounded-2xl"
            : "min-h-[640px] overflow-hidden rounded-2xl",
        )}
      >
        <div
          className={cn(
            "sticky top-0 z-10 relative flex items-center justify-center border-b border-gray-100 dark:border-navy-700 bg-white/95 dark:bg-navy-900/95 backdrop-blur px-12 py-4",
            !open && "invisible",
          )}
        >
          <p
            id={titleId}
            className="font-serif text-xl font-bold text-navy-800 dark:text-white text-center"
          >
            {title}
          </p>
          {open ? (
            <button
              type="button"
              onClick={() => onOpenChange(false)}
              className="absolute right-3 top-1/2 -translate-y-1/2 rounded-full p-2 text-gray-500 hover:bg-gray-100 dark:hover:bg-navy-800 hover:text-navy-800 dark:hover:text-white"
              aria-label="Close"
            >
              <X className="w-5 h-5" />
            </button>
          ) : null}
        </div>

        <div className="p-4 sm:p-5">
          <WhopCheckout plan={plan} returnUrl={returnUrl} className="min-h-[420px] w-full" />
        </div>
      </div>
    </div>
  );
}
