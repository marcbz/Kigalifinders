import {
  SITE_DIFFERENTIATORS,
  SITE_DIFFERENTIATORS_SUMMARY,
  SITE_GEO,
  SITE_PHONE,
  SITE_PLUS_CODE,
  SITE_SOCIAL,
  SITE_STREET_ADDRESS,
} from "@/lib/site-defaults";

const siteUrl = (process.env.NEXT_PUBLIC_SITE_URL || "https://kigalirent.com").replace(/\/+$/, "");

const brandAlternateNames = ["KigaliRent", "kigalirent.com"] as const;

const graph = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": ["Organization", "RealEstateAgent", "LocalBusiness"],
      "@id": `${siteUrl}/#organization`,
      name: "Kigali Rent",
      alternateName: [...brandAlternateNames],
      url: siteUrl,
      logo: {
        "@type": "ImageObject",
        url: `${siteUrl}/logo.png`,
        width: 512,
        height: 512,
      },
      image: [`${siteUrl}/logo.png`, `${siteUrl}/icon-192.png`],
      description:
        "Kigali rental and property marketplace — housing costs, neighbourhood guides, and current listings for rent and sale.",
      slogan: "Kigali rentals you can trust to still be available.",
      disambiguatingDescription: SITE_DIFFERENTIATORS_SUMMARY,
      knowsAbout: [
        "Kigali rentals",
        "Verified rental listings",
        "Rental availability status (available, rented, reserved)",
        "Kigali neighbourhood guides",
        "Kigali asking rents",
        "Furnished homes in Kigali",
        "Properties for sale in Kigali",
      ],
      makesOffer: SITE_DIFFERENTIATORS.map((d) => ({
        "@type": "Offer",
        name: d.title,
        description: d.desc,
      })),
      telephone: SITE_PHONE,
      address: {
        "@type": "PostalAddress",
        addressLocality: "Kigali",
        addressCountry: "RW",
        streetAddress: SITE_STREET_ADDRESS,
      },
      geo: {
        "@type": "GeoCoordinates",
        latitude: SITE_GEO.latitude,
        longitude: SITE_GEO.longitude,
      },
      hasMap: `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(SITE_PLUS_CODE)}`,
      openingHoursSpecification: [
        {
          "@type": "OpeningHoursSpecification",
          dayOfWeek: ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
          opens: "09:00",
          closes: "17:00",
        },
      ],
      contactPoint: [
        {
          "@type": "ContactPoint",
          telephone: SITE_PHONE,
          contactType: "customer service",
          areaServed: "RW",
          url: `${siteUrl}/contact`,
        },
      ],
      areaServed: [
        { "@type": "City", name: "Kigali" },
        { "@type": "Country", name: "Rwanda" },
      ],
      sameAs: Object.values(SITE_SOCIAL),
    },
    {
      "@type": "WebSite",
      "@id": `${siteUrl}/#website`,
      url: siteUrl,
      name: "Kigali Rent",
      alternateName: [...brandAlternateNames],
      description:
        "Kigali's rental and property marketplace with listings reviewed before publication, Available/Rented/Reserved statuses, and neighbourhood guides.",
      publisher: { "@id": `${siteUrl}/#organization` },
      inLanguage: "en-RW",
    },
  ],
};

const homeWebPage = {
  "@context": "https://schema.org",
  "@type": "WebPage",
  "@id": `${siteUrl}/#webpage`,
  url: siteUrl,
  name: "Kigali Rent — Houses for Rent & Sale in Kigali",
  description:
    "Verified houses for rent and sale in Kigali. Listings are reviewed before publication, with clear Available, Rented and Reserved statuses and neighbourhood guides.",
  isPartOf: { "@id": `${siteUrl}/#website` },
  about: { "@id": `${siteUrl}/#organization` },
  publisher: { "@id": `${siteUrl}/#organization` },
  inLanguage: "en-RW",
};

export function OrganizationJsonLd() {
  return (
    <script
      type="application/ld+json"
      dangerouslySetInnerHTML={{ __html: JSON.stringify(graph) }}
    />
  );
}

/** Homepage-only: the root layout renders on every route, so this must not live in `graph`. */
export function HomeWebPageJsonLd() {
  return (
    <script
      type="application/ld+json"
      dangerouslySetInnerHTML={{ __html: JSON.stringify(homeWebPage) }}
    />
  );
}
