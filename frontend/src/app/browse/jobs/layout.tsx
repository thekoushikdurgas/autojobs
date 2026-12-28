import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "All Open Jobs | InfraHireJobs",
  description:
    "Browse all publicly tracked open roles across monitored company career portals on InfraHireJobs.",
  alternates: { canonical: "/browse/jobs" },
};

export default function BrowseJobsLayout({ children }: { children: React.ReactNode }) {
  return children;
}
