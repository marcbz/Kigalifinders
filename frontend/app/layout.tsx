import type { Metadata } from "next";
import { Inter, Playfair_Display } from "next/font/google";
import { SiteChromeWithSettings } from "@/components/layout/site-chrome-wrapper";
import { OrganizationJsonLd } from "@/components/seo/organization-jsonld";
import { Providers } from "@/components/providers";
import { getPublicApiOrigin } from "@/lib/api-origin";
import "./globals.css";

// Variable fonts = one file each (avoids CSS → multi-weight font critical chain).
const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});
const playfair = Playfair_Display({
  subsets: ["latin"],
  variable: "--font-playfair",
  display: "optional",
  adjustFontFallback: true,
  preload: false,
});

const siteUrl = process.env.NEXT_PUBLIC_SITE_URL || "https://kigalirent.com";
const apiOrigin = getPublicApiOrigin();

export const metadata: Metadata = {
  title: {
    default: "Kigali Rent | Kigali's Rental and Property Marketplace",
    template: "%s | Kigali Rent",
  },
  description: "Kigali rentals and homes for sale, reviewed before publication, with clear Available, Rented and Reserved statuses and neighbourhood guides. See what is actually available with Kigali Rent.",
  openGraph: {
    type: "website",
    locale: "en_RW",
    siteName: "Kigali Rent",
    images: [{ url: "/logo.png", width: 512, height: 512, alt: "Kigali Rent logo" }],
  },
  // Google Search does not support SVG favicons — use ICO/PNG (≥48px recommended).
  icons: {
    icon: [
      { url: "/favicon.ico", sizes: "48x48" },
      { url: "/favicon-32x32.png", sizes: "32x32", type: "image/png" },
      { url: "/favicon-48x48.png", sizes: "48x48", type: "image/png" },
      { url: "/favicon-96x96.png", sizes: "96x96", type: "image/png" },
      { url: "/icon-192.png", sizes: "192x192", type: "image/png" },
    ],
    apple: [{ url: "/apple-touch-icon.png", sizes: "180x180", type: "image/png" }],
    shortcut: "/favicon.ico",
  },
  robots: { index: true, follow: true },
  metadataBase: new URL(siteUrl),
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        {apiOrigin ? (
          <>
            <link rel="preconnect" href={apiOrigin} crossOrigin="anonymous" />
            <link rel="dns-prefetch" href={apiOrigin} />
          </>
        ) : null}
      </head>
      <body className={`${inter.variable} ${playfair.variable} font-sans antialiased`}>
        <OrganizationJsonLd />
        <Providers>
          <SiteChromeWithSettings>{children}</SiteChromeWithSettings>
        </Providers>
      </body>
    </html>
  );
}
