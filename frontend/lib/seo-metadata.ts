import { formatPrice } from "@/lib/utils";

/**
 * Normalize page titles from the API (often suffixed with "| KigaliRent")
 * so the layout template can append "| Kigali Rent" once.
 */
export function normalizeSeoTitle(title: string): string {
  return title
    .replace(/\s*\|\s*KigaliRent\s*$/i, "")
    .replace(/\s*\|\s*Kigali Rent\s*$/i, "")
    .trim();
}

/** Page-specific Open Graph block; pages without one would inherit only the root brand defaults. */
export function pageOpenGraph(opts: {
  title: string;
  description?: string;
  url?: string;
  image?: string | null;
  /** Extra listing photos — helps social previews and image discovery. */
  images?: Array<string | null | undefined>;
  imageAlt?: string;
}) {
  const urls = [
    opts.image,
    ...(opts.images || []),
  ]
    .map((u) => (typeof u === "string" ? u.trim() : ""))
    .filter(Boolean)
    .filter((url, index, arr) => arr.indexOf(url) === index)
    .slice(0, 6);

  return {
    title: opts.title,
    description: opts.description,
    url: opts.url,
    type: "website" as const,
    siteName: "Kigali Rent",
    locale: "en_RW",
    images: urls.length
      ? urls.map((url, i) => ({ url, alt: i === 0 ? opts.imageAlt || opts.title : opts.title }))
      : [{ url: "/logo.png", width: 512, height: 512, alt: "Kigali Rent logo" }],
  };
}

export function buildPropertyMetaDescription(property: {
  title: string;
  short_description?: string | null;
  meta_description?: string | null;
  neighborhood_name?: string | null;
  district_name?: string | null;
  price: number;
  currency?: string;
  price_period?: string | null;
  bedrooms?: number | null;
  bathrooms?: number | null;
  listing_type?: string;
  crm_availability_status?: string | null;
}): string {
  const availability = (property.crm_availability_status || "").toUpperCase();
  const availabilityBit =
    availability === "AVAILABLE"
      ? "Available"
      : availability === "RESERVED"
        ? "Reserved"
        : availability === "RENTED"
          ? "Rented"
          : availability === "SOLD"
            ? "Sold"
            : availability === "UNAVAILABLE"
              ? "Unavailable"
              : "";
  if (property.meta_description?.trim()) {
    const base = property.meta_description.trim();
    return availabilityBit && !base.toLowerCase().includes(availabilityBit.toLowerCase())
      ? `${base} Status: ${availabilityBit}.`
      : base;
  }
  if (property.short_description?.trim()) {
    const base = property.short_description.trim();
    return availabilityBit ? `${base} Status: ${availabilityBit}.` : base;
  }

  const location = property.neighborhood_name || property.district_name || "Kigali";
  const priceBit = formatPrice(
    property.price,
    property.currency || "USD",
    property.listing_type !== "sale" ? property.price_period : null,
  );
  const specs = [
    property.bedrooms != null ? `${property.bedrooms} bed` : null,
    property.bathrooms != null ? `${property.bathrooms} bath` : null,
  ]
    .filter(Boolean)
    .join(", ");

  return `${property.title} in ${location} — ${priceBit}${specs ? `. ${specs}` : ""}.${availabilityBit ? ` ${availabilityBit}.` : ""} Listed on Kigali Rent.`;
}

export function buildFaqPageJsonLd(faqs: { question: string; answer: string }[]) {
  if (!faqs.length) return null;
  return {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: faqs.map((faq) => ({
      "@type": "Question",
      name: faq.question,
      acceptedAnswer: {
        "@type": "Answer",
        text: faq.answer.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim(),
      },
    })),
  };
}
