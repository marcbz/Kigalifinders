"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Image from "next/image";
import { usePathname } from "next/navigation";
import { ChevronRight, Minimize2, X } from "lucide-react";
import { WhatsAppIcon } from "@/components/icons/whatsapp-icon";

const SESSION_DISMISS_KEY = "kr_featured_property_ad_dismissed";
/** Delay so the hero can paint first; applies on homepage and browse pages. */
const APPEAR_DELAY_MS = 8_000;
/** How long each promo stays visible before rotating. */
const OFFER_ROTATE_MS = 9_000;

type FeaturedOffer = {
  id: string;
  shortLabel: string;
  title: string;
  image: string;
  imageWidth: number;
  imageHeight: number;
  cta: string;
  whatsappMessage: string;
  /** Optional listing page — image click prefers WhatsApp; used in the message. */
  listingUrl?: string;
};

const FEATURED_OFFERS: FeaturedOffer[] = [
  {
    id: "kibagabaga-2bed",
    shortLabel: "Kibagabaga · 2 Bed",
    title: "2 Bedroom Furnished House Share in Kibagabaga",
    image:
      "https://res.cloudinary.com/opgcvbbk/image/upload/f_auto,q_auto:eco,c_limit,w_600/460ce97e-5a6e-4a9f-bedd-6a3c6680a899_1.png",
    imageWidth: 600,
    imageHeight: 750,
    cta: "Ask About This Rental",
    listingUrl:
      "https://kigalirent.com/properties/fully-furnished-5-bedroom-house-for-rent-in-kibagabaga-kigali",
    whatsappMessage:
      "Hello, I saw your featured offer for a 2-bedroom fully furnished portion of the house for rent in Kibagabaga at $800/month. I am interested. Could you please share availability, viewing times, and more details?\n\nListing: https://kigalirent.com/properties/fully-furnished-5-bedroom-house-for-rent-in-kibagabaga-kigali",
  },
  {
    id: "dubai-lilac",
    shortLabel: "Dubai · Lilac",
    title: "Lilac at DAMAC Hills, Dubai",
    image:
      "https://res.cloudinary.com/opgcvbbk/image/upload/f_auto,q_auto:eco,c_limit,w_600/Dubai_Apartment.png",
    imageWidth: 600,
    imageHeight: 900,
    cta: "Own Yours Today!!",
    whatsappMessage:
      "Hello, I saw your featured Dubai property advertisement for Lilac at DAMAC Hills. I am interested in learning more. Could you please share the current prices, available units, payment plans, and more details?",
  },
];

/** Digits-only site WhatsApp; falls back to the configured public number. */
function resolveWhatsApp(value?: string) {
  const digits = (value || "").replace(/\D/g, "");
  return digits || process.env.NEXT_PUBLIC_WHATSAPP_NUMBER || "250784806641";
}

/**
 * Show on the homepage and pages whose primary purpose is browsing properties.
 * Hide on About, Contact, Blog, Research, Admin, legal, booking, etc.
 */
export function isPropertyBrowsePath(pathname: string | null): boolean {
  if (!pathname) return false;
  if (pathname === "/") return true;
  if (pathname === "/properties" || pathname.startsWith("/properties/")) return true;
  if (pathname === "/rentals" || pathname.startsWith("/rentals/")) return true;
  if (pathname === "/area" || pathname.startsWith("/area/")) return true;
  return false;
}

function readDismissed(): boolean {
  try {
    return sessionStorage.getItem(SESSION_DISMISS_KEY) === "1";
  } catch {
    return false;
  }
}

function writeDismissed() {
  try {
    sessionStorage.setItem(SESSION_DISMISS_KEY, "1");
  } catch {
    /* private mode / quota */
  }
}

function clearDismissed() {
  try {
    sessionStorage.removeItem(SESSION_DISMISS_KEY);
  } catch {
    /* ignore */
  }
}

type AdMode = "full" | "minimized" | "launcher";

