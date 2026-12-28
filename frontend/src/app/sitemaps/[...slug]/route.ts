import { NextResponse } from "next/server";
import {
  SITEMAP_CHUNK_SIZE,
  SITE_URL,
  fetchPublicJson,
  renderUrlSetXml,
} from "@/lib/seo";

export const dynamic = "force-dynamic";

interface SitemapChunkResponse {
  type: "companies" | "titles" | "jobs";
  page: number;
  items: Array<{ id?: number; slug?: string; lastmod?: string | null }>;
}

const XML_HEADERS = {
  "Content-Type": "application/xml; charset=utf-8",
  "Cache-Control": "public, s-maxage=300, stale-while-revalidate=600",
};

export async function GET(
  _req: Request,
  context: { params: Promise<{ slug: string[] }> }
) {
  const { slug } = await context.params;
  const nowIso = new Date().toISOString();

  if (slug.length === 1 && slug[0] === "static.xml") {
    const xml = renderUrlSetXml([
      { loc: `${SITE_URL}/`, lastmod: nowIso, changefreq: "daily", priority: "1.0" },
      { loc: `${SITE_URL}/search`, lastmod: nowIso, changefreq: "hourly", priority: "0.9" },
      { loc: `${SITE_URL}/browse/jobs`, lastmod: nowIso, changefreq: "hourly", priority: "0.9" },
      { loc: `${SITE_URL}/browse/companies`, lastmod: nowIso, changefreq: "daily", priority: "0.9" },
      { loc: `${SITE_URL}/browse/titles`, lastmod: nowIso, changefreq: "daily", priority: "0.9" },
    ]);
    return new NextResponse(xml, { status: 200, headers: XML_HEADERS });
  }

  if (slug.length === 2) {
    const [kind, pageSeg] = slug;
    const match = pageSeg.match(/^(\d+)\.xml$/);
    if (
      match &&
      (kind === "companies" || kind === "titles" || kind === "jobs")
    ) {
      const pageNum = Math.max(1, Number(match[1]));
      const data = await fetchPublicJson<SitemapChunkResponse>(
        `/api/v1/public/sitemap-chunk?type=${kind}&page=${pageNum}&limit=${SITEMAP_CHUNK_SIZE}`,
        10000
      );
      if (!data) {
        return new NextResponse("Sitemap chunk unavailable", { status: 503 });
      }

      const urls = data.items.map((item) => {
        if (kind === "companies") {
          return {
            loc: `${SITE_URL}/browse/companies/${encodeURIComponent(item.slug || "")}`,
            lastmod: item.lastmod || nowIso,
            changefreq: "daily",
            priority: "0.85",
          };
        }
        if (kind === "titles") {
          return {
            loc: `${SITE_URL}/browse/titles/${encodeURIComponent(item.slug || "")}`,
            lastmod: nowIso,
            changefreq: "daily",
            priority: "0.8",
          };
        }
        return {
          loc: `${SITE_URL}/browse/jobs/${encodeURIComponent(item.slug || String(item.id || ""))}`,
          lastmod: item.lastmod || nowIso,
          changefreq: "daily",
          priority: "0.75",
        };
      });

      return new NextResponse(renderUrlSetXml(urls), {
        status: 200,
        headers: XML_HEADERS,
      });
    }
  }

  return new NextResponse("Not Found", { status: 404 });
}
