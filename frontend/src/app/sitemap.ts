import type { MetadataRoute } from "next";
import { SITE_URL, fetchPublicJson } from "@/lib/seo";

export const dynamic = "force-dynamic";

interface SitemapDataResponse {
  jobs: Array<{ id: number; slug?: string; lastmod?: string | null }>;
  companies: Array<{ slug: string; lastmod?: string | null }>;
  titles: string[];
}

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const now = new Date();
  const entries: MetadataRoute.Sitemap = [
    {
      url: `${SITE_URL}/`,
      lastModified: now,
      changeFrequency: "daily",
      priority: 1.0,
    },
    {
      url: `${SITE_URL}/search`,
      lastModified: now,
      changeFrequency: "hourly",
      priority: 0.9,
    },
    {
      url: `${SITE_URL}/browse/jobs`,
      lastModified: now,
      changeFrequency: "hourly",
      priority: 0.9,
    },
    {
      url: `${SITE_URL}/browse/companies`,
      lastModified: now,
      changeFrequency: "daily",
      priority: 0.9,
    },
    {
      url: `${SITE_URL}/browse/titles`,
      lastModified: now,
      changeFrequency: "daily",
      priority: 0.9,
    },
  ];

  const data = await fetchPublicJson<SitemapDataResponse>(
    "/api/v1/public/sitemap-data?limit=49000",
    15000
  );
  if (!data) {
    return entries;
  }

  const MAX_URLS = 49900;

  for (const co of data.companies || []) {
    if (entries.length >= MAX_URLS) break;
    entries.push({
      url: `${SITE_URL}/browse/companies/${encodeURIComponent(co.slug)}`,
      lastModified: co.lastmod ? new Date(co.lastmod) : now,
      changeFrequency: "daily",
      priority: 0.85,
    });
  }

  for (const slug of data.titles || []) {
    if (entries.length >= MAX_URLS) break;
    entries.push({
      url: `${SITE_URL}/browse/titles/${encodeURIComponent(slug)}`,
      lastModified: now,
      changeFrequency: "daily",
      priority: 0.8,
    });
  }

  for (const job of data.jobs || []) {
    if (entries.length >= MAX_URLS) break;
    entries.push({
      url: `${SITE_URL}/browse/jobs/${encodeURIComponent(job.slug || String(job.id))}`,
      lastModified: job.lastmod ? new Date(job.lastmod) : now,
      changeFrequency: "daily",
      priority: 0.75,
    });
  }

  return entries;
}
