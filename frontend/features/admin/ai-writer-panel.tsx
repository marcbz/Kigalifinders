"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { aiWriterService } from "@/services/api";
import { getApiErrorMessage } from "@/lib/utils";
import { markdownToHtml } from "@/lib/markdown-to-html";

type FormLike = Record<string, unknown> & {
  title: string;
  slug: string;
  short_description: string;
  description: string;
  meta_title: string;
  meta_description: string;
  listing_type: string;
  status: string;
  price: string;
  currency: string;
  price_period: string;
  bedrooms: string;
  bathrooms: string;
  year_built?: string;
  listing_code?: string;
  lot_size_sqm: string;
  area_sqm: string;
  district_id: string;
  neighborhood_id: string;
  property_type_ids: string[];
  is_furnished_yn: string;
  has_pool: string;
  has_jacuzzi: string;
  has_garden: string;
  has_parking: string;
  has_balcony: string;
  has_kitchen: string;
  pets_allowed: string;
};

type RegenSection =
  | "title"
  | "slug"
  | "excerpt"
  | "description"
  | "meta_title"
  | "meta_description";

function ynToForm(v: boolean | null | undefined): string | undefined {
  if (v === true) return "yes";
  if (v === false) return "no";
  return undefined;
}

function isBlank(v: unknown): boolean {
  return v == null || String(v).trim() === "";
}

type Props = {
  form: FormLike;
  propertyId?: string | null;
  districts: { id: string; name: string }[];
  neighborhoods: { id: string; name: string }[];
  propertyTypes: { id: string; name: string }[];
  onApply: (patch: Partial<FormLike>) => void;
};

type Chosen = {
  title?: string;
  card_title?: string;
  slug?: string;
  seo_title?: string;
  excerpt?: string;
  description_markdown?: string;
  meta_description?: string;
  style_tag?: string;
  faq?: { question: string; answer: string }[];
};

const STYLES = [
  { value: "auto", label: "Auto rotate" },
  { value: "question_led", label: "Question led" },
  { value: "landmark_story", label: "Landmark story" },
  { value: "value_price_angle", label: "Value / price" },
  { value: "room_by_room_tour", label: "Room by room" },
  { value: "family_practical", label: "Family practical" },
  { value: "executive_diplomat", label: "Executive / diplomat" },
  { value: "quick_facts", label: "Quick facts" },
];

function yn(v: string): boolean | undefined {
  if (v === "yes") return true;
  if (v === "no") return false;
  return undefined;
}

function charColor(n: number, idealMin: number, hardMax: number): string {
  if (n > hardMax) return "text-red-600";
  if (n < idealMin) return "text-amber-600";
  return "text-emerald-700";
}

