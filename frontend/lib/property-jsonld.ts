import type { PropertyDetail } from "@/types";

const SITE = (process.env.NEXT_PUBLIC_SITE_URL || "https://kigalirent.com").replace(/\/+$/, "");

function absoluteAssetUrl(url?: string | null): string | null {
  if (!url || typeof url !== "string") return null;
  const trimmed = url.trim();
  if (!trimmed) return null;
  if (/^https?:\/\//i.test(trimmed)) return trimmed;
  if (trimmed.startsWith("//")) return `https:${trimmed}`;
  try {
    return new URL(trimmed.startsWith("/") ? trimmed : `/${trimmed}`, `${SITE}/`).toString();
  } catch {
    return null;
  }
}

function schemaAvailability(property: PropertyDetail): string {
  const status = (property.crm_availability_status || "").toUpperCase();
  if (status === "RESERVED") return "https://schema.org/LimitedAvailability";
  if (status === "RENTED" || status === "SOLD") return "https://schema.org/SoldOut";
  if (status === "UNAVAILABLE" || property.is_available === false) return "https://schema.org/OutOfStock";
  return "https://schema.org/InStock";
}

export function buildPropertyListingJsonLd(property: PropertyDetail, propertyUrl: string) {
  const price = property.usd_price ?? property.price;
  const addressParts: Record<string, string> = {
    "@type": "PostalAddress",
    addressCountry: "RW",
  };
  if (property.neighborhood_name) addressParts.addressLocality = property.neighborhood_name;
  if (property.district_name) addressParts.addressRegion = property.district_name;

  const fullDescRaw = [property.short_description, property.description]
    .filter((s) => s && s.trim().length > 0)
    .map((s) => s!.replace(/\s+/g, " ").trim())
    .join(" ");
  const fullDescription = fullDescRaw.slice(0, 5000);

  const listing: Record<string, unknown> = {
    "@context": "https://schema.org",
    // Product helps Google associate price + images with the result; RealEstateListing is the domain type.
    "@type": ["RealEstateListing", "Product"],
    "@id": `${propertyUrl}#listing`,
    url: propertyUrl,
    name: property.title,
    headline: property.title,
    description: fullDescription || property.title,
    keywords: [
      property.property_type_name,
      property.neighborhood_name,
      property.district_name,
      property.listing_type === "sale" ? "house for sale Kigali" : "apartment for rent Kigali",
      property.bedrooms != null ? `${property.bedrooms} bedroom` : null,
    ]
      .filter(Boolean) as string[],
    offers: {
      "@type": "Offer",
      price,
      priceCurrency: property.currency || "USD",
      availability: schemaAvailability(property),
      businessFunction:
        property.listing_type === "sale" ? "http://purl.org/goodrelations/v1#Sell" : "http://purl.org/goodrelations/v1#LeaseOut",
    },
  };

  const datePosted = property.published_at || property.created_at;
  if (datePosted) listing.datePosted = datePosted;
  const dateModified = latestIsoDate(property.updated_at, property.last_verified_at, datePosted);
  if (dateModified) listing.dateModified = dateModified;
  if (Object.keys(addressParts).length > 2) listing.address = addressParts;
  if (property.latitude != null && property.longitude != null) {
    listing.geo = {
      "@type": "GeoCoordinates",
      latitude: property.latitude,
      longitude: property.longitude,
    };
  }
  if (property.bedrooms != null) listing.numberOfRooms = property.bedrooms;
  if (property.bathrooms != null) listing.numberOfBathroomsTotal = property.bathrooms;
  if (property.is_furnished) {
    listing.furnished = true;
  }
  if (property.area_sqm) listing.floorSize = { "@type": "QuantitativeValue", value: property.area_sqm, unitCode: "MTK" };
  if (property.lot_size_sqm) listing.lotSize = { "@type": "QuantitativeValue", value: property.lot_size_sqm, unitCode: "MTK" };
  if (property.year_built) listing.yearBuilt = property.year_built;

  const propertyTypeMap: Record<string, string> = {
    apartment: "Apartment",
    house: "House",
    villa: "House",
    plot: "Land",
    land: "Land",
    office: "Office",
    commercial: "CommercialProperty",
    studio: "Apartment",
    penthouse: "Apartment",
  };
  let schemaPropertyType = "Accommodation";
  if (property.property_type_name) {
    const key = property.property_type_name.toLowerCase();
    for (const k in propertyTypeMap) {
      if (key.includes(k)) {
        schemaPropertyType = propertyTypeMap[k];
        break;
      }
    }
  }

  const place: Record<string, unknown> = {
    "@type": schemaPropertyType,
    name: property.title,
    address: Object.keys(addressParts).length > 2 ? addressParts : undefined,
  };
  if (property.property_type_name) place.description = `${property.property_type_name} in ${[property.neighborhood_name, property.district_name].filter(Boolean).join(", ") || "Kigali"}, Rwanda.`;
  if (property.bedrooms != null) (place as Record<string, unknown>).numberOfRooms = property.bedrooms;
  if (property.bathrooms != null) (place as Record<string, unknown>).numberOfBathroomsTotal = property.bathrooms;
  if (property.area_sqm) (place as Record<string, unknown>).floorSize = listing.floorSize;
  if (property.lot_size_sqm) (place as Record<string, unknown>).lotSize = listing.lotSize;
  if (property.year_built) (place as Record<string, unknown>).yearBuilt = property.year_built;
  if (property.has_title_deed != null) {
    (place as Record<string, unknown>).additionalProperty = [
      { "@type": "PropertyValue", name: "titleDeed", value: property.has_title_deed ? "Yes" : "No" },
    ];
  }
  listing.itemOffered = place;

  const listingTypeLabel =
    property.listing_type === "sale"
      ? "For Sale"
      : property.listing_type === "furnished"
        ? "Furnished Rental"
        : property.listing_type === "unfurnished"
          ? "Unfurnished Rental"
          : property.listing_type ?? "Rental";
  listing.disambiguatingDescription = `${listingTypeLabel} in ${[property.neighborhood_name, property.district_name].filter(Boolean).join(", ") || "Kigali"}, Rwanda. ${fullDescription.slice(0, 240)}`;

  const amenities: string[] = [];
  if (property.has_pool) amenities.push("Swimming pool");
  if (property.has_parking) amenities.push("Parking");
  if (property.has_garden) amenities.push("Garden");
  if (property.has_balcony) amenities.push("Balcony");
  if (property.pets_allowed) amenities.push("Pets allowed");
  if (property.has_kitchen) amenities.push("Kitchen");
  if (property.has_jacuzzi) amenities.push("Hot tub");
  if (property.amenities?.length) amenities.push(...property.amenities);
  if (amenities.length) {
    listing.amenityFeature = amenities.map((name) => ({ "@type": "LocationFeatureSpecification", name }));
  }

  const addProp: Record<string, unknown>[] = [];
  if (property.property_type_name) {
    addProp.push({ "@type": "PropertyValue", name: "propertyType", value: property.property_type_name });
  }
  if (property.listing_type) {
    addProp.push({ "@type": "PropertyValue", name: "listingType", value: property.listing_type });
  }
  if (property.has_title_deed != null) {
    addProp.push({ "@type": "PropertyValue", name: "titleDeedAvailable", value: property.has_title_deed });
  }
  if (property.published_at) {
    addProp.push({ "@type": "PropertyValue", name: "listingPublishedDate", value: property.published_at });
  }
  if (property.agent_name) {
    addProp.push({ "@type": "PropertyValue", name: "listingAgent", value: property.agent_name });
  }
  if (addProp.length) {
    listing.additionalProperty = addProp;
  }

  const galleryImages = (property.images || [])
    .filter((img) => img.url)
    .sort((a, b) => Number(b.is_primary) - Number(a.is_primary))
    .map((img) => {
      const url = absoluteAssetUrl(img.url);
      if (!url) return null;
      return {
        "@type": "ImageObject",
        url,
        caption: img.alt_text || property.title,
        contentUrl: url,
      };
    })
    .filter((img): img is { "@type": "ImageObject"; url: string; caption: string; contentUrl: string } =>
      Boolean(img),
    );
  if (galleryImages.length) {
    listing.image = galleryImages;
  } else {
    const primary = absoluteAssetUrl(property.primary_image);
    if (primary) {
      listing.image = [
        {
          "@type": "ImageObject",
          url: primary,
          contentUrl: primary,
          caption: property.primary_image_alt || property.title,
        },
      ];
    }
  }

  // Explicit photo array helps image-pack eligibility in listing SERPs.
  if (Array.isArray(listing.image) && (listing.image as unknown[]).length) {
    listing.photo = listing.image;
  }

  return listing;
}

function latestIsoDate(...values: (string | null | undefined)[]): string | undefined {
  let latest: { raw: string; time: number } | undefined;
  for (const raw of values) {
    if (!raw) continue;
    const time = new Date(raw).getTime();
    if (Number.isNaN(time)) continue;
    if (!latest || time > latest.time) latest = { raw, time };
  }
  return latest?.raw;
}

export function buildPropertyBreadcrumbJsonLd(property: PropertyDetail, propertyUrl: string, siteUrl: string) {
  const isSale = property.listing_type === "sale";
  const items = [
    { name: "Home", item: siteUrl },
    isSale
      ? { name: "Properties", item: `${siteUrl}/properties` }
      : { name: "Kigali rentals", item: `${siteUrl}/rentals` },
    { name: property.title, item: propertyUrl },
  ];
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: items.map((entry, index) => ({
      "@type": "ListItem",
      position: index + 1,
      name: entry.name,
      item: entry.item,
    })),
  };
}
