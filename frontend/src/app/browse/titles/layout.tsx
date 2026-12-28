import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Job Titles Directory | InfraHireJobs",
  description:
    "Browse normalized job titles, compare hiring companies per title, and discover open roles.",
  alternates: { canonical: "/browse/titles" },
};

export default function BrowseTitlesLayout({ children }: { children: React.ReactNode }) {
  return children;
}
