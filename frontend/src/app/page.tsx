"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  Activity,
  ArrowRight,
  Bell,
  Briefcase,
  Building2,
  CheckCircle2,
  FileCode2,
  LayoutDashboard,
  Lock,
  Radio,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { PublicShell } from "@/components/public/PublicShell";
import { Button, buttonClasses } from "@/components/ui/primitives";
import { useAuth } from "@/lib/auth";

const WORKFLOW_STEPS = [
  {
    step: "01",
    title: "Monitor career pages 24/7",
    description:
      "Track company career portals and ATS feeds automatically, detecting new openings as soon as they go live.",
    icon: Activity,
  },
  {
    step: "02",
    title: "Explainable 65%+ matching",
    description:
      "Score every role against your verified resume profile with transparent skill-level explanations and eligibility checks.",
    icon: Sparkles,
  },
  {
    step: "03",
    title: "Grounded Resume Forge",
    description:
      "Tailor LaTeX/PDF resumes for high-match roles with strict grounding—zero fabricated metrics, titles, or skills.",
    icon: FileCode2,
  },
  {
    step: "04",
    title: "Alerts & referral outreach",
    description:
      "Receive instant Telegram notifications and manage targeted outreach campaigns, contacts, and follow-ups in one desk.",
    icon: Send,
  },
];

const HIGHLIGHTS = [
  {
    icon: Building2,
    label: "Multi-ATS discovery",
    detail: "Greenhouse, Lever, Ashby, Workday, and custom career portals.",
  },
  {
    icon: ShieldCheck,
    label: "Verified grounding",
    detail: "Every tailored bullet traces back to your real career profile.",
  },
  {
    icon: Bell,
    label: "Instant signal alerts",
    detail: "Filter noise and get notified only on roles that fit your bar.",
  },
];

