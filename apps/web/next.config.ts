import type { NextConfig } from "next";

// The FastAPI backend. Requests to /api/* are proxied so the browser only talks to one origin.
const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";
// Desktop app: plain HTML/JS files (out/) served by FastAPI itself, on the same origin as the API.
const DESKTOP = process.env.BANKPARSE_TARGET === "desktop";

const nextConfig: NextConfig = {
  // Partial prerendering cannot be exported to static files; the desktop pages are static shells anyway
  // (every piece of data is fetched in the browser).
  cacheComponents: !DESKTOP,
  partialPrefetching: !DESKTOP,
  output: DESKTOP ? "export" : "standalone",
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // Static exports have no server, hence no rewrites: FastAPI serves the pages and the API.
  ...(DESKTOP
    ? {}
    : {
        async rewrites() {
          return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
        },
      }),
};

export default nextConfig;
