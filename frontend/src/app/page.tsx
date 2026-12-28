"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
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
  Search,
  Send,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { PublicShell } from "@/components/public/PublicShell";
import { Button, buttonClasses } from "@/components/ui/primitives";
import { useAuth } from "@/lib/auth";
import { publicApi, type PublicStats } from "@/lib/public-api";

const POPULAR_SEARCHES = [
  "Staff Infrastructure",
  "Distributed Systems",
  "Platform Engineer",
  "Backend Engineer",
  "Kubernetes",
  "Site Reliability",
];

const WORKFLOW_STEPS = [
  {
    step: "01",
    title: "Monitor",
    description:
      "Continuously tracks company career portals and ATS feeds, filtering out stale reposts and surfacing fresh openings.",
    metaLeft: "24/7 Polling",
    metaRight: "Active",
    icon: Activity,
  },
  {
    step: "02",
    title: "Explainable Matching",
    description:
      "Scores every role against your verified resume profile with transparent skill-by-skill breakdowns and eligibility checks.",
    metaLeft: "Fit Score",
    metaRight: "Grounded",
    icon: Sparkles,
  },
  {
    step: "03",
    title: "Resume Forge",
    description:
      "Reorders and sharpens your verified experience bullets to match the role's vocabulary—zero fabricated claims or fluff.",
    metaLeft: "LaTeX / PDF",
    metaRight: "Verified",
    icon: FileCode2,
  },
  {
    step: "04",
    title: "Outreach",
    description:
      "Coordinates targeted referral outreach, Gmail thread intelligence, and follow-ups from one calm desk.",
    metaLeft: "Direct Track",
    metaRight: "Ready",
    icon: Send,
  },
];

const HIGHLIGHTS = [
  {
    icon: Building2,
    label: "Multi-ATS discovery",
    detail:
      "Direct indexing across Greenhouse, Lever, Ashby, Workday, and custom career boards so you catch openings early.",
  },
  {
    icon: ShieldCheck,
    label: "Verified grounding",
    detail:
      "Every tailored bullet and skill match traces back to your real engineering history—zero fabricated metrics.",
  },
  {
    icon: Bell,
    label: "Instant signal alerts",
    detail:
      "Quiet, high-signal Telegram notifications triggered only when a role clears your stack and match bar.",
  },
];

