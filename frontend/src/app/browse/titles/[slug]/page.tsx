import type { Metadata } from "next";
import TitleDetailClient from "./TitleDetailClient";
import { SITE_URL, fetchPublicJson } from "@/lib/seo";
import type { PublicTitleDetail } from "@/lib/public-api";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await params;
  const data = await fetchPublicJson<PublicTitleDetail>(
    `/api/v1/public/titles/${encodeURIComponent(slug)}?status=open`
  );
  if (!data) {
    return {
      title: "Job Title Openings | InfraHireJobs",
      alternates: { canonical: `/browse/titles/${slug}` },
    };
  }
  const title = `${data.title} Jobs (${data.open_jobs_count} Open Roles) | InfraHireJobs`;
  const description = `Browse ${data.open_jobs_count} open ${data.title} positions across ${data.company_count} hiring companies on InfraHireJobs.`;
  return {
    title,
    description,
    alternates: { canonical: `/browse/titles/${slug}` },
    openGraph: {
      title,
      description,
      url: `${SITE_URL}/browse/titles/${slug}`,
      type: "website",
    },
  };
}

export default function PublicTitleDetailPage() {
  return <TitleDetailClient />;
}