export function FeaturedPropertyAd({ whatsapp }: { whatsapp?: string }) {
  const pathname = usePathname();
  const allowed = isPropertyBrowsePath(pathname);
  const [mode, setMode] = useState<AdMode>("full");
  const [ready, setReady] = useState(false);
  const [entered, setEntered] = useState(false);
  /** Bounce only after settle — avoids a frantic restart on minimize/close. */
  const [bounce, setBounce] = useState(false);
  const [offerIndex, setOfferIndex] = useState(0);
  const [offerFade, setOfferFade] = useState(true);
  const timers = useRef<number[]>([]);
  const appearedOnce = useRef(false);

  const phone = resolveWhatsApp(whatsapp);
  const offer = FEATURED_OFFERS[offerIndex] ?? FEATURED_OFFERS[0];
  const href = useMemo(
    () => `https://wa.me/${phone}?text=${encodeURIComponent(offer.whatsappMessage)}`,
    [phone, offer.whatsappMessage],
  );

  const clearTimers = useCallback(() => {
    timers.current.forEach((id) => window.clearTimeout(id));
    timers.current = [];
  }, []);

  const startBounceAfterSettle = useCallback(() => {
    const t = window.setTimeout(() => setBounce(true), 900);
    timers.current.push(t);
  }, []);

  const settleInto = useCallback(
    (next: AdMode) => {
      clearTimers();
      setBounce(false);
      setEntered(false);
      const t1 = window.setTimeout(() => {
        setMode(next);
        const t2 = window.setTimeout(() => {
          setEntered(true);
          startBounceAfterSettle();
        }, 50);
        timers.current.push(t2);
      }, 220);
      timers.current.push(t1);
    },
    [clearTimers, startBounceAfterSettle],
  );

  useEffect(() => {
    if (!allowed) {
      setReady(false);
      setEntered(false);
      setBounce(false);
      clearTimers();
      return;
    }

    const dismissed = readDismissed();
    const initialMode: AdMode = dismissed ? "launcher" : "full";

    // Already shown once this session — restore immediately when returning to property pages.
    if (appearedOnce.current) {
      setMode(initialMode);
      setReady(true);
      setBounce(false);
      const t1 = window.setTimeout(() => setEntered(true), 40);
      timers.current.push(t1);
      startBounceAfterSettle();
      return () => clearTimers();
    }

    // First visit: wait before the flyer appears.
    setReady(false);
    setEntered(false);
    setBounce(false);
    const delay = window.setTimeout(() => {
      appearedOnce.current = true;
      setMode(initialMode);
      setReady(true);
      const t1 = window.setTimeout(() => setEntered(true), 40);
      timers.current.push(t1);
      startBounceAfterSettle();
    }, APPEAR_DELAY_MS);
    timers.current.push(delay);

    return () => clearTimers();
  }, [allowed, clearTimers, startBounceAfterSettle]);

  // Rotate featured offers while the full card is open.
  useEffect(() => {
    if (!ready || mode !== "full" || FEATURED_OFFERS.length < 2) return;

    const id = window.setInterval(() => {
      setOfferFade(false);
      window.setTimeout(() => {
        setOfferIndex((i) => (i + 1) % FEATURED_OFFERS.length);
        setOfferFade(true);
      }, 280);
    }, OFFER_ROTATE_MS);

    return () => window.clearInterval(id);
  }, [ready, mode]);

  const minimize = useCallback(() => {
    settleInto("minimized");
  }, [settleInto]);

  const expand = useCallback(() => {
    clearDismissed();
    settleInto("full");
  }, [settleInto]);

  const dismiss = useCallback(() => {
    writeDismissed();
    settleInto("launcher");
  }, [settleInto]);

  const goToOffer = useCallback((index: number) => {
    if (index === offerIndex) return;
    setOfferFade(false);
    window.setTimeout(() => {
      setOfferIndex(index);
      setOfferFade(true);
    }, 200);
  }, [offerIndex]);

  if (!allowed || !ready) return null;

  const bounceCls = bounce
    ? mode === "full"
      ? "featured-ad-bounce"
      : "featured-ad-bounce-tab"
    : "";

  if (mode === "launcher") {
    return (
      <button
        type="button"
        onClick={expand}
        aria-label="Reopen featured property advertisement"
        className={`fixed z-[55] right-3 bottom-[11.5rem] sm:bottom-auto sm:top-1/2 sm:-translate-y-1/2
          ${bounceCls}
          inline-flex items-center gap-1.5 rounded-l-xl rounded-r-md
          bg-navy-800 text-white shadow-lg shadow-navy-800/25
          border border-gold-500/40 pl-2.5 pr-3 py-2.5
          hover:bg-navy-700 hover:border-gold-500/70 transition-opacity duration-300 cursor-pointer
          ${entered ? "opacity-100" : "opacity-0"}`}
      >
        <ChevronRight className="w-3.5 h-3.5 rotate-180 text-gold-400" />
        <span className="text-[10px] font-semibold tracking-[0.14em] uppercase text-gold-400">
          Featured
        </span>
      </button>
    );
  }

  if (mode === "minimized") {
    return (
      <button
        type="button"
        onClick={expand}
        aria-label="Expand featured property advertisement"
        className={`fixed z-[55] right-0 bottom-[11.5rem] sm:bottom-auto sm:top-1/2 sm:-translate-y-1/2
          ${bounceCls}
          flex flex-col items-center gap-2 rounded-l-xl
          bg-white dark:bg-card border border-r-0 border-gray-200 dark:border-border
          shadow-xl shadow-navy-800/15 px-2.5 py-3
          hover:bg-cream dark:hover:bg-navy-800/40 transition-opacity duration-300 cursor-pointer
          ${entered ? "opacity-100" : "opacity-0"}`}
      >
        <span className="text-[10px] font-bold tracking-[0.18em] uppercase text-navy-800 dark:text-gold-400 [writing-mode:vertical-rl] rotate-180">
          {offer.shortLabel}
        </span>
        <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-[#25D366] text-white">
          <WhatsAppIcon className="w-4 h-4" />
        </span>
      </button>
    );
  }

  return (
    <aside
      aria-label="Featured property advertisement"
      className={`fixed z-[55]
        right-3 left-auto
        bottom-[11.5rem] sm:bottom-auto sm:top-1/2 sm:-translate-y-1/2
        w-[min(240px,calc(100vw-1.5rem))] sm:w-[300px]
        transition-opacity duration-300 ease-out
        ${entered ? "opacity-100" : "opacity-0"}`}
    >
      <div className={bounceCls}>
        <div className="relative overflow-hidden rounded-2xl bg-white dark:bg-card border border-gray-200/90 dark:border-border shadow-[0_12px_40px_-8px_rgba(10,30,63,0.28)] flex flex-col">
          <div className="flex items-center justify-between gap-2 px-3 pt-2.5 pb-2 shrink-0">
            <span className="text-[10px] font-bold tracking-[0.16em] uppercase text-gold-600">
              Featured Property
            </span>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={minimize}
                aria-label="Minimize advertisement"
                className="inline-flex h-8 w-8 items-center justify-center rounded-full
                  text-gray-500 hover:text-navy-800 hover:bg-gray-100
                  dark:hover:text-white dark:hover:bg-white/10
                  transition-colors cursor-pointer"
              >
                <Minimize2 className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={dismiss}
                aria-label="Close advertisement"
                className="inline-flex h-8 w-8 items-center justify-center rounded-full
                  text-gray-500 hover:text-navy-800 hover:bg-gray-100
                  dark:hover:text-white dark:hover:bg-white/10
                  transition-colors cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div
            className={`transition-opacity duration-300 ${offerFade ? "opacity-100" : "opacity-0"}`}
          >
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="group block relative mx-3 overflow-hidden rounded-xl cursor-pointer"
              aria-label={`${offer.title} — open WhatsApp enquiry`}
            >
              <Image
                src={offer.image}
                alt={offer.title}
                width={offer.imageWidth}
                height={offer.imageHeight}
                sizes="(max-width: 640px) 240px, 300px"
                className="w-full h-auto block transition-transform duration-500 group-hover:scale-[1.015]"
                priority={false}
                loading="lazy"
                fetchPriority="low"
              />
            </a>

            <div className="px-3 pt-2.5 pb-3">
              <a
                href={href}
                target="_blank"
                rel="noopener noreferrer"
                className="group flex w-full items-center justify-center gap-2 rounded-xl
                  bg-[#25D366] hover:bg-[#1ebe57] active:bg-[#1aa850]
                  text-white text-[12px] sm:text-[13px] font-bold tracking-wide
                  px-3 py-3 shadow-md shadow-[#25D366]/25
                  transition-all duration-200 cursor-pointer
                  hover:-translate-y-0.5 hover:shadow-lg hover:shadow-[#25D366]/35"
              >
                <WhatsAppIcon className="w-[18px] h-[18px] shrink-0" />
                <span>{offer.cta}</span>
              </a>

              {FEATURED_OFFERS.length > 1 ? (
                <div className="mt-2.5 flex items-center justify-center gap-1.5" role="tablist" aria-label="Featured offers">
                  {FEATURED_OFFERS.map((item, index) => (
                    <button
                      key={item.id}
                      type="button"
                      role="tab"
                      aria-selected={index === offerIndex}
                      aria-label={item.shortLabel}
                      onClick={() => goToOffer(index)}
                      className={`h-1.5 rounded-full transition-all cursor-pointer ${
                        index === offerIndex
                          ? "w-5 bg-gold-500"
                          : "w-1.5 bg-gray-300 hover:bg-gray-400 dark:bg-white/25"
                      }`}
                    />
                  ))}
                </div>
              ) : null}
            </div>
          </div>
        </div>
      </div>
    </aside>
  );
}
