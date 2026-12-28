import type { Metadata } from "next";
import JobDetailClient from "./JobDetailClient";
import { SITE_URL, fetchPublicJson } from "@/lib/seo";
import type { PublicJobDetail } from "@/lib/public-api";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}): Promise<Metadata> {
  const { id } = await params;
  const job = await fetchPublicJson<PublicJobDetail>(
    `/api/v1/public/jobs/${encodeURIComponent(id)}`
  );
  if (!job) {
    return {
      title: "Job Details | InfraHireJobs",
      alternates: { canonical: `/browse/jobs/${id}` },
    };
  }
  const canonicalSlug = job.slug || id;
  const location =
    job.locations && job.locations.length > 0 ? ` (${job.locations[0]})` : "";
  const title = `${job.title} at ${job.company_name}${location} | InfraHireJobs`;
  const description = (job.description || `${job.title} opening at ${job.company_name}.`)
    .replace(/\s+/g, " ")
    .slice(0, 155);
  return {
    title,
    description,
    alternates: { canonical: `/browse/jobs/${canonicalSlug}` },
    openGraph: {
      title,
      description,
      url: `${SITE_URL}/browse/jobs/${canonicalSlug}`,
      type: "article",
    },
  };
}

export default function PublicJobDetailPage() {
  return <JobDetailClient />;
}
