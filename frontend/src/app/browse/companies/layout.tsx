import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Hiring Companies Directory | InfraHireJobs",
  description:
    "Explore all tracked hiring companies, view open roles by company, and access official career portals.",
  alternates: { canonical: "/browse/companies" },
};

export default function BrowseCompaniesLayout({ children }: { children: React.ReactNode }) {
  return children;
}
