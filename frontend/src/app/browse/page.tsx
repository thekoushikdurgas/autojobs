import type { Metadata } from "next";
import BrowseHubClient from "./BrowseHubClient";

export const metadata: Metadata = {
  title: "Browse Live Infrastructure & Engineering Roles | InfraHireJobs",
  description:
    "Explore live ATS-indexed engineering jobs, tracked companies, and normalized job titles on InfraHireJobs.",
  alternates: {
    canonical: "https://infrahirejobs.co/browse",
  },
};

export default function BrowseHubPage() {
  return <BrowseHubClient />;
}
