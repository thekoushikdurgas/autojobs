"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Activity,
  Bell,
  Briefcase,
  Building2,
  FileCode2,
  FilePlus2,
  FileText,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  Menu,
  Radio,
  Settings,
  UserCheck,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { AdminUser } from "@/lib/types";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/jobs", label: "Jobs", icon: Briefcase },
  { href: "/companies", label: "Companies", icon: Building2 },
  { href: "/resume", label: "Resume Profile", icon: FileText },
  { href: "/monitoring", label: "Monitoring", icon: Activity },
  { href: "/notifications", label: "Notifications", icon: Bell },
  { href: "/settings", label: "Settings", icon: Settings },
];

const FORGE_NAV_ITEMS = [
  { href: "/tailor", label: "Forge Dashboard", icon: FileCode2, exact: true },
  { href: "/tailor/new", label: "New Tailoring", icon: FilePlus2, exact: false },
  { href: "/tailor/profiles", label: "Verified Profiles", icon: UserCheck, exact: false },
  { href: "/tailor/history", label: "Tailored Runs", icon: FolderKanban, exact: false },
];

export function AppShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [admin, setAdmin] = useState<AdminUser | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    apiFetch<AdminUser>("/api/v1/auth/me")
      .then(setAdmin)
      .catch(() => {
        /* 401 handler redirects to /login */
      });
  }, []);

  useEffect(() => {
    if (!mobileOpen) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") setMobileOpen(false);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileOpen]);

  async function handleLogout() {
    await apiFetch("/api/v1/auth/logout", { method: "POST" }).catch(() => {});
    router.push("/login");
  }

  function renderNavLinks(onNavigate?: () => void) {
    const renderGroup = (
      items: Array<{ href: string; label: string; icon: typeof LayoutDashboard; exact?: boolean }>
    ) =>
      items.map(({ href, label, icon: Icon, exact }) => {
        const active =
          href === "/" || exact
            ? pathname === href
            : pathname === href ||
              pathname.startsWith(href + "/") ||
              (href === "/tailor/history" && pathname.startsWith("/tailor/runs/"));
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={`group relative flex items-center gap-3 px-3 py-2 rounded-[var(--radius-md)] text-sm font-medium transition-[background-color,color] duration-150 ${
              active
                ? "bg-[var(--surface-sidebar-hover)] text-[var(--ink-on-dark)]"
                : "text-[var(--ink-on-dark-muted)] hover:bg-[var(--surface-sidebar-hover)]/70 hover:text-[var(--ink-on-dark)]"
            }`}
          >
            {active && (
              <span
                className="absolute left-0 top-1.5 bottom-1.5 w-1 rounded-r-full bg-[#2dd4bf]"
                aria-hidden="true"
              />
            )}
            <Icon
              className={`w-4 h-4 shrink-0 ${
                active ? "text-[#2dd4bf]" : "text-[var(--ink-on-dark-muted)] group-hover:text-[var(--ink-on-dark)]"
              }`}
            />
            <span className="truncate">{label}</span>
          </Link>
        );
      });

    return (
      <>
        <div className="space-y-1">{renderGroup(NAV_ITEMS)}</div>
        <div className="pt-4 mt-4 border-t border-[var(--surface-sidebar-border)]">
          <div className="px-3 mb-2 text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-on-dark-muted)]">
            Resume Forge
          </div>
          <div className="space-y-1">{renderGroup(FORGE_NAV_ITEMS)}</div>
        </div>
      </>
    );
  }

  return (
    <div className="min-h-screen flex bg-[var(--canvas)] text-[var(--ink)]">
      {/* Desktop Sidebar */}
      <aside className="hidden md:flex md:w-[248px] md:flex-col bg-[var(--surface-sidebar)] text-[var(--ink-on-dark)] shrink-0 sticky top-0 h-screen border-r border-[var(--surface-sidebar-border)]">
        <div className="px-5 py-5 border-b border-[var(--surface-sidebar-border)]">
          <Link href="/" className="flex items-center gap-2.5 group">
            <span className="w-8 h-8 rounded-[var(--radius-md)] bg-[var(--signal)] text-white flex items-center justify-center shrink-0">
              <Radio className="w-4 h-4" />
            </span>
            <div className="min-w-0">
              <div className="text-[15px] font-semibold tracking-tight text-white leading-tight">
                AutoJobs
              </div>
              <div className="text-[11px] text-[var(--ink-on-dark-muted)] leading-tight mt-0.5">
                Career signal monitor
              </div>
            </div>
          </Link>
        </div>

        <nav aria-label="Primary navigation" className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {renderNavLinks()}
        </nav>

        <div className="px-4 py-3.5 border-t border-[var(--surface-sidebar-border)] flex items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-2 min-w-0">
            <span
              className="w-6 h-6 rounded-full bg-[var(--surface-sidebar-hover)] border border-[var(--surface-sidebar-border)] text-[var(--ink-on-dark)] font-semibold flex items-center justify-center uppercase shrink-0"
              aria-hidden="true"
            >
              {(admin?.username || "A").slice(0, 1)}
            </span>
            <span className="text-[var(--ink-on-dark-muted)] truncate">
              {admin ? admin.username : "Admin"}
            </span>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 px-2 py-1 rounded-[var(--radius-sm)] text-[var(--ink-on-dark-muted)] hover:text-white hover:bg-[var(--surface-sidebar-hover)] transition-colors duration-150 cursor-pointer shrink-0"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden flex" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div className="w-[264px] max-w-[82vw] bg-[var(--surface-sidebar)] text-[var(--ink-on-dark)] flex flex-col shadow-2xl">
            <div className="px-5 py-4 border-b border-[var(--surface-sidebar-border)] flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <span className="w-7 h-7 rounded-[var(--radius-sm)] bg-[var(--signal)] text-white flex items-center justify-center">
                  <Radio className="w-3.5 h-3.5" />
                </span>
                <span className="font-semibold text-white text-sm">AutoJobs</span>
              </div>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close navigation menu"
                className="p-1.5 rounded-[var(--radius-sm)] text-[var(--ink-on-dark-muted)] hover:text-white hover:bg-[var(--surface-sidebar-hover)] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <nav aria-label="Mobile navigation" className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
              {renderNavLinks(() => setMobileOpen(false))}
            </nav>
            <div className="px-4 py-3.5 border-t border-[var(--surface-sidebar-border)] flex items-center justify-between text-xs text-[var(--ink-on-dark-muted)]">
              <span>{admin ? admin.username : "Admin"}</span>
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 text-[var(--ink-on-dark)] cursor-pointer"
              >
                <LogOut className="w-3.5 h-3.5" />
                Sign out
              </button>
            </div>
          </div>
          <button
            type="button"
            aria-label="Dismiss menu backdrop"
            className="flex-1 bg-black/45 backdrop-blur-[2px] cursor-default"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 bg-[var(--surface)]/92 backdrop-blur-md border-b border-[var(--border)] px-4 sm:px-8 py-4">
          <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                aria-expanded={mobileOpen}
                aria-label="Open navigation menu"
                className="md:hidden p-2 -ml-1 rounded-[var(--radius-md)] text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)] cursor-pointer"
              >
                <Menu className="w-5 h-5" />
              </button>
              <div className="min-w-0">
                <h1 className="text-lg sm:text-[22px] font-semibold text-[var(--ink)] leading-snug truncate">
                  {title}
                </h1>
                {subtitle && (
                  <p className="text-xs sm:text-sm text-[var(--ink-muted)] truncate mt-0.5">
                    {subtitle}
                  </p>
                )}
              </div>
            </div>
            {actions && (
              <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-8 max-w-7xl w-full mx-auto min-w-0">
          {children}
        </main>
      </div>
    </div>
  );
}
