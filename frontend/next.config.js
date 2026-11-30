/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  images: {
    formats: ["image/avif", "image/webp"],
    deviceSizes: [640, 750, 828, 1080, 1200, 1920],
    imageSizes: [16, 32, 48, 64, 96, 128, 256, 384],
    remotePatterns: [
      { protocol: "https", hostname: "images.unsplash.com" },
      { protocol: "https", hostname: "res.cloudinary.com" },
      { protocol: "https", hostname: "i.pravatar.cc" },
    ],
  },
  transpilePackages: ["@whop/elements", "@whop/elements-react"],
  experimental: {
    optimizePackageImports: [
      "lucide-react",
      "@tanstack/react-query",
      "@radix-ui/react-accordion",
      "@radix-ui/react-dialog",
      "@radix-ui/react-dropdown-menu",
      "@radix-ui/react-select",
      "@radix-ui/react-tabs",
    ],
  },
  // Keep titles/meta in the initial <head> for crawlers that don't run JS
  // (classic search bots + AI crawlers). Do NOT match every browser — that
  // forces generateMetadata to block document streaming and hurts TTFB/FCP.
  htmlLimitedBots:
    /googlebot|bingbot|slurp|duckduckbot|baiduspider|yandex(bot)?|sogou|exabot|facebot|ia_archiver|facebookexternalhit|facebookcatalog|twitterbot|linkedinbot|slackbot|discordbot|whatsapp|skypeuripreview|applebot|embedly|quora link preview|redditbot|pinterest|flipboard|tumblr|bitlybot|nuzzel|outbrain|qwantify|telegram(bot)?|gptbot|chatgpt-user|oai-searchbot|claudebot|anthropic|perplexitybot|bytespider|cohere-ai|meta-externalagent|chrome-lighthouse|google page speed|mediapartners-google|storebot-google/i,
  poweredByHeader: false,
  compress: true,
  async redirects() {
    return [{ source: "/favorites", destination: "/", permanent: true }];
  },
  // Next.js injects polyfill-module regardless of browserslist; drop it for our
  // modern targets so PageSpeed stops flagging unused Array.at / Object.hasOwn / etc.
  webpack(config) {
    config.resolve.alias = {
      ...config.resolve.alias,
      "../build/polyfills/polyfill-module": require.resolve("./lib/modern-polyfill.js"),
      "next/dist/build/polyfills/polyfill-module": require.resolve("./lib/modern-polyfill.js"),
    };
    return config;
  },
  async headers() {
    const privateHeaders = [
      { key: "X-Robots-Tag", value: "noindex, nofollow, noarchive" },
      { key: "Cache-Control", value: "private, no-store" },
    ];
    return [
      { source: "/admin", headers: privateHeaders },
      { source: "/admin/:path*", headers: privateHeaders },
      {
        source: "/robots.txt",
        headers: [
          { key: "Content-Type", value: "text/plain; charset=utf-8" },
          { key: "Cache-Control", value: "public, max-age=3600, s-maxage=86400" },
          { key: "X-Content-Type-Options", value: "nosniff" },
        ],
      },
      {
        source: "/images/:path*",
        headers: [
          { key: "Cache-Control", value: "public, max-age=31536000, immutable" },
        ],
      },
      {
        source: "/:path*.webp",
        headers: [
          { key: "Cache-Control", value: "public, max-age=31536000, immutable" },
        ],
      },
    ];
  },
};

module.exports = nextConfig;
