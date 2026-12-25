import path from "node:path";
import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const apiUrl = process.env.AGROGAMI_API_URL ?? "http://127.0.0.1:8000";

// Cache Components stays off: every page reads the language cookie, so pages render per request.
const nextConfig: NextConfig = {
  // Pin the root so Next never guesses it from lockfiles outside this folder.
  turbopack: {
    root: path.resolve(import.meta.dirname),
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // The browser only talks to this origin. These paths belong to FastAPI, exactly as in the
  // Cloudflare ingress (scripts/cloudflared-config.example.yml), so no page may use them.
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${apiUrl}/api/:path*` },
      { source: "/docs", destination: `${apiUrl}/docs` },
      { source: "/docs/:path*", destination: `${apiUrl}/docs/:path*` },
      { source: "/health", destination: `${apiUrl}/health` },
      { source: "/ready", destination: `${apiUrl}/ready` },
    ];
  },
};

export default createNextIntlPlugin()(nextConfig);