export default function HomePage() {
  const router = useRouter();
  const { user, loading } = useAuth();
  const [searchQuery, setSearchQuery] = useState("");
  const [stats, setStats] = useState<PublicStats | null>(null);
  const isSignedIn = Boolean(user);

  useEffect(() => {
    let cancelled = false;
    publicApi
      .stats()
      .then((res) => {
        if (!cancelled) setStats(res);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  function handleSearchSubmit(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = searchQuery.trim();
    router.push(trimmed ? `/search?q=${encodeURIComponent(trimmed)}` : "/search");
  }

  return (
    <PublicShell showHeaderSearch={false}>
      {/* Centered Editorial Hero */}
      <section className="max-w-6xl mx-auto px-4 sm:px-6 pt-14 pb-12 sm:pt-20 sm:pb-16">
        <div className="max-w-3xl mx-auto text-center">
          <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-[var(--signal-soft)] border border-[var(--signal-border)] text-[var(--signal)] text-xs font-medium mb-6">
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--signal)]" aria-hidden="true" />
            {stats
              ? `${stats.active_sources_count.toLocaleString()} Active ATS Sources · 24/7 Monitoring`
              : "24/7 Career Monitoring & Resume Matching Desk"}
          </div>

          <h1 className="text-3xl sm:text-5xl font-semibold text-[var(--ink)] tracking-tight leading-[1.12]">
            Catch the right roles early. Tailor with verified precision.
          </h1>

          <p className="mt-5 text-base sm:text-lg text-[var(--ink-secondary)] leading-relaxed max-w-2xl mx-auto">
            Continuous multi-ATS monitoring for engineering and infrastructure roles—paired with
            explainable resume matching, grounded tailoring, and instant signal alerts.
          </p>

          {/* Unified Pill-Card Search Bar */}
          <form
            onSubmit={handleSearchSubmit}
            className="mt-8 bg-[var(--surface)] border border-[var(--border-strong)] rounded-[var(--radius-lg)] p-1.5 shadow-[var(--shadow-card)] flex flex-col sm:flex-row items-stretch sm:items-center gap-2 max-w-2xl mx-auto"
          >
            <div className="relative flex-1 flex items-center">
              <Search className="w-4 h-4 text-[var(--ink-muted)] ml-3 shrink-0 pointer-events-none" />
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search jobs, companies, or job titles..."
                aria-label="Search jobs, companies, or job titles"
                className="w-full h-10 px-3 text-sm bg-transparent text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:outline-none"
              />
            </div>
            <Button type="submit" variant="primary" className="h-10 px-5 shrink-0">
              Search roles
              <ArrowRight className="w-4 h-4" />
            </Button>
          </form>

          {/* Popular Quick-Filter Chips */}
          <div className="mt-4 flex flex-wrap items-center justify-center gap-2 text-xs">
            <span className="text-[var(--ink-muted)]">Popular:</span>
            {POPULAR_SEARCHES.map((term) => (
              <Link
                key={term}
                href={`/search?q=${encodeURIComponent(term)}`}
                className="px-2.5 py-1 rounded-full bg-[var(--surface)] border border-[var(--border)] text-[var(--ink-secondary)] hover:border-[var(--signal)] hover:text-[var(--signal)] transition-colors"
              >
                {term}
              </Link>
            ))}
          </div>

          {/* Auth & Browse CTAs */}
          <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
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
              {stats ? `Browse ${stats.open_jobs_count.toLocaleString()} open jobs` : "Browse all jobs"}
            </Link>
            <Link href="/browse/companies" className={buttonClasses("ghost", "md")}>
              {stats ? `${stats.active_companies_count.toLocaleString()} companies` : "Companies"}
            </Link>
            <Link href="/browse/titles" className={buttonClasses("ghost", "md")}>
              Job titles
            </Link>
          </div>
        </div>

        {/* 3-Column Highlights Strip */}
        <div className="mt-14 grid grid-cols-1 md:grid-cols-3 gap-5">
          {HIGHLIGHTS.map(({ icon: Icon, label, detail }) => (
            <div
              key={label}
              className="bg-[var(--surface)] rounded-[var(--radius-lg)] p-6 shadow-[var(--shadow-card)] flex flex-col gap-3"
            >
              <div className="w-9 h-9 rounded-[var(--radius-md)] bg-[var(--signal-soft)] border border-[var(--signal-border)] flex items-center justify-center text-[var(--signal)]">
                <Icon className="w-4 h-4" />
              </div>
              <div className="text-base font-semibold text-[var(--ink)]">{label}</div>
              <p className="text-xs sm:text-sm text-[var(--ink-secondary)] leading-relaxed">
                {detail}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Workflow */}
      <section
        id="workflow"
        className="border-t border-[var(--border)] bg-[var(--surface-subtle)]/55 py-16 sm:py-20"
      >
        <div className="max-w-6xl mx-auto px-4 sm:px-6">
          <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-4 mb-10">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-[var(--signal)]">
                Workflow
              </div>
              <h2 className="mt-1.5 text-2xl sm:text-3xl font-semibold text-[var(--ink)]">
                End-to-End Pipeline
              </h2>
            </div>
            <p className="text-sm text-[var(--ink-secondary)] max-w-md">
              From raw ATS detection to a tailored application package in four calm, auditable
              steps.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
            {WORKFLOW_STEPS.map(({ step, title, description, metaLeft, metaRight, icon: Icon }) => (
              <div
                key={step}
                className="bg-[var(--surface)] rounded-[var(--radius-lg)] p-5 shadow-[var(--shadow-card)] flex flex-col justify-between gap-5"
              >
                <div>
                  <div className="flex items-center justify-between gap-2 mb-4">
                    <span className="px-2 py-0.5 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] border border-[var(--border)] font-mono text-xs font-semibold text-[var(--ink-secondary)]">
                      {step}
                    </span>
                    <Icon className="w-4 h-4 text-[var(--ink-muted)]" />
                  </div>
                  <h3 className="text-base font-semibold text-[var(--ink)]">{title}</h3>
                  <p className="mt-2 text-xs sm:text-sm text-[var(--ink-secondary)] leading-relaxed">
                    {description}
                  </p>
                </div>

                <div className="pt-3 border-t border-[var(--border)] flex items-center justify-between text-[11px] font-mono">
                  <span className="text-[var(--ink-muted)]">
                    {step === "01" && stats
                      ? `${stats.active_sources_count.toLocaleString()} sources`
                      : metaLeft}
                  </span>
                  <span className="font-semibold text-[var(--signal)]">{metaRight}</span>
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
