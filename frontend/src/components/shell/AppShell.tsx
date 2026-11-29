"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Bell,
  Briefcase,
  Building2,
  FilePlus2,
  FileText,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  Menu,
  Radio,
  Settings,
  Users,
  X,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { AuthContext, useAuth, useCurrentUser } from "@/lib/auth";

const BASE_NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard, adminOnly: false },
  { href: "/jobs", label: "Jobs", icon: Briefcase, adminOnly: false },
  { href: "/companies", label: "Companies", icon: Building2, adminOnly: false },
  { href: "/resume", label: "Resume Profile", icon: FileText, adminOnly: false },
  { href: "/monitoring", label: "Monitoring", icon: Activity, adminOnly: true },
  { href: "/notifications", label: "Notifications", icon: Bell, adminOnly: false },
  { href: "/users", label: "Users", icon: Users, adminOnly: true },
  { href: "/settings", label: "Settings", icon: Settings, adminOnly: false },
];

const FORGE_NAV_ITEMS = [
  { href: "/tailor/new", label: "New Tailoring", icon: FilePlus2, exact: false },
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
  const outerAuth = useAuth();
  const fallbackAuth = useCurrentUser(outerAuth.provided);
  const auth = outerAuth.provided ? outerAuth : fallbackAuth;
  const { user, isAdmin } = auth;
  const [mobileOpen, setMobileOpen] = useState(false);

  const visibleNavItems = useMemo(
    () => BASE_NAV_ITEMS.filter((item) => !item.adminOnly || isAdmin),
    [isAdmin]
  );

  useEffect(() => {
    if (!mobileOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") setMobileOpen(false);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = prevOverflow;
    };
  }, [mobileOpen]);

  async function handleLogout() {
    await apiFetch("/api/v1/auth/logout", { method: "POST" }).catch(() => {});
    router.push("/login");
  }

  const displayName = user ? user.full_name || user.username : "Account";
  const roleLabel = user ? (isAdmin ? "Admin" : "Member") : "";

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
            className={`group relative flex items-center gap-2.5 px-3 py-2 min-h-[36px] rounded-[var(--radius-md)] text-[13px] font-medium transition-[background-color,color,box-shadow] duration-150 ease-[var(--ease-out)] ${
              active
                ? "bg-[var(--surface-rail-active)] text-[var(--ink)] shadow-[var(--shadow-xs)]"
                : "text-[var(--ink-secondary)] hover:bg-[var(--surface-rail-hover)] hover:text-[var(--ink)]"
            }`}
          >
            {active && (
              <span
                className="absolute left-0 top-2 bottom-2 w-[3px] rounded-r-full bg-[var(--signal)]"
                aria-hidden="true"
              />
            )}
            <Icon
              className={`w-4 h-4 shrink-0 transition-colors duration-150 ${
                active
                  ? "text-[var(--signal)]"
                  : "text-[var(--ink-muted)] group-hover:text-[var(--ink-secondary)]"
              }`}
              aria-hidden="true"
            />
            <span className="truncate">{label}</span>
          </Link>
        );
      });

    return (
      <>
        <div className="px-3 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
          Career Desk
        </div>
        <div className="space-y-0.5">{renderGroup(visibleNavItems)}</div>
        <div className="pt-4 mt-4 border-t border-[var(--border)]">
          <div className="px-3 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
            Resume Forge
          </div>
          <div className="space-y-0.5">{renderGroup(FORGE_NAV_ITEMS)}</div>
        </div>
      </>
    );
  }

  return (
    <AuthContext.Provider value={auth}>
      <div className="min-h-screen flex bg-[var(--canvas)] text-[var(--ink)]">
        {/* Unified Warm Stone Desktop Sidebar */}
        <aside className="hidden md:flex md:w-[244px] md:flex-col bg-[var(--surface-rail)] text-[var(--ink)] shrink-0 sticky top-0 h-screen border-r border-[var(--border)]">
          <div className="px-4 py-4 border-b border-[var(--border)]">
            <Link href="/" className="flex items-center gap-2.5 group rounded-[var(--radius-md)] p-1 -m-1">
              <span className="w-8 h-8 rounded-[var(--radius-md)] bg-[var(--signal)] text-white flex items-center justify-center shrink-0 shadow-[var(--shadow-xs)]">
                <Radio className="w-4 h-4" />
              </span>
              <div className="min-w-0">
                <div className="text-[14px] font-semibold tracking-tight text-[var(--ink)] leading-tight">
                  AutoJobs
                </div>
                <div className="text-[11px] text-[var(--ink-muted)] leading-tight mt-0.5">
                  Career signal monitor
                </div>
              </div>
            </Link>
          </div>

          <nav aria-label="Primary navigation" className="flex-1 px-3 py-4 overflow-y-auto">
            {renderNavLinks()}
          </nav>

          <div className="px-3.5 py-3 border-t border-[var(--border)] flex items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2 min-w-0">
              <span
                className="w-6 h-6 rounded-full bg-[var(--surface)] border border-[var(--border-strong)] text-[var(--ink)] font-semibold flex items-center justify-center uppercase shrink-0"
                aria-hidden="true"
              >
                {(user?.username || "U").slice(0, 1)}
              </span>
              <div className="min-w-0">
                <div className="text-[var(--ink-secondary)] font-medium truncate leading-tight">
                  {displayName}
                </div>
                {roleLabel && (
                  <div className="text-[10px] text-[var(--ink-muted)] leading-tight">
                    {roleLabel}
                  </div>
                )}
              </div>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 min-h-[30px] px-2 py-1 rounded-[var(--radius-sm)] text-[var(--ink-muted)] hover:text-[var(--ink)] hover:bg-[var(--surface-rail-hover)] transition-colors duration-150 cursor-pointer shrink-0"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span>Sign out</span>
            </button>
          </div>
        </aside>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div
            className="overlay-backdrop fixed inset-0 z-50 md:hidden flex"
            role="dialog"
            aria-modal="true"
            aria-label="Navigation menu"
          >
            <div className="drawer-panel-left w-[268px] max-w-[82vw] bg-[var(--surface-rail)] text-[var(--ink)] flex flex-col shadow-[var(--shadow-elevated)] border-r border-[var(--border)]">
              <div className="px-4 py-3.5 border-b border-[var(--border)] flex items-center justify-between">
                <div className="flex items-center gap-2.5">
                  <span className="w-7 h-7 rounded-[var(--radius-sm)] bg-[var(--signal)] text-white flex items-center justify-center">
                    <Radio className="w-3.5 h-3.5" />
                  </span>
                  <span className="font-semibold text-[var(--ink)] text-sm">AutoJobs</span>
                </div>
                <button
                  type="button"
                  onClick={() => setMobileOpen(false)}
                  aria-label="Close navigation menu"
                  className="min-w-[36px] min-h-[36px] flex items-center justify-center rounded-[var(--radius-sm)] text-[var(--ink-muted)] hover:text-[var(--ink)] hover:bg-[var(--surface-rail-hover)] cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <nav aria-label="Mobile navigation" className="flex-1 px-3 py-4 overflow-y-auto">
                {renderNavLinks(() => setMobileOpen(false))}
              </nav>
              <div className="px-4 py-3 border-t border-[var(--border)] flex items-center justify-between text-xs text-[var(--ink-secondary)]">
                <span className="font-medium truncate">
                  {displayName}
                  {roleLabel ? ` · ${roleLabel}` : ""}
                </span>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1.5 min-h-[34px] px-2 text-[var(--ink)] cursor-pointer shrink-0"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  Sign out
                </button>
              </div>
            </div>
            <button
              type="button"
              aria-label="Dismiss menu backdrop"
              className="flex-1 bg-black/35 backdrop-blur-[2px] cursor-default"
              onClick={() => setMobileOpen(false)}
            />
          </div>
        )}

        {/* Main Content */}
        <div className="flex-1 flex flex-col min-w-0">
          <header className="sticky top-0 z-30 bg-[var(--canvas)]/90 backdrop-blur-md border-b border-[var(--border)] px-4 sm:px-8 py-3.5">
            <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <button
                  type="button"
                  onClick={() => setMobileOpen(true)}
                  aria-expanded={mobileOpen}
                  aria-label="Open navigation menu"
                  className="md:hidden min-w-[40px] min-h-[40px] flex items-center justify-center -ml-1.5 rounded-[var(--radius-md)] text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)] cursor-pointer"
                >
                  <Menu className="w-5 h-5" />
                </button>
                <div className="min-w-0">
                  <h1 className="text-lg sm:text-[21px] font-semibold text-[var(--ink)] leading-snug truncate">
                    {title}
                  </h1>
                  {subtitle && (
                    <p className="text-xs sm:text-[13px] text-[var(--ink-muted)] truncate mt-0.5">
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
    </AuthContext.Provider>
  );
}
