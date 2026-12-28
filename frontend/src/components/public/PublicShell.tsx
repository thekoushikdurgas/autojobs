"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight, LayoutDashboard, Lock, Radio, Search } from "lucide-react";
import { buttonClasses } from "@/components/ui/primitives";
import { useAuth } from "@/lib/auth";

const PUBLIC_NAV = [
  { href: "/search", label: "Search" },
  { href: "/browse/jobs", label: "Jobs" },
  { href: "/browse/companies", label: "Companies" },
  { href: "/browse/titles", label: "Job Titles" },
];

export function PublicShell({
  children,
  showHeaderSearch = false,
  initialQuery = "",
}: {
  children: React.ReactNode;
  showHeaderSearch?: boolean;
  initialQuery?: string;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading } = useAuth();
  const [query, setQuery] = useState(initialQuery);
  const isSignedIn = Boolean(user);

  function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = query.trim();
    router.push(trimmed ? `/search?q=${encodeURIComponent(trimmed)}` : "/search");
  }

  return (
    <div className="min-h-screen flex flex-col bg-[var(--canvas)] text-[var(--ink)]">
      <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--canvas)]/92 backdrop-blur-md">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <Link
            href="/"
            className="flex items-center gap-2.5 group rounded-[var(--radius-md)] shrink-0"
          >
            <Image
              src="/logo.png"
              alt="InfraHireJobs logo"
              width={34}
              height={34}
              className="w-8.5 h-8.5 rounded-[var(--radius-md)] object-cover shadow-[var(--shadow-xs)] transition-transform duration-150 group-hover:scale-105"
            />
            <div className="leading-tight flex items-baseline gap-2">
              <span className="text-[15px] font-semibold tracking-[-0.02em] text-[var(--ink)]">
                InfraHireJobs
              </span>
              <span className="text-[11px] font-mono text-[var(--ink-muted)] hidden sm:inline">
                infrahirejobs.co
              </span>
            </div>
          </Link>

          <nav aria-label="Public navigation" className="hidden md:flex items-center gap-6 text-[13px]">
            {PUBLIC_NAV.map(({ href, label }) => {
              const active = pathname === href || pathname?.startsWith(href + "/");
              return (
                <Link
                  key={href}
                  href={href}
                  className={`py-1 border-b-2 transition-colors ${
                    active
                      ? "font-semibold text-[var(--signal)] border-[var(--signal)]"
                      : "font-medium text-[var(--ink-secondary)] border-transparent hover:text-[var(--ink)]"
                  }`}
                >
                  {label}
                </Link>
              );
            })}
          </nav>

          {showHeaderSearch && (
            <form onSubmit={handleSearch} className="hidden lg:flex items-center relative w-64">
              <Search className="w-3.5 h-3.5 text-[var(--ink-muted)] absolute left-3 pointer-events-none" />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search jobs, companies, titles..."
                aria-label="Search jobs, companies, or job titles"
                className="w-full h-9 pl-8 pr-3 text-xs rounded-[var(--radius-md)] bg-[var(--surface)] border border-[var(--border)] text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:outline-none focus:border-[var(--signal)]"
              />
            </form>
          )}

          <div className="flex items-center gap-2 shrink-0">
            {!loading && isSignedIn ? (
              <Link href="/dashboard" className={buttonClasses("primary", "sm")}>
                <LayoutDashboard className="w-4 h-4" />
                Go to Dashboard
              </Link>
            ) : (
              <>
                <Link href="/login" className={buttonClasses("secondary", "sm")}>
                  <Lock className="w-3.5 h-3.5" />
                  Sign in
                </Link>
                <Link href="/register" className={buttonClasses("primary", "sm")}>
                  Get started
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </>
            )}
          </div>
        </div>
        {/* Mobile navigation strip */}
        <nav
          aria-label="Mobile navigation"
          className="md:hidden border-t border-[var(--border)] px-4 py-2 flex items-center gap-4 overflow-x-auto text-xs"
        >
          {PUBLIC_NAV.map(({ href, label }) => {
            const active = pathname === href || pathname?.startsWith(href + "/");
            return (
              <Link
                key={href}
                href={href}
                className={`whitespace-nowrap py-0.5 transition-colors ${
                  active
                    ? "font-semibold text-[var(--signal)]"
                    : "font-medium text-[var(--ink-secondary)] hover:text-[var(--ink)]"
                }`}
              >
                {label}
              </Link>
            );
          })}
        </nav>
      </header>

      <main className="flex-1">{children}</main>

      <footer className="border-t border-[var(--border)] bg-[var(--surface-subtle)]/40 mt-14">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-7 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-[var(--ink-muted)]">
          <div className="flex items-center gap-2">
            <Radio className="w-3.5 h-3.5 text-[var(--signal)] shrink-0" />
            <span className="font-semibold text-[var(--ink-secondary)]">InfraHireJobs</span>
            <span>(infrahirejobs.co) — Career Monitoring &amp; Matching Desk</span>
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <Link href="/search" className="hover:text-[var(--ink)] transition-colors">
              Search
            </Link>
            <Link href="/browse/jobs" className="hover:text-[var(--ink)] transition-colors">
              Jobs
            </Link>
            <Link href="/browse/companies" className="hover:text-[var(--ink)] transition-colors">
              Companies
            </Link>
            <Link href="/browse/titles" className="hover:text-[var(--ink)] transition-colors">
              Job Titles
            </Link>
            <Link href="/login" className="hover:text-[var(--ink)] transition-colors">
              Sign in
            </Link>
            <Link href="/dashboard" className="hover:text-[var(--ink)] transition-colors">
              Dashboard
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
