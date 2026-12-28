import type { Metadata } from "next";
import CompanyDetailClient from "./CompanyDetailClient";
import { SITE_URL, fetchPublicJson } from "@/lib/seo";
import type { PublicCompanyDetail } from "@/lib/public-api";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await params;
  const data = await fetchPublicJson<PublicCompanyDetail>(
    `/api/v1/public/companies/${encodeURIComponent(slug)}?status=open`
  );
  if (!data?.company) {
    return {
      title: "Company Careers | InfraHireJobs",
      alternates: { canonical: `/browse/companies/${slug}` },
    };
  }
  const title = `${data.company.name} Jobs & Careers (${data.company.open_jobs_count} Open) | InfraHireJobs`;
  const description = `Explore ${data.company.open_jobs_count} open roles at ${data.company.name} tracked on InfraHireJobs.`;
  return {
    title,
    description,
    alternates: { canonical: `/browse/companies/${slug}` },
    openGraph: {
      title,
      description,
      url: `${SITE_URL}/browse/companies/${slug}`,
      type: "website",
    },
  };
}

export default function PublicCompanyDetailPage() {
  return <CompanyDetailClient />;
}
