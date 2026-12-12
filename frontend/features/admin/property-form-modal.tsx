"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { BlogRichTextEditor } from "@/components/admin/blog-rich-text-editor";
import { ImageUrlOrUpload } from "@/components/admin/image-url-or-upload";
import { FeaturedImageSeoPanel } from "@/components/admin/featured-image-seo-panel";
import type { AdminPropertyDetail, PropertyListItem } from "@/types";
import {
  locationService,
  propertyService,
  type PropertyCreatePayload,
  type PropertyUpdatePayload,
} from "@/services/api";
import { getApiErrorMessage } from "@/lib/utils";
import {
  clearAdminDraft,
  formatDraftSavedAt,
  loadAdminDraft,
  saveAdminDraft,
} from "@/lib/admin-drafts";
import { AiWriterPanel } from "@/features/admin/ai-writer-panel";

interface PropertyFormModalProps {
  property?: PropertyListItem | null;
  open: boolean;
  onClose: () => void;
}

type ImageRow = { url: string; is_primary: boolean; alt_text?: string };

function propertyDraftKey(propertyId?: string | null) {
  return propertyId ? `property:${propertyId}` : "property:new";
}

const defaultForm = {
  title: "",
  slug: "",
  description: "",
  short_description: "",
  meta_title: "",
  meta_description: "",
  listing_type: "rent",
  status: "draft",
  price: "",
  previous_price: "",
  price_period: "month",
  currency: "USD",
  bedrooms: "",
  bathrooms: "",
  area_sqm: "",
  lot_size_sqm: "",
  year_built: "",
  listing_code: "",
  district_id: "",
  neighborhood_id: "",
  realtor_name: "",
  whatsapp: "",
  /** Empty = hide public badge; otherwise AVAILABLE | RESERVED | RENTED | SOLD | UNAVAILABLE */
  public_availability: "",
  is_furnished_yn: "",
  has_balcony: "",
  has_kitchen: "",
  has_pool: "",
  has_parking: "",
  has_jacuzzi: "",
  has_garden: "",
  pets_allowed: "",
  show_features_table: true,
  is_featured: false,
  has_title_deed: false,
  badge_label: "",
  property_type_ids: [] as string[],
  address: "",
  crm_notes: "",
  list_as_new: false,
};

type PropertyDraftData = {
  form: typeof defaultForm;
  imageRows: ImageRow[];
};

function boolToYesNo(value?: boolean): string {
  if (value === true) return "yes";
  if (value === false) return "no";
  return "";
}

function yesNoToBool(value: string): boolean | undefined {
  if (value === "yes") return true;
  if (value === "no") return false;
  return undefined;
}

function YesNoField({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <div>
      <label className="text-xs font-semibold text-gray-500">{label}</label>
      <select className="lux-input mt-1" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">—</option>
        <option value="yes">Yes</option>
        <option value="no">No</option>
      </select>
    </div>
  );
}

