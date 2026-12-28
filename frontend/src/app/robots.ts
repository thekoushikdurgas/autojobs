import type { MetadataRoute } from "next";

const DISALLOW_PRIVATE = [
  "/dashboard",
  "/companies",
  "/jobs",
  "/resume",
  "/monitoring",
  "/notifications",
  "/users",
  "/settings",
  "/tailor",
  "/outreach",
  "/api/",
];

const ALLOW_PUBLIC = ["/", "/search", "/browse/"];

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      {
        userAgent: "*",
        allow: ALLOW_PUBLIC,
        disallow: DISALLOW_PRIVATE,
      },
      {
        userAgent: [
          "Googlebot",
          "Bingbot",
          "GPTBot",
          "OAI-SearchBot",
          "ChatGPT-User",
          "ClaudeBot",
          "Claude-Web",
          "PerplexityBot",
          "Google-Extended",
          "Applebot-Extended",
        ],
        allow: ALLOW_PUBLIC,
        disallow: DISALLOW_PRIVATE,
      },
    ],
    sitemap: "https://infrahirejobs.co/sitemap.xml",
    host: "https://infrahirejobs.co",
  };
}