export function AiWriterPanel({
  form,
  propertyId,
  districts,
  neighborhoods,
  propertyTypes,
  onApply,
}: Props) {
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [rawNotes, setRawNotes] = useState("");
  const [landmark, setLandmark] = useState("");
  const [styleTag, setStyleTag] = useState("auto");
  const [appendId, setAppendId] = useState(false);
  const [extract, setExtract] = useState<any>(null);
  const [confirmations, setConfirmations] = useState<Record<string, unknown>>({});
  const [titles, setTitles] = useState<any[]>([]);
  const [assumptions, setAssumptions] = useState<string[]>([]);
  const [chosenTitle, setChosenTitle] = useState("");
  const [titleFormat, setTitleFormat] = useState<string | undefined>();
  const [chosen, setChosen] = useState<Chosen | null>(null);
  const [previousChosen, setPreviousChosen] = useState<Chosen | null>(null);
  const [validation, setValidation] = useState<any>(null);
  const [locked, setLocked] = useState<Record<string, boolean>>({});
  const [undoStack, setUndoStack] = useState<Partial<FormLike>[]>([]);
  const [error, setError] = useState("");
  const [slugConfirm, setSlugConfirm] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [settingsDraft, setSettingsDraft] = useState<Record<string, string>>({});

  const statusQ = useQuery({
    queryKey: ["ai-writer-status"],
    queryFn: aiWriterService.status,
    enabled: open,
  });

  const historyQ = useQuery({
    queryKey: ["ai-writer-history", propertyId],
    queryFn: () => aiWriterService.history({ property_id: propertyId || undefined, limit: 10 }),
    enabled: open && Boolean(propertyId),
  });

  const settingsQ = useQuery({
    queryKey: ["ai-writer-settings"],
    queryFn: aiWriterService.getSettings,
    enabled: open && showSettings,
  });

  const formSnapshot = useMemo(() => {
    const district = districts.find((d) => d.id === form.district_id);
    const hood = neighborhoods.find((n) => n.id === form.neighborhood_id);
    const ptype = propertyTypes.find((p) => form.property_type_ids?.includes(p.id));
    return {
      property_id: propertyId || undefined,
      title: form.title || undefined,
      slug: form.slug || undefined,
      listing_type: form.listing_type,
      status: form.status,
      property_type: ptype?.name,
      property_type_id: form.property_type_ids?.[0] || undefined,
      district: district?.name,
      district_id: form.district_id || undefined,
      neighborhood: hood?.name,
      neighborhood_id: form.neighborhood_id || undefined,
      bedrooms: form.bedrooms ? parseInt(form.bedrooms, 10) : undefined,
      bathrooms: form.bathrooms ? parseInt(form.bathrooms, 10) : undefined,
      price: form.price ? parseFloat(form.price) : undefined,
      currency: form.currency || "USD",
      price_period: form.price_period || "month",
      furnished: yn(form.is_furnished_yn),
      pool: yn(form.has_pool),
      jacuzzi: yn(form.has_jacuzzi),
      garden: yn(form.has_garden),
      parking: yn(form.has_parking),
      balcony: yn(form.has_balcony),
      kitchen: yn(form.has_kitchen),
      pets_allowed: yn(form.pets_allowed),
      year_built: form.year_built ? parseInt(String(form.year_built), 10) : undefined,
      plot_area_sqm: form.lot_size_sqm ? parseFloat(form.lot_size_sqm) : undefined,
      living_area_sqm: form.area_sqm ? parseFloat(form.area_sqm) : undefined,
      listing_code: form.listing_code || undefined,
      landmark: landmark || undefined,
      raw_notes: rawNotes || undefined,
    };
  }, [form, propertyId, districts, neighborhoods, propertyTypes, landmark, rawNotes]);

  const extractMut = useMutation({
    mutationFn: () =>
      aiWriterService.extract({ form: formSnapshot, confirmations }),
    onSuccess: (data) => {
      setExtract(data);
      setAssumptions(data.assumptions || []);
      setError("");
      // Stay on step 1 so admin can fill form fields from facts before titles
    },
    onError: (e) => setError(getApiErrorMessage(e)),
  });

  const titlesMut = useMutation({
    mutationFn: () =>
      aiWriterService.titles({
        form: formSnapshot,
        facts: extract?.facts,
        style_tag: styleTag === "auto" ? undefined : styleTag,
      }),
    onSuccess: (data) => {
      setTitles(data.title_options || []);
      setAssumptions(data.assumptions || []);
      setError("");
    },
    onError: (e) =>
      setError(
        getApiErrorMessage(
          e,
          "Titles timed out. Wait a few seconds and try again (Gemini can be slow when busy).",
        ),
      ),
  });

  const generateMut = useMutation({
    mutationFn: (opts?: { regenerate?: boolean; sections?: RegenSection[] }) =>
      aiWriterService.generate({
        form: formSnapshot,
        facts: {
          ...(extract?.facts || {}),
          listing_code: form.listing_code || extract?.facts?.listing_code,
        },
        chosen_title: chosenTitle,
        title_format: titleFormat,
        style_tag: styleTag === "auto" ? undefined : styleTag,
        previous_output: opts?.regenerate || (opts?.sections && opts.sections.length > 0) ? chosen : undefined,
        previous_style_tag:
          opts?.regenerate || (opts?.sections && opts.sections.length > 0)
            ? chosen?.style_tag
            : undefined,
        append_id_to_card_title: appendId,
        regenerate_sections: opts?.sections?.length ? opts.sections : undefined,
      }),
    onSuccess: (data) => {
      setPreviousChosen(chosen);
      setChosen(data.output?.chosen || null);
      setValidation(data.validation || null);
      setAssumptions(data.output?.assumptions || []);
      if (data.output?.facts?.listing_code && !form.listing_code) {
        onApply({ listing_code: data.output.facts.listing_code });
      }
      // Keep the chosen title in sync if title section was rewritten
      const nextTitle = data.output?.chosen?.card_title || data.output?.chosen?.title;
      if (nextTitle) setChosenTitle(nextTitle);
      setStep(3);
      setError("");
    },
    onError: (e) =>
      setError(
        getApiErrorMessage(
          e,
          "Generate timed out. Wait a few seconds and click Generate again.",
        ),
      ),
  });

  const saveSettingsMut = useMutation({
    mutationFn: () =>
      aiWriterService.saveSettings({
        ...settingsQ.data,
        ...settingsDraft,
        usd_to_rwf_rate: parseFloat(settingsDraft.usd_to_rwf_rate || String(settingsQ.data?.usd_to_rwf_rate || 1450)),
      }),
    onSuccess: () => {
      setShowSettings(false);
      setError("");
    },
    onError: (e) => setError(getApiErrorMessage(e)),
  });

  const linkAuditMut = useMutation({
    mutationFn: () => aiWriterService.linkAudit(),
    onError: (e) => setError(getApiErrorMessage(e)),
  });

  function applyField(field: keyof FormLike, value: string) {
    if (locked[field as string]) return;
    const prev: Partial<FormLike> = { [field]: form[field] as string };
    setUndoStack((s) => [...s, prev]);

    if (field === "slug") {
      const isPublished = form.status === "published" && Boolean(form.slug);
      if (isPublished && form.slug && value !== form.slug && !slugConfirm) {
        setError(
          "This listing is published. Applying a new slug will break the old URL unless you add a redirect. Click Confirm slug change, then Apply again.",
        );
        setSlugConfirm(true);
        return;
      }
    }

    if (field === "description") {
      onApply({ description: markdownToHtml(value) });
    } else {
      onApply({ [field]: value } as Partial<FormLike>);
    }
    setSlugConfirm(false);
  }

  function applyAll() {
    if (!chosen) return;
    const isPublished = form.status === "published" && Boolean(form.slug);
    const patch: Partial<FormLike> = {};
    if (!locked.title && chosen.title) patch.title = chosen.card_title || chosen.title;
    if (!locked.short_description && chosen.excerpt) patch.short_description = chosen.excerpt;
    if (!locked.meta_title && chosen.seo_title) patch.meta_title = chosen.seo_title;
    if (!locked.meta_description && chosen.meta_description) patch.meta_description = chosen.meta_description;
    if (!locked.description && chosen.description_markdown) {
      patch.description = markdownToHtml(chosen.description_markdown);
    }
    if (!locked.slug && chosen.slug) {
      if (!isPublished || !form.slug) {
        patch.slug = chosen.slug;
      } else if (slugConfirm) {
        patch.slug = chosen.slug;
      }
    }
    const prev: Partial<FormLike> = {};
    (Object.keys(patch) as (keyof FormLike)[]).forEach((k) => {
      prev[k] = form[k] as never;
    });
    setUndoStack((s) => [...s, prev]);
    onApply(patch);
  }

  /** Fill amenity / size / code fields on the property form from extracted facts (empty fields only). */
  function applyFactsToForm({ overwrite = false }: { overwrite?: boolean } = {}) {
    const facts = extract?.facts;
    if (!facts) return;
    const patch: Partial<FormLike> = {};
    const setIf = (key: keyof FormLike, value: string | undefined) => {
      if (value == null || value === "") return;
      if (!overwrite && !isBlank(form[key])) return;
      patch[key] = value as never;
    };

    setIf("is_furnished_yn", ynToForm(facts.furnished));
    setIf("has_pool", ynToForm(facts.pool));
    setIf("has_jacuzzi", ynToForm(facts.jacuzzi));
    setIf("has_garden", ynToForm(facts.garden));
    setIf("has_parking", ynToForm(facts.parking));
    setIf("has_balcony", ynToForm(facts.balcony));
    setIf("has_kitchen", ynToForm(facts.kitchen));
    setIf("pets_allowed", ynToForm(facts.pets_allowed));
    setIf("bedrooms", facts.bedrooms != null ? String(facts.bedrooms) : undefined);
    setIf("bathrooms", facts.bathrooms != null ? String(facts.bathrooms) : undefined);
    setIf("year_built", facts.year_built != null ? String(facts.year_built) : undefined);
    setIf("listing_code", facts.listing_code ? String(facts.listing_code) : undefined);
    setIf("lot_size_sqm", facts.plot_area_sqm != null ? String(facts.plot_area_sqm) : undefined);
    setIf("area_sqm", facts.living_area_sqm != null ? String(facts.living_area_sqm) : undefined);

    if (!Object.keys(patch).length) {
      setError("No empty amenity/size fields to fill — enable overwrite or fill more facts in notes.");
      return;
    }
    const prev: Partial<FormLike> = {};
    (Object.keys(patch) as (keyof FormLike)[]).forEach((k) => {
      prev[k] = form[k] as never;
    });
    setUndoStack((s) => [...s, prev]);
    onApply(patch);
    setError("");
  }

  /** Fill amenity / size / code fields on the property form from extracted facts (empty fields only). */
  function applyFactsToForm({ overwrite = false }: { overwrite?: boolean } = {}) {
    const facts = extract?.facts;
    if (!facts) return;
    const patch: Partial<FormLike> = {};
    const setIf = (key: keyof FormLike, value: string | undefined) => {
      if (value == null || value === "") return;
      if (!overwrite && !isBlank(form[key])) return;
      patch[key] = value as never;
    };

    setIf("is_furnished_yn", ynToForm(facts.furnished));
    setIf("has_pool", ynToForm(facts.pool));
    setIf("has_jacuzzi", ynToForm(facts.jacuzzi));
    setIf("has_garden", ynToForm(facts.garden));
    setIf("has_parking", ynToForm(facts.parking));
    setIf("has_balcony", ynToForm(facts.balcony));
    setIf("has_kitchen", ynToForm(facts.kitchen));
    setIf("pets_allowed", ynToForm(facts.pets_allowed));
    setIf("bedrooms", facts.bedrooms != null ? String(facts.bedrooms) : undefined);
    setIf("bathrooms", facts.bathrooms != null ? String(facts.bathrooms) : undefined);
    setIf("year_built", facts.year_built != null ? String(facts.year_built) : undefined);
    setIf("listing_code", facts.listing_code ? String(facts.listing_code) : undefined);
    setIf("lot_size_sqm", facts.plot_area_sqm != null ? String(facts.plot_area_sqm) : undefined);
    setIf("area_sqm", facts.living_area_sqm != null ? String(facts.living_area_sqm) : undefined);

    if (!Object.keys(patch).length) {
      setError("No empty amenity/size fields to fill — enable overwrite or fill more facts in notes.");
      return;
    }
    const prev: Partial<FormLike> = {};
    (Object.keys(patch) as (keyof FormLike)[]).forEach((k) => {
      prev[k] = form[k] as never;
    });
    setUndoStack((s) => [...s, prev]);
    onApply(patch);
    setError("");
  }

  function undoLast() {
    const last = undoStack[undoStack.length - 1];
    if (!last) return;
    onApply(last);
    setUndoStack((s) => s.slice(0, -1));
  }

  function FieldActions({
    field,
    value,
    section,
  }: {
    field: keyof FormLike;
    value?: string;
    section?: RegenSection;
  }) {
    return (
      <div className="flex flex-wrap gap-2 mt-1">
        <button type="button" className="text-xs underline" onClick={() => value != null && applyField(field, value)}>
          Apply
        </button>
        <button
          type="button"
          className="text-xs underline"
          onClick={() => value && navigator.clipboard.writeText(value)}
        >
          Copy
        </button>
        <button
          type="button"
          className="text-xs underline"
          onClick={() => setLocked((l) => ({ ...l, [field]: !l[field as string] }))}
        >
          {locked[field as string] ? "Unlock" : "Lock"}
        </button>
        {section ? (
          <button
            type="button"
            className="text-xs underline text-navy-700"
            disabled={generateMut.isPending || !chosen}
            onClick={() => generateMut.mutate({ sections: [section] })}
          >
            {generateMut.isPending ? "Rewriting…" : "Regenerate this"}
          </button>
        ) : null}
      </div>
    );
  }

  if (!open) {
    return (
      <div className="md:col-span-2 rounded-lg border border-dashed border-gray-300 bg-gray-50/80 px-3 py-3">
        <div className="flex items-center justify-between gap-3">
          <div>
            <p className="text-sm font-semibold text-navy-800">Write with AI</p>
            <p className="text-xs text-gray-500">
              SEO / GEO / AEO listing copy from the form fields + raw realtor notes. Nothing applies until you click Apply.
            </p>
          </div>
          <Button type="button" variant="outline" onClick={() => setOpen(true)}>
            Open
          </Button>
        </div>
      </div>
    );
  }

  const excerptLen = (chosen?.excerpt || "").length;
  const metaTitleLen = (chosen?.seo_title || "").length;
  const metaDescLen = (chosen?.meta_description || "").length;

  return (
    <div className="md:col-span-2 rounded-lg border border-gold-400/40 bg-white dark:bg-navy-900 px-3 py-3 space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-navy-800 dark:text-white">Write with AI</p>
          <p className="text-xs text-gray-500">
            Step {step} of 3
            {statusQ.data?.configured ? (
              <span className="text-emerald-700"> — using {statusQ.data.provider || "AI"}</span>
            ) : statusQ.data ? (
              <span className="text-amber-700">
                {" "}
                — set free GROQ_API_KEY on Render (console.groq.com/keys) or GEMINI_API_KEY
              </span>
            ) : null}
          </p>
        </div>
        <div className="flex gap-2">
          <Button type="button" variant="ghost" className="text-xs" onClick={() => setShowSettings((v) => !v)}>
            Settings
          </Button>
          <Button type="button" variant="ghost" className="text-xs" onClick={() => setOpen(false)}>
            Close
          </Button>
        </div>
      </div>

      {error ? <p className="text-sm text-red-600">{error}</p> : null}

      {showSettings ? (
        <div className="rounded border p-3 space-y-2 text-sm">
          <p className="text-xs text-gray-500">Editable contact / closing line / FX rate (admin).</p>
          {(
            [
              ["contact_name", "Contact name"],
              ["phone", "Phone"],
              ["email", "Email"],
              ["website", "Website"],
              ["closing_line", "Closing line"],
              ["usd_to_rwf_rate", "USD→RWF rate"],
            ] as const
          ).map(([key, label]) => (
            <label key={key} className="block text-xs">
              {label}
              <input
                className="lux-input mt-1"
                defaultValue={String(settingsQ.data?.[key] ?? "")}
                onChange={(e) => setSettingsDraft((d) => ({ ...d, [key]: e.target.value }))}
              />
            </label>
          ))}
          <div className="flex gap-2">
            <Button type="button" size="sm" onClick={() => saveSettingsMut.mutate()} disabled={saveSettingsMut.isPending}>
              Save settings
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => linkAuditMut.mutate()}
              disabled={linkAuditMut.isPending}
            >
              Scan published links for 404s
            </Button>
          </div>
          {linkAuditMut.data ? (
            <p className="text-xs text-gray-600">
              Scanned {linkAuditMut.data.scanned_properties} listings / {linkAuditMut.data.links_checked} links —{" "}
              {linkAuditMut.data.broken?.length || 0} broken
            </p>
          ) : null}
        </div>
      ) : null}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <label className="text-xs md:col-span-2">
          Raw notes (WhatsApp / Facebook ad)
          <textarea
            className="lux-input mt-1 min-h-[90px]"
            value={rawNotes}
            onChange={(e) => setRawNotes(e.target.value)}
            placeholder="Paste the realtor's original ad here…"
          />
        </label>
        <label className="text-xs">
          Landmark (optional)
          <input className="lux-input mt-1" value={landmark} onChange={(e) => setLandmark(e.target.value)} />
        </label>
        <label className="text-xs">
          Style
          <select className="lux-input mt-1" value={styleTag} onChange={(e) => setStyleTag(e.target.value)}>
            {STYLES.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-xs md:col-span-2">
          <input type="checkbox" checked={appendId} onChange={(e) => setAppendId(e.target.checked)} />
          Append (listing ID) to card title only — titles never include the code by default
        </label>
      </div>

      {step === 1 ? (
        <div className="space-y-2">
          <Button type="button" onClick={() => extractMut.mutate()} disabled={extractMut.isPending}>
            {extractMut.isPending ? "Extracting…" : "1. Extract facts"}
          </Button>
          {extract?.conflicts?.length ? (
            <div className="rounded border border-amber-300 bg-amber-50 p-3 space-y-2">
              <p className="text-sm font-semibold text-amber-900">Needs your confirmation</p>
              {extract.conflicts.map((c: any) => (
                <div key={c.field} className="text-xs space-y-1">
                  <p>{c.message}</p>
                  <p className="text-gray-500">
                    Form: {c.form_value ?? "—"} · Notes: {c.notes_value ?? "—"}
                  </p>
                  {c.field === "furnished" ? (
                    <div className="flex gap-2">
                      <Button type="button" size="sm" variant="outline" onClick={() => setConfirmations((x) => ({ ...x, furnished: true }))}>
                        Use Furnished
                      </Button>
                      <Button type="button" size="sm" variant="outline" onClick={() => setConfirmations((x) => ({ ...x, furnished: false }))}>
                        Use Unfurnished
                      </Button>
                    </div>
                  ) : null}
                  {c.field === "bathrooms" ? (
                    <div className="flex gap-2">
                      {[1, 2, 3, 4].map((n) => (
                        <Button key={n} type="button" size="sm" variant="outline" onClick={() => setConfirmations((x) => ({ ...x, bathrooms: n }))}>
                          {n}
                        </Button>
                      ))}
                    </div>
                  ) : null}
                  {c.field === "pool" ? (
                    <div className="flex gap-2">
                      <Button type="button" size="sm" variant="outline" onClick={() => setConfirmations((x) => ({ ...x, pool: false }))}>
                        Pool = No
                      </Button>
                      <Button type="button" size="sm" variant="outline" onClick={() => setConfirmations((x) => ({ ...x, pool: true }))}>
                        Swimming pool = Yes
                      </Button>
                    </div>
                  ) : null}
                  {c.field === "price" ? (
                    <p className="text-gray-600">Fix the price/currency on the form, or set confirmations and re-run extract.</p>
                  ) : null}
                </div>
              ))}
              <Button type="button" size="sm" onClick={() => extractMut.mutate()} disabled={extractMut.isPending}>
                Re-check with confirmations
              </Button>
            </div>
          ) : null}
          {extract && !extract.needs_confirmation ? (
            <div className="text-xs text-gray-600 space-y-1">
              <p className="font-semibold">Facts ready</p>
              <pre className="whitespace-pre-wrap bg-gray-50 p-2 rounded max-h-40 overflow-auto">
                {JSON.stringify(extract.facts, null, 2)}
              </pre>
              <div className="flex flex-wrap gap-2">
                <Button type="button" size="sm" variant="outline" onClick={() => applyFactsToForm()}>
                  Fill empty form fields
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => applyFactsToForm({ overwrite: true })}
                >
                  Overwrite form fields from facts
                </Button>
                <Button type="button" size="sm" onClick={() => setStep(2)}>
                  Continue to titles
                </Button>
              </div>
              <p className="text-gray-500">
                Fills furnished, balcony, plot/living area, kitchen, beds/baths, pool, year built,
                listing code, parking, jacuzzi, garden, pets — from extracted facts.
              </p>
            </div>
          ) : null}
        </div>
      ) : null}

      {step === 2 ? (
        <div className="space-y-2">
          <div className="flex gap-2">
            <Button type="button" onClick={() => titlesMut.mutate()} disabled={titlesMut.isPending || !extract?.facts}>
              {titlesMut.isPending ? "Generating titles…" : "2. Generate 5 titles"}
            </Button>
            <Button type="button" variant="outline" onClick={() => setStep(1)}>
              Back
            </Button>
          </div>
          {titles.map((t, i) => (
            <label key={i} className="flex gap-2 items-start text-sm border rounded p-2 cursor-pointer">
              <input
                type="radio"
                name="ai-title"
                checked={chosenTitle === t.title}
                onChange={() => {
                  setChosenTitle(t.title);
                  setTitleFormat(t.format);
                }}
              />
              <span>
                <span className="font-medium">{t.title}</span>
                <span className="block text-xs text-gray-500">
                  {t.format} — {t.reason}
                </span>
              </span>
            </label>
          ))}
          {chosenTitle ? (
            <div className="space-y-2">
              <label className="text-xs block">
                Edit chosen title
                <input className="lux-input mt-1" value={chosenTitle} onChange={(e) => setChosenTitle(e.target.value)} />
              </label>
              <Button type="button" onClick={() => generateMut.mutate({})} disabled={generateMut.isPending}>
                {generateMut.isPending ? "Writing listing…" : "3. Generate remaining fields"}
              </Button>
            </div>
          ) : null}
        </div>
      ) : null}

      {step === 3 && chosen ? (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <Button type="button" onClick={() => generateMut.mutate({ regenerate: true })} disabled={generateMut.isPending}>
              Regenerate all
            </Button>
            <Button type="button" variant="outline" onClick={applyAll}>
              Apply all unlocked
            </Button>
            <Button type="button" variant="ghost" onClick={undoLast} disabled={!undoStack.length}>
              Undo
            </Button>
            <Button type="button" variant="outline" onClick={() => setStep(2)}>
              Back to titles
            </Button>
          </div>

          {(validation?.errors?.length || validation?.warnings?.length) ? (
            <div className="rounded border p-2 text-xs space-y-1">
              <p className="font-semibold">Warnings / validation</p>
              {(validation.errors || []).map((e: any, i: number) => (
                <p key={`e${i}`} className="text-red-600">
                  {e.field}: {e.message}
                </p>
              ))}
              {(validation.warnings || []).map((w: any, i: number) => (
                <p key={`w${i}`} className="text-amber-700">
                  {w.field}: {w.message}
                </p>
              ))}
            </div>
          ) : null}

          <div>
            <p className="text-xs font-semibold">Title</p>
            <p className="text-sm">{chosen.card_title || chosen.title}</p>
            <FieldActions field="title" value={chosen.card_title || chosen.title} section="title" />
          </div>
          <div>
            <p className="text-xs font-semibold">
              Slug {slugConfirm ? <span className="text-amber-700">(confirm overwrite of published URL)</span> : null}
            </p>
            <p className="text-sm break-all">{chosen.slug}</p>
            <FieldActions field="slug" value={chosen.slug} section="slug" />
            {slugConfirm ? (
              <Button type="button" size="sm" className="mt-1" onClick={() => applyField("slug", chosen.slug || "")}>
                Confirm slug change
              </Button>
            ) : null}
          </div>
          <div>
            <p className="text-xs font-semibold">
              Excerpt{" "}
              <span className={charColor(excerptLen, 150, 160)}>
                ({excerptLen}/160)
              </span>
            </p>
            <p className="text-sm">{chosen.excerpt}</p>
            <FieldActions field="short_description" value={chosen.excerpt} section="excerpt" />
          </div>
          <div>
            <p className="text-xs font-semibold">Description (markdown)</p>
            <pre className="text-xs whitespace-pre-wrap bg-gray-50 p-2 rounded max-h-56 overflow-auto">
              {chosen.description_markdown}
            </pre>
            <FieldActions field="description" value={chosen.description_markdown} section="description" />
          </div>
          <div>
            <p className="text-xs font-semibold">
              Meta title <span className={charColor(metaTitleLen, 0, 60)}>({metaTitleLen}/60)</span>
            </p>
            <p className="text-sm">{chosen.seo_title}</p>
            <FieldActions field="meta_title" value={chosen.seo_title} section="meta_title" />
          </div>
          <div>
            <p className="text-xs font-semibold">
              Meta description <span className={charColor(metaDescLen, 0, 160)}>({metaDescLen}/160)</span>
            </p>
            <p className="text-sm">{chosen.meta_description}</p>
            <FieldActions field="meta_description" value={chosen.meta_description} section="meta_description" />
          </div>
          {chosen.style_tag ? <p className="text-xs text-gray-500">Style: {chosen.style_tag}</p> : null}
        </div>
      ) : null}

      {assumptions.length ? (
        <div className="text-xs text-gray-600">
          <p className="font-semibold">Assumptions</p>
          <ul className="list-disc pl-4">
            {assumptions.map((a, i) => (
              <li key={i}>{a}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {historyQ.data?.length ? (
        <div className="text-xs text-gray-500 border-t pt-2">
          <p className="font-semibold text-gray-700">Recent runs (yours)</p>
          <ul className="mt-1 space-y-0.5">
            {historyQ.data.slice(0, 5).map((h: any) => (
              <li key={h.id}>
                {h.step} · {h.style_tag || "—"} · {new Date(h.created_at).toLocaleString()}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
