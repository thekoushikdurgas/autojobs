import type { MetadataRoute } from "next";
import { SITE_URL, fetchPublicJson } from "@/lib/seo";

export const dynamic = "force-dynamic";

interface SitemapJob {
  id: number;
  last_seen_at?: string | null;
  first_seen_at?: string | null;
}

interface SitemapCompany {
  slug: string;
}

interface SitemapTitle {
  slug: string;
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

  const [jobsRes, companiesRes, titlesRes] = await Promise.all([
    fetchPublicJson<{ items: SitemapJob[] }>("/api/v1/public/jobs?limit=100"),
    fetchPublicJson<{ items: SitemapCompany[] }>("/api/v1/public/companies?limit=200"),
    fetchPublicJson<{ items: SitemapTitle[] }>("/api/v1/public/titles?limit=200"),
  ]);

  if (jobsRes?.items) {
    for (const job of jobsRes.items) {
      const mod = job.last_seen_at || job.first_seen_at;
      entries.push({
        url: `${SITE_URL}/browse/jobs/${job.id}`,
        lastModified: mod ? new Date(mod) : now,
        changeFrequency: "daily",
        priority: 0.8,
      });
    }
  }

  if (companiesRes?.items) {
    for (const co of companiesRes.items) {
      entries.push({
        url: `${SITE_URL}/browse/companies/${encodeURIComponent(co.slug)}`,
        lastModified: now,
        changeFrequency: "daily",
        priority: 0.8,
      });
    }
  }

  if (titlesRes?.items) {
    for (const t of titlesRes.items) {
      entries.push({
        url: `${SITE_URL}/browse/titles/${encodeURIComponent(t.slug)}`,
        lastModified: now,
        changeFrequency: "daily",
        priority: 0.75,
      });
    }
  }

  return entries;
}