export default function HomePage() {
  const router = useRouter();
  const { user, loading } = useAuth();
  const [searchQuery, setSearchQuery] = useState("");
  const isSignedIn = Boolean(user);

  function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = searchQuery.trim();
    router.push(trimmed ? `/search?q=${encodeURIComponent(trimmed)}` : "/search");
  }

  return (
    <PublicShell showHeaderSearch={false}>
      {/* Hero */}
      <section className="max-w-6xl mx-auto px-4 sm:px-6 pt-14 pb-16 sm:pt-20 sm:pb-24">
        <div className="max-w-3xl">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-[var(--signal-soft)] border border-[var(--signal-border)] text-[var(--signal)] text-xs font-medium mb-6">
            <Radio className="w-3.5 h-3.5" />
            24/7 Career Monitoring &amp; Resume Matching Desk
          </div>

          <h1 className="text-3xl sm:text-5xl font-semibold text-[var(--ink)] tracking-tight leading-[1.12]">
            Catch the right roles early. Tailor with verified precision.
          </h1>

          <p className="mt-5 text-base sm:text-lg text-[var(--ink-secondary)] leading-relaxed max-w-2xl">
            InfraHireJobs monitors company career pages around the clock, scores openings against
            your resume with explainable matching, and helps you tailor and reach out from one calm
            workspace.
          </p>

          {/* Public Search Bar */}
          <form
            onSubmit={handleSearchSubmit}
            className="mt-7 flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 max-w-2xl"
          >
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-[var(--ink-muted)] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search jobs, companies, or job titles (e.g. Backend Engineer, Nvidia)..."
                aria-label="Search jobs, companies, or job titles"
                className="w-full h-11 pl-10 pr-4 text-sm rounded-[var(--radius-md)] bg-[var(--surface)] border border-[var(--border-strong)] text-[var(--ink)] placeholder:text-[var(--ink-muted)] shadow-[var(--shadow-xs)] focus:outline-none focus:border-[var(--signal)]"
              />
            </div>
            <Button type="submit" variant="primary" className="h-11 px-5 shrink-0">
              <Search className="w-4 h-4" />
              Search
            </Button>
          </form>

          {/* Public Browse Shortcuts & Auth CTAs */}
          <div className="mt-5 flex flex-wrap items-center gap-3">
            {!loading && isSignedIn ? (
              <Link href="/dashboard" className={buttonClasses("primary", "md")}>
                <LayoutDashboard className="w-4 h-4" />
                Open Dashboard
                <ArrowRight className="w-4 h-4" />
              </Link>
            ) : (
              <>
                <Link href="/login" className={buttonClasses("secondary", "md")}>
                  <Lock className="w-4 h-4" />
                  Sign in to Dashboard
                </Link>
                <Link href="/register" className={buttonClasses("secondary", "md")}>
                  Create free account
                  <ArrowRight className="w-4 h-4" />
                </Link>
              </>
            )}
            <Link href="/browse/jobs" className={buttonClasses("ghost", "md")}>
              Browse all jobs
            </Link>
            <Link href="/browse/companies" className={buttonClasses("ghost", "md")}>
              Companies
            </Link>
            <Link href="/browse/titles" className={buttonClasses("ghost", "md")}>
              Job titles
            </Link>
          </div>

          <div className="mt-10 grid grid-cols-1 sm:grid-cols-3 gap-4 pt-8 border-t border-[var(--border)]">
            {HIGHLIGHTS.map(({ icon: Icon, label, detail }) => (
              <div key={label} className="flex items-start gap-2.5">
                <div className="w-8 h-8 rounded-[var(--radius-sm)] bg-[var(--surface)] border border-[var(--border)] flex items-center justify-center text-[var(--signal)] shrink-0 mt-0.5">
                  <Icon className="w-4 h-4" />
                </div>
                <div>
                  <div className="text-sm font-semibold text-[var(--ink)]">{label}</div>
                  <p className="text-xs text-[var(--ink-muted)] mt-0.5 leading-relaxed">
                    {detail}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Workflow */}
      <section
        id="workflow"
        className="border-t border-[var(--border)] bg-[var(--surface-subtle)]/55 py-16 sm:py-20"
      >
        <div className="max-w-6xl mx-auto px-4 sm:px-6">
          <div className="max-w-2xl mb-10">
            <div className="text-xs font-semibold uppercase tracking-wider text-[var(--signal)]">
              End-to-End Pipeline
            </div>
            <h2 className="mt-2 text-2xl sm:text-3xl font-semibold text-[var(--ink)]">
              From live job signal to tailored application
            </h2>
            <p className="mt-2 text-sm text-[var(--ink-secondary)]">
              Every stage is transparent, auditable, and built around your real career history.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
            {WORKFLOW_STEPS.map(({ step, title, description, icon: Icon }) => (
              <div
                key={step}
                className="bg-[var(--surface)] rounded-[var(--radius-lg)] p-5 shadow-[var(--shadow-card)] flex flex-col justify-between gap-4"
              >
                <div>
                  <div className="flex items-center justify-between gap-2 mb-4">
                    <span className="w-9 h-9 rounded-[var(--radius-md)] bg-[var(--signal-soft)] border border-[var(--signal-border)] text-[var(--signal)] flex items-center justify-center">
                      <Icon className="w-4 h-4" />
                    </span>
                    <span className="font-mono text-xs font-semibold text-[var(--ink-muted)]">
                      {step}
                    </span>
                  </div>
                  <h3 className="text-base font-semibold text-[var(--ink)]">{title}</h3>
                  <p className="mt-2 text-xs sm:text-sm text-[var(--ink-secondary)] leading-relaxed">
                    {description}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Capabilities / CTA */}
      <section id="capabilities" className="max-w-6xl mx-auto px-4 sm:px-6 py-16 sm:py-20">
        <div className="bg-[var(--surface)] rounded-[var(--radius-lg)] shadow-[var(--shadow-card)] p-6 sm:p-10 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-8">
          <div className="max-w-2xl space-y-3">
            <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--signal)]">
              <Briefcase className="w-4 h-4" />
              Ready when you are
            </div>
            <h2 className="text-2xl font-semibold text-[var(--ink)]">
              Sign in to access your InfraHireJobs desk
            </h2>
            <p className="text-sm text-[var(--ink-secondary)] leading-relaxed">
              Manage tracked companies, inspect matched jobs, run grounded Resume Forge tailoring,
              and coordinate referral outreach from one unified dashboard.
            </p>
            <ul className="pt-1 grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs text-[var(--ink-secondary)]">
              <li className="flex items-center gap-2">
                <CheckCircle2 className="w-3.5 h-3.5 text-[var(--status-ok)] shrink-0" />
                Isolated per-user resume profiles &amp; match scores
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="w-3.5 h-3.5 text-[var(--status-ok)] shrink-0" />
                Zero fabricated skills or unverified metrics
              </li>
            </ul>
          </div>

          <div className="flex flex-wrap items-center gap-3 shrink-0">
            <Link
              href={isSignedIn ? "/dashboard" : "/login"}
              className={buttonClasses("primary", "md")}
            >
              {isSignedIn ? "Go to Dashboard" : "Sign in"}
              <ArrowRight className="w-4 h-4" />
            </Link>
            {!isSignedIn && (
              <Link href="/register" className={buttonClasses("secondary", "md")}>
                Create account
              </Link>
            )}
          </div>
        </div>
      </section>
    </PublicShell>
  );
}