function formFromProperty(
  property: PropertyListItem,
  detail?: AdminPropertyDetail | null,
): { form: typeof defaultForm; imageRows: ImageRow[] } {
  return {
    form: {
      title: property.title,
      slug: property.slug || "",
      description: detail?.description || "",
      short_description: property.short_description || "",
      meta_title: detail?.meta_title || "",
      meta_description: detail?.meta_description || "",
      listing_type: property.listing_type,
      status: property.status,
      price: String(property.price),
      previous_price:
        detail?.previous_price != null
          ? String(detail.previous_price)
          : property.previous_price != null
            ? String(property.previous_price)
            : "",
      price_period: property.price_period || "month",
      currency: property.currency || "USD",
      bedrooms: property.bedrooms != null ? String(property.bedrooms) : "",
      bathrooms: property.bathrooms != null ? String(property.bathrooms) : "",
      area_sqm: property.area_sqm != null ? String(property.area_sqm) : "",
      lot_size_sqm: property.lot_size_sqm != null ? String(property.lot_size_sqm) : "",
      year_built: detail?.year_built != null ? String(detail.year_built) : "",
      listing_code: detail?.listing_code || "",
      district_id: String(detail?.district_id || property.district_id || ""),
      neighborhood_id: String(detail?.neighborhood_id || property.neighborhood_id || ""),
      property_type_ids:
        detail?.property_type_ids?.length
          ? detail.property_type_ids
          : property.property_type_ids?.length
            ? property.property_type_ids
            : [],
      realtor_name: detail?.realtor_name || property.realtor_name || "",
      whatsapp: detail?.whatsapp || property.whatsapp || "",
      public_availability: (() => {
        const publicStatuses = ["AVAILABLE", "RESERVED", "RENTED", "SOLD", "UNAVAILABLE"];
        if (detail?.show_availability_badge && detail.availability_status && publicStatuses.includes(detail.availability_status)) {
          return detail.availability_status;
        }
        if (property.crm_availability_status && publicStatuses.includes(property.crm_availability_status)) {
          return property.crm_availability_status;
        }
        return "";
      })(),
      is_furnished_yn: boolToYesNo(property.is_furnished),
      has_balcony: boolToYesNo(detail?.has_balcony ?? property.has_balcony),
      has_kitchen: boolToYesNo(detail?.has_kitchen ?? property.has_kitchen),
      has_pool: boolToYesNo(detail?.has_pool ?? property.has_pool),
      has_parking: boolToYesNo(detail?.has_parking ?? property.has_parking),
      has_jacuzzi: boolToYesNo(detail?.has_jacuzzi ?? property.has_jacuzzi),
      has_garden: boolToYesNo(detail?.has_garden ?? property.has_garden),
      pets_allowed: boolToYesNo(detail?.pets_allowed ?? property.pets_allowed),
      show_features_table: (detail?.show_features_table ?? property.show_features_table) !== false,
      is_featured: property.is_featured,
      has_title_deed: property.has_title_deed,
      badge_label: property.badge_label || "",
      address: detail?.address || "",
      crm_notes: detail?.crm_notes || "",
      list_as_new: false,
    },
    imageRows: detail?.images?.length
      ? detail.images.map((img) => ({
          url: img.url,
          is_primary: img.is_primary,
          alt_text: img.alt_text || "",
        }))
      : [
          {
            url: property.primary_image || "",
            is_primary: true,
            alt_text: property.primary_image_alt || "",
          },
        ],
  };
}

function propertyDraftHasMeaningfulContent(data: PropertyDraftData): boolean {
  const { form, imageRows } = data;
  if (imageRows?.some((row) => row.url?.trim())) return true;
  const meaningful = [
    form.title,
    form.slug,
    form.description,
    form.short_description,
    form.meta_title,
    form.meta_description,
    form.price,
    form.bedrooms,
    form.bathrooms,
    form.district_id,
    form.neighborhood_id,
    form.realtor_name,
    form.whatsapp,
    form.public_availability,
    form.badge_label,
    form.address,
    form.crm_notes,
  ];
  if (
    meaningful.some((v) => {
      if (v == null) return false;
      const t = String(v).trim();
      return t.length > 0 && t !== "<p></p>";
    })
  ) {
    return true;
  }
  if (form.property_type_ids?.length) return true;
  return false;
}

