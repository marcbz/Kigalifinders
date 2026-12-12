import { Ban, Bookmark, CheckCircle2, KeyRound, Tag } from "lucide-react";

const STYLES: Record<
  string,
  { label: string; className: string; Icon: typeof CheckCircle2 }
> = {
  AVAILABLE: {
    label: "Available",
    className: "bg-emerald-600 text-white",
    Icon: CheckCircle2,
  },
  RESERVED: {
    label: "Reserved",
    className: "bg-sky-600 text-white",
    Icon: Bookmark,
  },
  RENTED: {
    label: "Rented",
    className: "bg-violet-600 text-white",
    Icon: KeyRound,
  },
  SOLD: {
    label: "Sold",
    className: "bg-indigo-700 text-white",
    Icon: Tag,
  },
  UNAVAILABLE: {
    label: "Unavailable",
    className: "bg-rose-700 text-white",
    Icon: Ban,
  },
};

const PUBLIC_STATUSES = new Set(["AVAILABLE", "RESERVED", "RENTED", "SOLD", "UNAVAILABLE"]);

export function publicAvailabilityStatus(property: {
  crm_availability_status?: string | null;
  crm_available?: boolean;
  is_available?: boolean;
  status?: string | null;
}): string {
  const raw = (property.crm_availability_status || "").toUpperCase();
  if (PUBLIC_STATUSES.has(raw)) return raw;
  if (property.crm_available) return "AVAILABLE";
  const listingStatus = (property.status || "").toLowerCase();
  if (listingStatus === "rented") return "RENTED";
  if (listingStatus === "sold") return "SOLD";
  if (property.is_available === false || (listingStatus && listingStatus !== "published")) {
    return "UNAVAILABLE";
  }
  return "AVAILABLE";
}

export function availabilityLabel(status: string): string {
  return STYLES[status]?.label || "Available";
}

export function CrmAvailabilityBadge({
  status,
  size = "sm",
}: {
  status?: string | null;
  size?: "sm" | "md";
}) {
  if (!status) return null;
  const style = STYLES[status];
  if (!style) return null;

  const { label, className, Icon } = style;
  const sizing =
    size === "md"
      ? "gap-1.5 rounded-full px-3 py-1 text-xs"
      : "gap-1 rounded-full px-2.5 py-0.5 text-xs";

  return (
    <span
      className={`inline-flex items-center font-bold uppercase tracking-wide shadow-sm ${sizing} ${className}`}
      aria-label={`Availability: ${label}`}
    >
      <Icon className="w-3.5 h-3.5" aria-hidden />
      {label}
    </span>
  );
}
