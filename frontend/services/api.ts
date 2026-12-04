import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios";
import type {
  AdminPropertyDetail,
  BlogPost,
  FAQ,
  HomepageData,
  PaginatedResponse,
  PropertyDetail,
  PropertyListItem,
  PropertySearchParams,
  PropertyType,
  Testimonial,
} from "@/types";
import { clearAuthTokens, getRefreshToken, setAuthTokens } from "@/lib/auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export const api = axios.create({
  baseURL: API_URL,
  headers: { "Content-Type": "application/json" },
});

type RetryConfig = InternalAxiosRequestConfig & { _retry?: boolean };

let refreshPromise: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) return null;

  try {
    // Use plain axios to avoid interceptor recursion
    const { data } = await axios.post<{
      access_token: string;
      refresh_token: string;
    }>(`${API_URL}/auth/refresh`, { refresh_token: refreshToken });
    setAuthTokens(data.access_token, data.refresh_token);
    return data.access_token;
  } catch {
    return null;
  }
}

function redirectToLogin() {
  clearAuthTokens();
  const path = window.location.pathname;
  if (path.startsWith("/admin") && path !== "/admin/login") {
    window.location.href = "/admin/login";
  }
}

api.interceptors.request.use((config) => {
  if (typeof window !== "undefined") {
    const token = localStorage.getItem("access_token");
    if (token) config.headers.Authorization = `Bearer ${token}`;
  }
  // Let the browser set multipart boundary — default application/json breaks file uploads.
  if (config.data instanceof FormData) {
    delete config.headers["Content-Type"];
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as RetryConfig | undefined;
    if (
      error.response?.status === 401 &&
      typeof window !== "undefined" &&
      config &&
      !config._retry &&
      !config.url?.includes("/auth/login") &&
      !config.url?.includes("/auth/refresh")
    ) {
      config._retry = true;
      if (!refreshPromise) {
        refreshPromise = refreshAccessToken().finally(() => {
          refreshPromise = null;
        });
      }
      const newToken = await refreshPromise;
      if (newToken) {
        config.headers.Authorization = `Bearer ${newToken}`;
        return api(config);
      }
      redirectToLogin();
    }
    return Promise.reject(error);
  },
);

export interface PropertyCreatePayload {
  title: string;
  slug?: string;
  description?: string;
  short_description?: string;
  listing_type: string;
  status: string;
  price: number;
  previous_price?: number;
  price_period?: string;
  currency?: string;
  bedrooms?: number;
  bathrooms?: number;
  area_sqm?: number;
  lot_size_sqm?: number;
  year_built?: number;
  listing_code?: string;
  district_id?: string;
  neighborhood_id?: string;
  property_type_id?: string;
  property_type_ids?: string[];
  is_featured?: boolean;
  is_furnished?: boolean;
  has_title_deed?: boolean;
  badge_label?: string;
  /** Exact location — admin-only; stripped from public property pages. */
  address?: string | null;
  /** Private admin notes — never shown on the public website. */
  crm_notes?: string | null;
  latitude?: number;
  longitude?: number;
  realtor_name?: string;
  /** Digits-only; null/empty clears override and uses site default. */
  whatsapp?: string | null;
  has_balcony?: boolean;
  has_kitchen?: boolean;
  has_pool?: boolean;
  has_parking?: boolean;
  has_jacuzzi?: boolean;
  has_garden?: boolean;
  pets_allowed?: boolean;
  show_features_table?: boolean;
  /** Public site badge: AVAILABLE | RESERVED | RENTED | SOLD | UNAVAILABLE */
  availability_status?: string | null;
  show_availability_badge?: boolean;
  meta_title?: string;
  meta_description?: string;
  images?: { url: string; alt_text?: string; is_primary?: boolean; sort_order?: number }[];
}

export type PropertyUpdatePayload = Partial<PropertyCreatePayload> & {
  /** Bump created_at/published_at so the listing ranks as new again. */
  list_as_new?: boolean;
};

export interface UserProfile {
  id: string;
  email: string;
  first_name?: string;
  last_name?: string;
  role?: string;
}

export const propertyService = {
  list: (params?: PropertySearchParams) =>
    api.get<PaginatedResponse<PropertyListItem>>("/properties", { params }).then((r) => r.data),
  listAdmin: (params?: PropertySearchParams) =>
    api.get<PaginatedResponse<PropertyListItem>>("/properties/manage", { params }).then((r) => r.data),
  getAdminById: (id: string) =>
    api.get<AdminPropertyDetail>(`/properties/manage/${id}`).then((r) => r.data),
  featured: (limit = 6, listing_type?: string) =>
    api.get<PropertyListItem[]>("/properties/featured", { params: { limit, listing_type } }).then((r) => r.data),
  getBySlug: (slug: string) =>
    api.get<PropertyDetail>(`/properties/${slug}`).then((r) => r.data),
  related: (slug: string, page = 1, pageSize = 12) =>
    api
      .get<PaginatedResponse<PropertyListItem>>(`/properties/${slug}/related`, {
        params: { page, page_size: pageSize },
      })
      .then((r) => r.data),
  create: (data: PropertyCreatePayload) =>
    api.post<PropertyListItem>("/properties", data).then((r) => r.data),
  update: (id: string, data: PropertyUpdatePayload) =>
    api.patch<PropertyListItem>(`/properties/${id}`, data).then((r) => r.data),
  delete: (id: string) => api.delete(`/properties/${id}`),
};

export const locationService = {
  districts: () => api.get("/locations/districts").then((r) => r.data),
  neighborhoods: () => api.get("/locations/neighborhoods").then((r) => r.data),
  propertyTypes: () => api.get<PropertyType[]>("/locations/property-types").then((r) => r.data),
};

export const contentService = {
  homepage: () => api.get<HomepageData>("/homepage").then((r) => r.data),
  testimonials: () => api.get<Testimonial[]>("/testimonials").then((r) => r.data),
  faqs: () => api.get<FAQ[]>("/faqs").then((r) => r.data),
  blogPosts: () => api.get<BlogPost[]>("/blog").then((r) => r.data),
  blogPost: (slug: string) => api.get(`/blog/${slug}`).then((r) => r.data),
  contact: (data: { name: string; email: string; phone?: string; subject?: string; message: string }) =>
    api.post("/contact", data),
  newsletter: (email: string) => api.post("/newsletter", { email }),
  listingAlert: (data: {
    email: string;
    budget?: string;
    area?: string;
    bedrooms?: string;
    intent?: string;
    search_url?: string;
  }) => api.post("/listing-alerts", data),
  appointment: (data: Record<string, unknown>) => api.post("/appointments", data),
  viewingRequest: (data: Record<string, unknown>) => api.post("/viewing-requests", data),
};

export const authService = {
  login: (email: string, password: string) =>
    api.post("/auth/login", { email, password }).then((r) => r.data),
  register: (data: { email: string; password: string; first_name?: string; last_name?: string }) =>
    api.post("/auth/register", data).then((r) => r.data),
  me: () => api.get<UserProfile>("/auth/me").then((r) => r.data),
  refresh: (refreshToken: string) =>
    api
      .post<{ access_token: string; refresh_token: string }>("/auth/refresh", {
        refresh_token: refreshToken,
      })
      .then((r) => r.data),
};

export const adminService = {
  dashboard: () => api.get("/admin/dashboard").then((r) => r.data),
  messages: () => api.get("/admin/messages").then((r) => r.data),
  inquiries: () => api.get("/admin/inquiries").then((r) => r.data),
  markMessageRead: (id: string) => api.patch(`/admin/messages/${id}/read`),
  deleteMessage: (id: string) => api.delete(`/admin/messages/${id}`),
  deleteInquiry: (id: string) => api.delete(`/admin/inquiries/${id}`),
  blogPosts: () => api.get("/admin/blog").then((r) => r.data),
  blogPost: (id: string) => api.get(`/admin/blog/${id}`).then((r) => r.data),
  createBlogPost: (data: Record<string, unknown>) => api.post("/admin/blog", data).then((r) => r.data),
  updateBlogPost: (id: string, data: Record<string, unknown>) => api.patch(`/admin/blog/${id}`, data).then((r) => r.data),
  deleteBlogPost: (id: string) => api.delete(`/admin/blog/${id}`),
  uploadImage: (file: File, folder = "kigalifinders") => {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("folder", folder);
    return api.post<{ url: string }>("/admin/upload", formData).then((r) => r.data.url);
  },
  externalImagesReport: () =>
    api
      .get<{
        our_cloudinary_cloud: string | null;
        total_images: number;
        external_count: number;
        by_cloud: Record<string, number>;
        images: { image_id: string; property_id: string; url: string; cloud: string; is_primary: boolean }[];
      }>("/admin/images/external-report")
      .then((r) => r.data),
  rehostExternalImages: (limit = 50) =>
    api
      .post<{
        attempted: number;
        rehosted_count: number;
        failed_count: number;
        external_before: number;
        rehosted: { image_id: string; property_id: string; from: string; to: string }[];
        failed: { image_id: string; property_id: string; url: string; error: string }[];
      }>("/admin/images/rehost-external", null, { params: { limit } })
      .then((r) => r.data),
  faqs: () => api.get("/admin/faqs").then((r) => r.data),
  createFaq: (data: Record<string, unknown>) => api.post("/admin/faqs", data).then((r) => r.data),
  updateFaq: (id: string, data: Record<string, unknown>) => api.patch(`/admin/faqs/${id}`, data).then((r) => r.data),
  deleteFaq: (id: string) => api.delete(`/admin/faqs/${id}`),
  getSettings: () => api.get<Record<string, unknown>>("/admin/settings").then((r) => r.data),
  updateSettings: (updates: { key: string; value: unknown }[]) =>
    api.patch("/admin/settings", updates).then((r) => r.data),
  updateLegalSettings: (data: { privacy_policy: string; terms_of_service: string; sitemap_intro: string }) =>
    api.patch("/admin/settings/legal", data).then((r) => r.data),
  searchIntents: (params?: Record<string, string | number | undefined>) =>
    api.get("/admin/market/search-intents", { params }).then((r) => r.data),
  searchIntentLocations: () =>
    api.get<string[]>("/admin/market/search-intents/locations").then((r) => r.data),
  regenerateSearchIntent: (id: string) => api.post(`/admin/market/search-intents/${id}/regenerate`).then((r) => r.data),
  approveSearchIntent: (id: string) => api.post(`/admin/market/search-intents/${id}/approve`).then((r) => r.data),
  noindexSearchIntent: (id: string) => api.post(`/admin/market/search-intents/${id}/noindex`).then((r) => r.data),
  setSearchIntentIndex: (id: string, status: "indexable" | "noindex") =>
    api.post(`/admin/market/search-intents/${id}/set-index`, { status }).then((r) => r.data),
  setSearchIntentSitemap: (id: string, status: "included" | "excluded") =>
    api.post(`/admin/market/search-intents/${id}/set-sitemap`, { status }).then((r) => r.data),
  resetSearchIntentAutomatic: (id: string) =>
    api.post(`/admin/market/search-intents/${id}/reset-automatic`).then((r) => r.data),
  getSearchIntentEligibility: (id: string) =>
    api.get(`/admin/market/search-intents/${id}/eligibility`).then((r) => r.data),
  lockSearchIntent: (id: string, locked = true) =>
    api.post(`/admin/market/search-intents/${id}/lock`, null, { params: { locked } }).then((r) => r.data),
  bulkSearchIntents: (ids: string[], action: string) =>
    api.post("/admin/market/search-intents/bulk", { ids, action }).then((r) => r.data),
  getSeoSettings: () => api.get("/admin/market/seo-settings").then((r) => r.data),
  getSeoAttributes: () => api.get("/admin/market/seo-attributes").then((r) => r.data),
  updateSeoSettings: (data: Record<string, unknown>) =>
    api.put("/admin/market/seo-settings", data).then((r) => r.data),
  resetSeoSettings: () => api.post("/admin/market/seo-settings/reset").then((r) => r.data),
  reevaluateSeo: () => api.post("/admin/market/seo-settings/reevaluate").then((r) => r.data),
  recalculateSeoLandings: () => api.post("/admin/market/seo-settings/recalculate").then((r) => r.data),
  getSeoSummary: () => api.get("/admin/market/seo-summary").then((r) => r.data),
  rebuildResearch: () => api.post("/admin/market/research/rebuild").then((r) => r.data),
  indexNowStatus: () =>
    api
      .get<{
        enabled: boolean;
        key_location: string;
        last_full_sweep: { last_run: string; submitted: number; found: number; ok: boolean } | null;
      }>("/admin/indexnow")
      .then((r) => r.data),
  indexNowSubmitAll: () =>
    api
      .post<{ submitted: number; found: number; ok: boolean }>("/admin/indexnow/submit-all", null, { timeout: 120000 })
      .then((r) => r.data),
  runDiscovery: (deep = true) =>
    api.post("/admin/market/automation/discover", null, { params: { deep } }).then((r) => r.data),
  listObservations: (params?: { page?: number; page_size?: number; source?: string; status?: string }) =>
    api.get("/admin/market/observations", { params }).then((r) => r.data),
  bulkObservations: (ids: string[], action: string) =>
    api.post("/admin/market/observations/bulk", { ids, action }).then((r) => r.data),
  marketSources: () => api.get("/admin/market/market-sources").then((r) => r.data),
  marketDataSummary: () => api.get("/admin/market/market-data/summary").then((r) => r.data),
  createMarketSource: (data: { name: string; source_id?: string; base_url?: string; policy_notes?: string }) =>
    api.post("/admin/market/market-sources", data).then((r) => r.data),
  updateMarketSource: (
    sourceId: string,
    data: { name?: string; base_url?: string; policy_notes?: string; enabled?: boolean; archived?: boolean }
  ) => api.patch(`/admin/market/market-sources/${encodeURIComponent(sourceId)}`, data).then((r) => r.data),
  downloadObservationsCsvTemplate: () =>
    api
      .get("/admin/market/observations/csv-template", { responseType: "blob" })
      .then((r) => r.data as Blob),
  importObservationsCsv: (file: File, sourceId?: string) => {
    const form = new FormData();
    form.append("file", file);
    return api
      .post("/admin/market/observations/import-csv", form, {
        params: sourceId ? { source_id: sourceId } : undefined,
      })
      .then((r) => r.data);
  },
  gscSuggestions: () => api.get("/admin/market/gsc-suggestions").then((r) => r.data),
  redirects: () => api.get("/admin/redirects").then((r) => r.data),
  createRedirect: (data: Record<string, unknown>) => api.post("/admin/redirects", data).then((r) => r.data),
  updateRedirect: (id: string, data: Record<string, unknown>) =>
    api.patch(`/admin/redirects/${id}`, data).then((r) => r.data),
  deleteRedirect: (id: string) => api.delete(`/admin/redirects/${id}`),
  redirectClicks: (id: string, limit = 50) =>
    api.get(`/admin/redirects/${id}/clicks`, { params: { limit } }).then((r) => r.data),
  redirectStats: (id: string) => api.get(`/admin/redirects/${id}/stats`).then((r) => r.data),
};

/** AI Writing Assistant — needs ANTHROPIC_API_KEY on the backend only. */
export const aiWriterService = {
  status: () =>
    api
      .get<{
        configured: boolean;
        provider?: string | null;
        anthropic_configured?: boolean;
        gemini_configured?: boolean;
        groq_configured?: boolean;
      }>("/admin/ai-writer/status")
      .then((r) => r.data),
  extract: (body: Record<string, unknown>) =>
    api.post("/admin/ai-writer/extract", body).then((r) => r.data),
  titles: (body: Record<string, unknown>) =>
    api.post("/admin/ai-writer/titles", body, { timeout: 120_000 }).then((r) => r.data),
  generate: (body: Record<string, unknown>) =>
    api.post("/admin/ai-writer/generate", body, { timeout: 180_000 }).then((r) => r.data),
  getSettings: () => api.get("/admin/ai-writer/settings").then((r) => r.data),
  saveSettings: (body: Record<string, unknown>) =>
    api.put("/admin/ai-writer/settings", body).then((r) => r.data),
  history: (params?: { property_id?: string; limit?: number; all_users?: boolean }) =>
    api.get("/admin/ai-writer/history", { params }).then((r) => r.data),
  linkAudit: () =>
    api.post("/admin/ai-writer/link-audit", null, { timeout: 300_000 }).then((r) => r.data),
};