export function PropertyFormModal({ property, open, onClose }: PropertyFormModalProps) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState(defaultForm);
  const [imageRows, setImageRows] = useState<ImageRow[]>([{ url: "", is_primary: true, alt_text: "" }]);
  const [error, setError] = useState("");
  const [draftNotice, setDraftNotice] = useState<string | null>(null);
  const [pendingLocalDraft, setPendingLocalDraft] = useState<PropertyDraftData | null>(null);
  const skipNextDraftSave = useRef(false);
  const detailHydrated = useRef(false);
  const hydratedPropertyId = useRef<string | null>(null);
  const draftKey = propertyDraftKey(property?.id);

  const { data: districts = [] } = useQuery({
    queryKey: ["districts"],
    queryFn: locationService.districts,
    enabled: open,
    staleTime: 0,
  });

  const { data: neighborhoods = [] } = useQuery({
    queryKey: ["neighborhoods"],
    queryFn: locationService.neighborhoods,
    enabled: open,
    staleTime: 0,
  });

  const { data: propertyTypes = [] } = useQuery({
    queryKey: ["property-types"],
    queryFn: locationService.propertyTypes,
    enabled: open,
    staleTime: 0,
  });

  const {
    data: propertyDetail,
    isError: propertyDetailError,
  } = useQuery({
    queryKey: ["admin-property-detail", property?.id],
    queryFn: () => propertyService.getAdminById(property!.id),
    enabled: open && !!property?.id,
    staleTime: 0,
    retry: 1,
  });

  useEffect(() => {
    if (!open) {
      detailHydrated.current = false;
      hydratedPropertyId.current = null;
      return;
    }
    skipNextDraftSave.current = true;
    setDraftNotice(null);
    setPendingLocalDraft(null);
    setError("");

    const applyLocalDraft = (draft: PropertyDraftData, savedAt: string) => {
      setForm({ ...defaultForm, ...draft.form });
      setImageRows(
        draft.imageRows?.length
          ? draft.imageRows.map((row) => ({
              url: row.url,
              is_primary: row.is_primary,
              alt_text: row.alt_text || "",
            }))
          : [{ url: "", is_primary: true, alt_text: "" }],
      );
      detailHydrated.current = true;
      hydratedPropertyId.current = null;
      setDraftNotice(`Unsaved draft restored (saved ${formatDraftSavedAt(savedAt)}).`);
    };

    if (!property) {
      if (detailHydrated.current && hydratedPropertyId.current === null) return;
      detailHydrated.current = true;
      hydratedPropertyId.current = null;
      const draft = loadAdminDraft<PropertyDraftData>(draftKey);
      if (draft && propertyDraftHasMeaningfulContent(draft.data)) {
        applyLocalDraft(draft.data, draft.savedAt);
      } else {
        setForm(defaultForm);
        setImageRows([{ url: "", is_primary: true, alt_text: "" }]);
      }
      return;
    }

    if (hydratedPropertyId.current !== property.id) {
      detailHydrated.current = false;
    }

    // Wait for admin detail (includes drafts). Do not use the public slug API.
    if (propertyDetail === undefined && !propertyDetailError) {
      return;
    }

    // Avoid overwriting in-progress edits when the query refetches.
    if (detailHydrated.current && hydratedPropertyId.current === property.id) {
      return;
    }

    const { form: baseForm, imageRows: baseImages } = formFromProperty(property, propertyDetail ?? null);
    detailHydrated.current = true;
    hydratedPropertyId.current = property.id;
    setForm(baseForm);
    setImageRows(baseImages);

    const draft = loadAdminDraft<PropertyDraftData>(draftKey);
    if (draft && propertyDraftHasMeaningfulContent(draft.data)) {
      setPendingLocalDraft(draft.data);
      setDraftNotice(
        `You have unsaved local changes from ${formatDraftSavedAt(draft.savedAt)}. Saved listing data is shown — restore local changes if you need them.`,
      );
    }
  }, [open, property, propertyDetail, propertyDetailError, draftKey]);

  useEffect(() => {
    if (!open) return;
    if (skipNextDraftSave.current) {
      skipNextDraftSave.current = false;
      return;
    }
    if (property && !detailHydrated.current) return;
    const timer = window.setTimeout(() => {
      const payload: PropertyDraftData = { form, imageRows };
      if (!propertyDraftHasMeaningfulContent(payload)) {
        clearAdminDraft(draftKey);
        return;
      }
      saveAdminDraft(draftKey, payload);
    }, 600);
    return () => window.clearTimeout(timer);
  }, [form, imageRows, open, draftKey, property]);

  const filteredNeighborhoods = neighborhoods.filter(
    (n: { district_name?: string; id: string; name: string }) =>
      !form.district_id ||
      districts.find((d: { id: string; name: string }) => d.id === form.district_id)?.name === n.district_name,
  );

  const buildPayload = (): PropertyCreatePayload | PropertyUpdatePayload => {
    const images = imageRows
      .filter((img) => img.url.trim())
      .map((img, i) => ({
        url: img.url.trim(),
        is_primary: img.is_primary,
        sort_order: i,
        alt_text: img.alt_text?.trim() || undefined,
      }));

    // Never wipe existing images when edit form has not hydrated yet.
    const includeImages = !property || detailHydrated.current || images.length > 0;

    const base: PropertyCreatePayload = {
      title: form.title.trim(),
      slug: form.slug.trim() || undefined,
      description:
        form.description.trim() && form.description.trim() !== "<p></p>"
          ? form.description.trim()
          : undefined,
      short_description: form.short_description.trim() || undefined,
      meta_title: form.meta_title.trim() || undefined,
      meta_description: form.meta_description.trim() || undefined,
      listing_type: form.listing_type,
      status: form.status,
      price: parseFloat(form.price),
      previous_price: form.previous_price ? parseFloat(form.previous_price) : undefined,
      price_period: form.price_period ? form.price_period : undefined,
      currency: form.currency,
      bedrooms: form.bedrooms ? parseInt(form.bedrooms) : undefined,
      bathrooms: form.bathrooms ? parseInt(form.bathrooms) : undefined,
      area_sqm: form.area_sqm ? parseFloat(form.area_sqm) : undefined,
      lot_size_sqm: form.lot_size_sqm ? parseFloat(form.lot_size_sqm) : undefined,
      year_built: form.year_built ? parseInt(form.year_built, 10) : undefined,
      listing_code: form.listing_code.trim() || undefined,
      district_id: form.district_id || undefined,
      neighborhood_id: form.neighborhood_id || undefined,
      property_type_ids: form.property_type_ids.length ? form.property_type_ids : undefined,
      property_type_id: form.property_type_ids[0] || undefined,
      realtor_name: form.realtor_name.trim() || undefined,
      whatsapp: form.whatsapp.trim().replace(/\D/g, "") || null,
      availability_status: form.public_availability || null,
      show_availability_badge: Boolean(form.public_availability),
      is_furnished: yesNoToBool(form.is_furnished_yn) ?? false,
      has_balcony: yesNoToBool(form.has_balcony) ?? false,
      has_kitchen: yesNoToBool(form.has_kitchen) ?? false,
      has_pool: yesNoToBool(form.has_pool) ?? false,
      has_parking: yesNoToBool(form.has_parking) ?? false,
      has_jacuzzi: yesNoToBool(form.has_jacuzzi) ?? false,
      has_garden: yesNoToBool(form.has_garden) ?? false,
      pets_allowed: yesNoToBool(form.pets_allowed) ?? false,
      show_features_table: form.show_features_table,
      is_featured: form.is_featured,
      has_title_deed: form.has_title_deed,
      badge_label: form.badge_label.trim() || undefined,
      address: form.address.trim() || null,
      crm_notes: form.crm_notes.trim() || null,
      ...(includeImages ? { images } : {}),
    };

    if (property && form.list_as_new) {
      return { ...base, list_as_new: true };
    }
    return base;
  };

  const primaryImageIndex = imageRows.findIndex((row) => row.is_primary);
  const primaryImageRow = primaryImageIndex >= 0 ? imageRows[primaryImageIndex] : null;
  const featuredSeoContext = {
    title: form.title,
    bedrooms: form.bedrooms,
    neighborhoodId: form.neighborhood_id,
    districtId: form.district_id,
    propertyTypeIds: form.property_type_ids,
    neighborhoods: neighborhoods as { id: string; name: string }[],
    propertyTypes: propertyTypes as { id: string; name: string }[],
    imageUrl: primaryImageRow?.url,
  };

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (property && !detailHydrated.current) {
        throw new Error("Still loading listing details — wait a moment, then try again.");
      }
      const payload = buildPayload();
      if (!payload.title || !payload.price) {
        throw new Error("Title and price are required");
      }
      if (property) {
        return propertyService.update(property.id, payload as PropertyUpdatePayload);
      }
      return propertyService.create(payload as PropertyCreatePayload);
    },
    onSuccess: () => {
      clearAdminDraft(draftKey);
      setDraftNotice(null);
      setPendingLocalDraft(null);
      queryClient.invalidateQueries({ queryKey: ["admin-properties"] });
      queryClient.invalidateQueries({ queryKey: ["admin-property-detail"] });
      queryClient.invalidateQueries({ queryKey: ["property-detail"] });
      onClose();
    },
    onError: (err: unknown) => {
      setError(getApiErrorMessage(err, "Failed to save property"));
    },
  });

  if (!open) return null;

  const detailLoading = Boolean(property && propertyDetail === undefined && !propertyDetailError);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50">
      <div className="bg-white dark:bg-card rounded-2xl shadow-2xl w-full max-w-2xl max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between p-6 border-b">
          <h3 className="font-serif text-xl font-bold text-navy-800 dark:text-white">
            {property ? "Edit Property" : "Add Property"}
          </h3>
          <button onClick={onClose} className="p-2 hover:bg-gray-100 dark:hover:bg-navy-800 rounded-lg">
            <X className="w-5 h-5" />
          </button>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            saveMutation.mutate();
          }}
          className="p-6 space-y-4"
        >
          {error && <p className="text-red-500 text-sm">{error}</p>}
          {detailLoading && (
            <p className="text-sm text-gray-500">Loading saved listing details…</p>
          )}
          {draftNotice && (
            <div className="rounded-lg border border-gold-500/40 bg-gold-500/10 px-3 py-2 text-sm text-navy-800 dark:text-cream flex items-start justify-between gap-3">
              <p>
                {draftNotice} Your work is also kept in this browser if you get logged out.
              </p>
              <div className="flex shrink-0 gap-2">
                {pendingLocalDraft ? (
                  <button
                    type="button"
                    className="text-xs underline"
                    onClick={() => {
                      skipNextDraftSave.current = true;
                      setForm({ ...defaultForm, ...pendingLocalDraft.form });
                      setImageRows(
                        pendingLocalDraft.imageRows?.length
                          ? pendingLocalDraft.imageRows.map((row) => ({
                              url: row.url,
                              is_primary: row.is_primary,
                              alt_text: row.alt_text || "",
                            }))
                          : [{ url: "", is_primary: true, alt_text: "" }],
                      );
                      setPendingLocalDraft(null);
                      setDraftNotice("Local unsaved changes restored.");
                    }}
                  >
                    Restore
                  </button>
                ) : null}
                <button
                  type="button"
                  className="text-xs underline"
                  onClick={() => {
                    clearAdminDraft(draftKey);
                    setPendingLocalDraft(null);
                    setDraftNotice(null);
                  }}
                >
                  Discard
                </button>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="md:col-span-2">
              <label className="text-xs font-semibold text-gray-500">TITLE *</label>
              <input
                className="lux-input mt-1"
                placeholder="e.g. Furnished 2-bedroom apartment in Kimironko"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                required
              />
            </div>
            <div className="md:col-span-2">
              <label className="text-xs font-semibold text-gray-500">URL SLUG (SEO)</label>
              <p className="text-xs text-gray-400 mt-0.5 mb-1">Auto-generated from title if empty.</p>
              <input
                className="lux-input"
                placeholder="auto-generated from title if empty"
                value={form.slug}
                onChange={(e) => setForm({ ...form, slug: e.target.value })}
              />
            </div>
            <AiWriterPanel
              form={form}
              propertyId={property?.id}
              districts={districts as { id: string; name: string }[]}
              neighborhoods={neighborhoods as { id: string; name: string }[]}
              propertyTypes={propertyTypes as { id: string; name: string }[]}
              onApply={(patch) => setForm((prev) => ({ ...prev, ...patch }))}
            />
            <div>
              <label className="text-xs font-semibold text-gray-500">LISTING TYPE</label>
              <select className="lux-input mt-1" value={form.listing_type} onChange={(e) => setForm({ ...form, listing_type: e.target.value })}>
                <option value="rent">Rent</option>
                <option value="sale">Sale</option>
                <option value="furnished">Furnished</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold text-gray-500">STATUS</label>
              <select className="lux-input mt-1" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
                <option value="draft">Draft</option>
                <option value="published">Published</option>
                <option value="archived">Archived</option>
              </select>
            </div>
            {property ? (
              <div className="md:col-span-2 rounded-lg border border-gray-200 dark:border-navy-700 px-3 py-3">
                <label className="flex items-start gap-3 cursor-pointer">
                  <input
                    type="checkbox"
                    className="mt-1"
                    checked={form.list_as_new}
                    onChange={(e) => setForm({ ...form, list_as_new: e.target.checked })}
                  />
                  <span>
                    <span className="text-sm font-semibold text-navy-800 dark:text-white">
                      List as new
                    </span>
                    <span className="block text-xs text-gray-500 mt-0.5">
                      Reset the listing date to today so it appears in recent posts and updates the
                      Google published date. Use when re-promoting an existing listing.
                    </span>
                  </span>
                </label>
              </div>
            ) : null}
            <div className="md:col-span-2">
              <label className="text-xs font-semibold text-gray-500">PUBLIC AVAILABILITY BADGE</label>
              <select
                className="lux-input mt-1"
                value={form.public_availability}
                onChange={(e) => setForm({ ...form, public_availability: e.target.value })}
              >
                <option value="">Don’t show on website</option>
                <option value="AVAILABLE">Available</option>
                <option value="RESERVED">Reserved</option>
                {form.listing_type === "sale" ? (
                  <option value="SOLD">Sold</option>
                ) : (
                  <option value="RENTED">Rented</option>
                )}
                {/* Keep current value selectable if listing type changed */}
                {form.public_availability === "RENTED" && form.listing_type === "sale" ? (
                  <option value="RENTED">Rented</option>
                ) : null}
                {form.public_availability === "SOLD" && form.listing_type !== "sale" ? (
                  <option value="SOLD">Sold</option>
                ) : null}
                <option value="UNAVAILABLE">Unavailable</option>
              </select>
              <p className="text-xs text-gray-400 mt-1">
                Sale listings use Sold; rentals use Rented. The website always shows Available, Reserved, Rented, Sold, or Unavailable. Choosing a status here sets what customers see.
              </p>
            </div>
            <div>
              <label className="text-xs font-semibold text-gray-500">PRICE *</label>
              <input type="number" min="0" className="lux-input mt-1" value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} required />
            </div>
            <div>
              <label className="text-xs font-semibold text-gray-500">PREVIOUS PRICE (optional)</label>
              <p className="text-xs text-gray-400 mt-0.5 mb-1">Set higher than current price to show a “Price reduced” badge. Auto-filled when you lower price.</p>
              <input type="number" min="0" className="lux-input" value={form.previous_price} onChange={(e) => setForm({ ...form, previous_price: e.target.value })} />
            </div>
            <div>
              <label className="text-xs font-semibold text-gray-500">PRICE PERIOD</label>
              <select className="lux-input mt-1" value={form.price_period} onChange={(e) => setForm({ ...form, price_period: e.target.value })}>
                <option value="month">Month</option>
                <option value="day">Day</option>
                <option value="night">Night</option>
                <option value="year">Year</option>
                <option value="">None (sale)</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold text-gray-500">DISTRICT</label>
              <select className="lux-input mt-1" value={form.district_id} onChange={(e) => setForm({ ...form, district_id: e.target.value, neighborhood_id: "" })}>
                <option value="">Select district</option>
                {districts.map((d: { id: string; name: string }) => (
                  <option key={d.id} value={d.id}>{d.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold text-gray-500">NEIGHBORHOOD</label>
              <select className="lux-input mt-1" value={form.neighborhood_id} onChange={(e) => setForm({ ...form, neighborhood_id: e.target.value })}>
                <option value="">Select neighborhood</option>
                {filteredNeighborhoods.map((n: { id: string; name: string; district_name?: string }) => (
                  <option key={n.id} value={n.id}>{n.name}{n.district_name ? ` — ${n.district_name}` : ""}</option>
                ))}
              </select>
            </div>
            <div className="md:col-span-2">
              <label className="text-xs font-semibold text-gray-500">PROPERTY TYPES</label>
              <p className="text-xs text-gray-400 mt-0.5 mb-2">Select all that apply — e.g. House + Villa so it appears in both searches.</p>
              <div className="flex flex-wrap gap-3">
                {propertyTypes.map((pt) => {
                  const checked = form.property_type_ids.includes(pt.id);
                  return (
                    <label key={pt.id} className="flex items-center gap-2 text-sm border rounded-full px-3 py-1.5 cursor-pointer hover:border-gold-500">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => {
                          const next = checked
                            ? form.property_type_ids.filter((id) => id !== pt.id)
                            : [...form.property_type_ids, pt.id];
                          setForm({ ...form, property_type_ids: next });
                        }}
                      />
                      {pt.name}
                    </label>
                  );
                })}
              </div>
            </div>
            <div className="md:col-span-2 pt-2">
              <h4 className="text-sm font-semibold text-navy-800 dark:text-white mb-1">Property features</h4>
              <p className="text-xs text-gray-400 mb-3">
                Optional table on the property page (realtor, furnished, pool, etc.). Turn off for plots/land where these fields do not apply.
              </p>
              <label className="flex items-center gap-2 text-sm mb-3">
                <input
                  type="checkbox"
                  checked={form.show_features_table}
                  onChange={(e) => setForm({ ...form, show_features_table: e.target.checked })}
                />
                Show property features table on listing page
              </label>
            </div>
            <div>
              <label className="text-xs font-semibold text-gray-500">REALTOR</label>
              <input className="lux-input mt-1" placeholder="e.g. Ishimwe Marcel" value={form.realtor_name} onChange={(e) => setForm({ ...form, realtor_name: e.target.value })} />
            </div>
            <div>
              <label className="text-xs font-semibold text-gray-500">WHATSAPP INQUIRY NUMBER</label>
              <input
                className="lux-input mt-1"
                inputMode="tel"
                placeholder="e.g. 250784806641"
                value={form.whatsapp}
                onChange={(e) => setForm({ ...form, whatsapp: e.target.value })}
              />
              <p className="text-xs text-gray-400 mt-1">
                Digits only, country code included (no +). Leave blank to use the site default WhatsApp number.
              </p>
            </div>
            <YesNoField label="FURNISHED" value={form.is_furnished_yn} onChange={(v) => setForm({ ...form, is_furnished_yn: v })} />
            <YesNoField label="BALCONY" value={form.has_balcony} onChange={(v) => setForm({ ...form, has_balcony: v })} />
            <div>
              <label className="text-xs font-semibold text-gray-500">PLOT AREA (m²)</label>
              <input type="number" min="0" className="lux-input mt-1" value={form.lot_size_sqm} onChange={(e) => setForm({ ...form, lot_size_sqm: e.target.value })} />
            </div>
            <div>
              <label className="text-xs font-semibold text-gray-500">LIVING AREA (m²)</label>
              <input type="number" min="0" className="lux-input mt-1" value={form.area_sqm} onChange={(e) => setForm({ ...form, area_sqm: e.target.value })} />
            </div>
            <YesNoField label="KITCHEN" value={form.has_kitchen} onChange={(v) => setForm({ ...form, has_kitchen: v })} />
            <div>
              <label className="text-xs font-semibold text-gray-500">BEDROOMS</label>
              <input type="number" min="0" className="lux-input mt-1" value={form.bedrooms} onChange={(e) => setForm({ ...form, bedrooms: e.target.value })} />
            </div>
            <YesNoField label="POOL" value={form.has_pool} onChange={(v) => setForm({ ...form, has_pool: v })} />
            <div>
              <label className="text-xs font-semibold text-gray-500">BATHROOMS</label>
              <input type="number" min="0" className="lux-input mt-1" value={form.bathrooms} onChange={(e) => setForm({ ...form, bathrooms: e.target.value })} />
            </div>
            <div>
              <label className="text-xs font-semibold text-gray-500">YEAR BUILT</label>
              <input
                type="number"
                min="1900"
                max="2100"
                className="lux-input mt-1"
                placeholder="e.g. 2026"
                value={form.year_built}
                onChange={(e) => setForm({ ...form, year_built: e.target.value })}
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-gray-500">LISTING CODE</label>
              <input
                className="lux-input mt-1"
                placeholder="e.g. S22A (auto from AI writer)"
                maxLength={4}
                value={form.listing_code}
                onChange={(e) => setForm({ ...form, listing_code: e.target.value.toUpperCase() })}
              />
              <p className="text-xs text-gray-400 mt-1">Optional. AI writer allocates one if empty (S22A style).</p>
            </div>
            <YesNoField label="PARKING" value={form.has_parking} onChange={(v) => setForm({ ...form, has_parking: v })} />
            <YesNoField label="JACUZZI" value={form.has_jacuzzi} onChange={(v) => setForm({ ...form, has_jacuzzi: v })} />
            <YesNoField label="GARDEN" value={form.has_garden} onChange={(v) => setForm({ ...form, has_garden: v })} />
            <YesNoField label="PETS ALLOWED" value={form.pets_allowed} onChange={(v) => setForm({ ...form, pets_allowed: v })} />
            <div className="md:col-span-2 pt-2 border-t">
              <h4 className="text-sm font-semibold text-navy-800 dark:text-white mb-1">
                Private admin notes
              </h4>
              <p className="text-xs text-gray-400 mb-3">
                Admin-only — never shown on the public website. Use for exact location/directions,
                commissioner / landlord / manager contacts, gate codes, and similar internal details.
              </p>
              <label className="text-xs font-semibold text-gray-500">ADDRESS / DIRECTIONS</label>
              <input
                className="lux-input mt-1 mb-3"
                placeholder="Exact address, landmarks, gate instructions…"
                value={form.address}
                onChange={(e) => setForm({ ...form, address: e.target.value })}
              />
              <label className="text-xs font-semibold text-gray-500">INTERNAL NOTES</label>
              <textarea
                className="lux-input mt-1 min-h-[100px]"
                placeholder="Landlord / commissioner / manager name & phone, WhatsApp, commission notes, viewing tips…"
                value={form.crm_notes}
                onChange={(e) => setForm({ ...form, crm_notes: e.target.value })}
              />
            </div>
            <div className="md:col-span-2">
              <label className="text-xs font-semibold text-gray-500">SHORT DESCRIPTION (EXCERPT)</label>
              <p className="text-xs text-gray-400 mt-0.5 mb-1">
                Short summary for property cards and search snippets (150–160 chars ideal).
              </p>
              <textarea
                className="lux-input min-h-[72px]"
                placeholder="A concise intro that hooks readers and supports SEO..."
                value={form.short_description}
                onChange={(e) => setForm({ ...form, short_description: e.target.value })}
              />
            </div>
            <div className="md:col-span-2">
              <label className="text-xs font-semibold text-gray-500">DESCRIPTION</label>
              <p className="text-xs text-gray-400 mt-0.5 mb-2">
                Paste Markdown, HTML, or rich text — tables, headings, links, and lists are converted
                automatically. Use Preview to see exactly how the listing will appear.
              </p>
              <BlogRichTextEditor
                value={form.description}
                onChange={(html) => setForm({ ...form, description: html })}
                placeholder="Describe the property — bedrooms layout, neighborhood perks, nearby amenities..."
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-gray-500">META TITLE (SEO)</label>
              <p className="text-xs text-gray-400 mt-0.5 mb-1">Page title for Google (≤60 chars).</p>
              <input
                className="lux-input"
                placeholder="Page title for Google (≤60 chars)"
                value={form.meta_title}
                onChange={(e) => setForm({ ...form, meta_title: e.target.value })}
              />
            </div>
            <div>
              <label className="text-xs font-semibold text-gray-500">META DESCRIPTION (SEO)</label>
              <p className="text-xs text-gray-400 mt-0.5 mb-1">Search result description (≤160 chars).</p>
              <textarea
                className="lux-input min-h-[72px]"
                placeholder="Search result description (≤160 chars)"
                value={form.meta_description}
                onChange={(e) => setForm({ ...form, meta_description: e.target.value })}
              />
            </div>
            <div className="md:col-span-2 space-y-3">
              <label className="text-xs font-semibold text-gray-500">PROPERTY IMAGES</label>
              <p className="text-xs text-gray-400">
                Paste image URLs. Mark one as featured — it powers Google Images, listing cards, and social link previews.
              </p>
              {primaryImageRow ? (
                <FeaturedImageSeoPanel
                  context={featuredSeoContext}
                  altText={primaryImageRow.alt_text || ""}
                  onAltTextChange={(value) => {
                    if (primaryImageIndex < 0) return;
                    const next = [...imageRows];
                    next[primaryImageIndex] = { ...next[primaryImageIndex], alt_text: value };
                    setImageRows(next);
                  }}
                />
              ) : null}
              {imageRows.map((row, idx) => (
                <div key={idx} className="flex gap-2 items-start">
                  <div className="flex-1">
                    <ImageUrlOrUpload
                      label=""
                      folder="kigalifinders/properties"
                      allowUpload
                      hint="Upload from device (best). Pasted links from other sites/Cloudinary accounts are copied onto your Cloudinary when you save — if that copy fails, download the photo and Upload it."
                      value={row.url}
                      onChange={(url) => {
                        const next = [...imageRows];
                        next[idx] = { ...next[idx], url };
                        setImageRows(next);
                      }}
                      previewClassName="h-16 w-24 rounded-lg object-cover border mt-2"
                    />
                  </div>
                  <label className="flex items-center gap-1 text-xs whitespace-nowrap pt-2">
                    <input
                      type="radio"
                      checked={row.is_primary}
                      onChange={() =>
                        setImageRows(imageRows.map((r, i) => ({ ...r, is_primary: i === idx })))
                      }
                    />
                    Featured
                  </label>
                  <button
                    type="button"
                    className="text-red-500 text-sm px-2 pt-2"
                    onClick={() => setImageRows(imageRows.filter((_, i) => i !== idx))}
                  >
                    ×
                  </button>
                </div>
              ))}
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="rounded-full"
                onClick={() => setImageRows([...imageRows, { url: "", is_primary: false, alt_text: "" }])}
              >
                Add image
              </Button>
            </div>
            <div className="flex flex-wrap gap-4 md:col-span-2">
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={form.is_featured} onChange={(e) => setForm({ ...form, is_featured: e.target.checked })} />
                Featured
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={form.has_title_deed} onChange={(e) => setForm({ ...form, has_title_deed: e.target.checked })} />
                Title deed
              </label>
            </div>
          </div>

          <div className="flex justify-end gap-3 pt-4 border-t">
            <Button type="button" variant="outline" onClick={onClose} className="rounded-full">Cancel</Button>
            <Button type="submit" disabled={saveMutation.isPending || detailLoading} className="rounded-full">
              {saveMutation.isPending ? "Saving..." : property ? "Update Property" : "Create Property"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
