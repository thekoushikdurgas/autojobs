import { NextResponse } from "next/server";
import {
  SITEMAP_CHUNK_SIZE,
  SITE_URL,
  fetchPublicJson,
  renderSitemapIndexXml,
} from "@/lib/seo";

export const dynamic = "force-dynamic";

interface SitemapIndexCounts {
  chunk_size: number;
  companies_pages: number;
  titles_pages: number;
  jobs_pages: number;
}

export async function GET() {
  const nowIso = new Date().toISOString();
  const sitemaps: Array<{ loc: string; lastmod?: string }> = [
    { loc: `${SITE_URL}/sitemaps/static.xml`, lastmod: nowIso },
  ];

  const counts = await fetchPublicJson<SitemapIndexCounts>(
    `/api/v1/public/sitemap-index?chunk_size=${SITEMAP_CHUNK_SIZE}`,
    8000
  );

  if (counts) {
    for (let p = 1; p <= counts.companies_pages; p++) {
      sitemaps.push({ loc: `${SITE_URL}/sitemaps/companies/${p}.xml`, lastmod: nowIso });
    }
    for (let p = 1; p <= counts.titles_pages; p++) {
      sitemaps.push({ loc: `${SITE_URL}/sitemaps/titles/${p}.xml`, lastmod: nowIso });
    }
    for (let p = 1; p <= counts.jobs_pages; p++) {
      sitemaps.push({ loc: `${SITE_URL}/sitemaps/jobs/${p}.xml`, lastmod: nowIso });
    }
  }

  return new NextResponse(renderSitemapIndexXml(sitemaps), {
    status: 200,
    headers: {
      "Content-Type": "application/xml; charset=utf-8",
      "Cache-Control": "public, s-maxage=300, stale-while-revalidate=600",
    },
  });
}
