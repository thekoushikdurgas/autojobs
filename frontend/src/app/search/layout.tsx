import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Search Jobs, Companies & Job Titles | InfraHireJobs",
  description:
    "Search open engineering and infrastructure jobs, hiring companies, and normalized job titles across InfraHireJobs.",
  alternates: { canonical: "/search" },
};

export default function SearchLayout({ children }: { children: React.ReactNode }) {
  return children;
}
