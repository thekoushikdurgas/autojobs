import type { NextConfig } from "next";
import path from "path";

const rawBackend = (process.env.BACKEND_URL || "").trim();
const isDev = process.env.NODE_ENV !== "production";
const allowLocalBackendBuild = process.env.ALLOW_LOCAL_BACKEND_BUILD === "true";

if (!isDev && !allowLocalBackendBuild) {
  if (!rawBackend || /^https?:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/i.test(rawBackend)) {
    throw new Error(
      "Production build requires BACKEND_URL to be set to a non-localhost backend origin " +
      "(e.g. https://api.yourdomain.com). Set ALLOW_LOCAL_BACKEND_BUILD=true to bypass in CI."
    );
  }
}

const backend = (rawBackend || "http://localhost:8000").replace(/\/$/, "");

const nextConfig: NextConfig = {
  outputFileTracingRoot: path.join(__dirname),
  output:
    process.env.NEXT_OUTPUT_STANDALONE === "true" ||
      process.env.BUILD_STANDALONE === "true"
      ? "standalone"
      : undefined,
  poweredByHeader: false,
  compress: true,
  async headers() {
    const csp = [
      "default-src 'self'",
      `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
      "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
      "img-src 'self' data: https:",
      "font-src 'self' data: https://fonts.gstatic.com",
      "object-src 'none'",
      "connect-src 'self'",
      "frame-ancestors 'self'",
      "base-uri 'self'",
      "form-action 'self'",
    ].join("; ");

    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Content-Security-Policy", value: csp },
          {
            key: "Strict-Transport-Security",
            value: "max-age=63072000; includeSubDomains; preload",
          },
        ],
      },
    ];
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backend}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
