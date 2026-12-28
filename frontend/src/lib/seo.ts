export const SITE_URL = "https://infrahirejobs.co";
export const SITEMAP_CHUNK_SIZE = 2000;

export function escapeXml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

export function renderSitemapIndexXml(
  entries: Array<{ loc: string; lastmod?: string }>
): string {
  const body = entries
    .map(
      (e) =>
        `  <sitemap>\n    <loc>${escapeXml(e.loc)}</loc>${
          e.lastmod ? `\n    <lastmod>${escapeXml(e.lastmod)}</lastmod>` : ""
        }\n  </sitemap>`
    )
    .join("\n");
  return `<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${body}\n</sitemapindex>\n`;
}

export function renderUrlSetXml(
  entries: Array<{
    loc: string;
    lastmod?: string | null;
    changefreq?: string;
    priority?: string;
  }>
): string {
  const body = entries
    .map((e) => {
      const parts = [`    <loc>${escapeXml(e.loc)}</loc>`];
      if (e.lastmod) parts.push(`    <lastmod>${escapeXml(e.lastmod)}</lastmod>`);
      if (e.changefreq) parts.push(`    <changefreq>${escapeXml(e.changefreq)}</changefreq>`);
      if (e.priority) parts.push(`    <priority>${escapeXml(e.priority)}</priority>`);
      return `  <url>\n${parts.join("\n")}\n  </url>`;
    })
    .join("\n");
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${body}\n</urlset>\n`;
}

function getBackendOrigin(): string {
  const raw = (process.env.BACKEND_URL || "").trim().replace(/\/$/, "");
  return raw || "http://localhost:8000";
}

export async function fetchPublicJson<T>(
  path: string,
  timeoutMs = 4000
): Promise<T | null> {
  const origin = getBackendOrigin();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(`${origin}${path}`, {
      signal: controller.signal,
      next: { revalidate: 300 },
    });
    if (!res.ok) return null;
    return (await res.json()) as T;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

export function buildOrganizationJsonLd() {
  return {
    "@context": "https://schema.org",
    "@type": "Organization",
    name: "InfraHireJobs",
    url: SITE_URL,
    logo: `${SITE_URL}/logo.png`,
    description:
      "24/7 career-page monitoring, explainable resume matching, and grounded resume tailoring platform.",
  };
}

export function buildWebSiteJsonLd() {
  return {
    "@context": "https://schema.org",
    "@type": "WebSite",
    name: "InfraHireJobs",
    url: SITE_URL,
    potentialAction: {
      "@type": "SearchAction",
      target: {
        "@type": "EntryPoint",
        urlTemplate: `${SITE_URL}/search?q={search_term_string}`,
      },
      "query-input": "required name=search_term_string",
    },
  };
}

export function buildFaqJsonLd() {
  return {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: [
      {
        "@type": "Question",
        name: "What is InfraHireJobs?",
        acceptedAnswer: {
          "@type": "Answer",
          text: "InfraHireJobs is a 24/7 career-page monitoring and explainable resume matching platform that tracks company career portals, organizes open roles by company and job title, and helps candidates tailor resumes with verified grounding.",
        },
      },
      {
        "@type": "Question",
        name: "How can I search jobs, companies, and job titles on InfraHireJobs?",
        acceptedAnswer: {
          "@type": "Answer",
          text: "Use the public search page at https://infrahirejobs.co/search or browse dedicated directories for jobs (/browse/jobs), hiring companies (/browse/companies), and job titles (/browse/titles) without creating an account.",
        },
      },
      {
        "@type": "Question",
        name: "What features unlock after signing in to the InfraHireJobs dashboard?",
        acceptedAnswer: {
          "@type": "Answer",
          text: "Signing in unlocks your personal dashboard (/dashboard) with 65%+ explainable resume match scores, grounded Resume Forge LaTeX/PDF tailoring, Telegram alerts, and referral outreach management.",
        },
      },
    ],
  };
}
