"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import {
  Activity,
  Bell,
  Briefcase,
  Building2,
  Clock,
  FilePlus2,
  FileText,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Radio,
  Send,
  Settings,
  UserCheck,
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

const OUTREACH_NAV_ITEMS = [
  { href: "/outreach/campaigns", label: "Campaigns", icon: Send, exact: false },
  { href: "/outreach/people", label: "Contacts", icon: UserCheck, exact: false },
  { href: "/outreach/inbox", label: "Inbox & Links", icon: Mail, exact: false },
  { href: "/outreach/followups", label: "Follow-ups", icon: Clock, exact: false },
];

const MOBILE_BAR_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/jobs", label: "Jobs", icon: Briefcase },
  { href: "/companies", label: "Companies", icon: Building2 },
  { href: "/resume", label: "Resume", icon: FileText },
];

export function AppShell({
  title,
  subtitle,
  actions,
  tabs,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  tabs?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const outerAuth = useAuth();
  const fallbackAuth = useCurrentUser(outerAuth.provided);
  const auth = outerAuth.provided ? outerAuth : fallbackAuth;
  const { user, isAdmin } = auth;
  const [mobileOpen, setMobileOpen] = useState(false);
  const [pinnedCollapsed, setPinnedCollapsed] = useState(false);
  const [hoverExpanded, setHoverExpanded] = useState(false);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("autojobs_sidebar_collapsed_v1");
      if (saved === "true") setPinnedCollapsed(true);
    } catch {
      /* ignore storage errors */
    }
  }, []);

  function toggleSidebar() {
    setPinnedCollapsed((prev) => {
      const next = !prev;
      if (!next) setHoverExpanded(false);
      try {
        window.localStorage.setItem("autojobs_sidebar_collapsed_v1", String(next));
      } catch {
        /* ignore storage errors */
      }
      return next;
    });
  }

  const sidebarExpanded = !pinnedCollapsed || hoverExpanded;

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
  const isMobilePrimaryRoute = MOBILE_BAR_ITEMS.some((item) =>
    item.href === "/" ? pathname === "/" : pathname === item.href || pathname.startsWith(item.href + "/")
  );

  function renderNavLinks(onNavigate?: () => void, collapsed = false) {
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
            title={collapsed ? label : undefined}
            aria-current={active ? "page" : undefined}
            className={`group relative flex items-center ${
              collapsed ? "justify-center px-2" : "gap-2.5 px-3 hover:translate-x-0.5"
            } py-2 min-h-[36px] rounded-[var(--radius-md)] text-[13px] font-medium transition-[background-color,color,box-shadow,transform] duration-150 ease-[var(--ease-out)] ${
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
              className={`w-4 h-4 shrink-0 transition-transform duration-150 group-hover:scale-105 ${
                active
                  ? "text-[var(--signal)]"
                  : "text-[var(--ink-muted)] group-hover:text-[var(--ink-secondary)]"
              }`}
              aria-hidden="true"
            />
            {!collapsed && <span className="truncate">{label}</span>}
          </Link>
        );
      });

    return (
      <>
        {!collapsed && (
          <div className="px-3 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
            Career Desk
          </div>
        )}
        <div className="space-y-0.5">{renderGroup(visibleNavItems)}</div>
        <div className="pt-4 mt-4 border-t border-[var(--border)]">
          {!collapsed && (
            <div className="px-3 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              Resume Forge
            </div>
          )}
          <div className="space-y-0.5">{renderGroup(FORGE_NAV_ITEMS)}</div>
        </div>
        <div className="pt-4 mt-4 border-t border-[var(--border)]">
          {!collapsed && (
            <div className="px-3 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              Outreach
            </div>
          )}
          <div className="space-y-0.5">{renderGroup(OUTREACH_NAV_ITEMS)}</div>
        </div>
      </>
    );
  }

  return (
    <AuthContext.Provider value={auth}>
      <div className="min-h-screen flex bg-[var(--canvas)] text-[var(--ink)]">
        {/* Unified Warm Stone Desktop Sidebar */}
        <aside
          onMouseEnter={() => {
            if (pinnedCollapsed) setHoverExpanded(true);
          }}
          onMouseLeave={() => {
            if (pinnedCollapsed) setHoverExpanded(false);
          }}
          className={`hidden md:flex md:flex-col bg-[var(--surface-rail)] text-[var(--ink)] shrink-0 sticky top-0 h-screen border-r border-[var(--border)] transition-[width,box-shadow] duration-200 ease-[var(--ease-out)] ${
            sidebarExpanded ? "md:w-[244px]" : "md:w-[68px]"
          } ${pinnedCollapsed && hoverExpanded ? "shadow-[var(--shadow-elevated)] z-30" : ""}`}
        >
          <div
            className={`py-4 border-b border-[var(--border)] flex items-center ${
              sidebarExpanded ? "px-4 justify-between gap-2" : "px-2 justify-center"
            }`}
          >
            <Link
              href="/"
              title={!sidebarExpanded ? "AutoJobs — Career signal monitor" : undefined}
              className="flex items-center gap-2.5 group rounded-[var(--radius-md)] p-1 -m-1 min-w-0 transition-colors duration-150 hover:bg-[var(--surface-rail-hover)]"
            >
              <span className="w-8 h-8 rounded-[var(--radius-md)] bg-[var(--signal)] text-white flex items-center justify-center shrink-0 shadow-[var(--shadow-xs)] transition-transform duration-150 group-hover:scale-105">
                <Radio className="w-4 h-4" />
              </span>
              {sidebarExpanded && (
                <div className="min-w-0">
                  <div className="text-[14px] font-semibold tracking-tight text-[var(--ink)] leading-tight truncate">
                    AutoJobs
                  </div>
                  <div className="text-[11px] text-[var(--ink-muted)] leading-tight mt-0.5 truncate">
                    Career signal monitor
                  </div>
                </div>
              )}
            </Link>
            {sidebarExpanded && (
              <button
                type="button"
                onClick={toggleSidebar}
                aria-label={pinnedCollapsed ? "Pin sidebar open" : "Collapse sidebar"}
                aria-expanded={!pinnedCollapsed}
                title={pinnedCollapsed ? "Pin sidebar open" : "Collapse sidebar"}
                className="p-1.5 rounded-[var(--radius-sm)] text-[var(--ink-muted)] hover:text-[var(--ink)] hover:bg-[var(--surface-rail-hover)] transition-colors duration-150 cursor-pointer shrink-0"
              >
                {pinnedCollapsed ? (
                  <PanelLeftOpen className="w-4 h-4" />
                ) : (
                  <PanelLeftClose className="w-4 h-4" />
                )}
              </button>
            )}
          </div>

          <nav aria-label="Primary navigation" className="flex-1 px-2.5 py-4 overflow-y-auto">
            {renderNavLinks(undefined, !sidebarExpanded)}
          </nav>

          <div
            className={`py-3 border-t border-[var(--border)] flex items-center text-xs ${
              sidebarExpanded ? "px-3.5 justify-between gap-2" : "px-2 justify-center"
            }`}
          >
            <div className="flex items-center gap-2 min-w-0" title={!sidebarExpanded ? `${displayName} (${roleLabel || "Member"})` : undefined}>
              <span
                className="w-6 h-6 rounded-full bg-[var(--surface)] border border-[var(--border-strong)] text-[var(--ink)] font-semibold flex items-center justify-center uppercase shrink-0"
                aria-hidden="true"
              >
                {(user?.username || "U").slice(0, 1)}
              </span>
              {sidebarExpanded && (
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
              )}
            </div>
            {sidebarExpanded && (
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 min-h-[30px] px-2 py-1 rounded-[var(--radius-sm)] text-[var(--ink-muted)] hover:text-[var(--ink)] hover:bg-[var(--surface-rail-hover)] transition-colors duration-150 cursor-pointer shrink-0"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>Sign out</span>
              </button>
            )}
          </div>
        </aside>

        {/* Mobile Bottom Sheet */}
        {mobileOpen && (
          <div
            className="overlay-backdrop fixed inset-0 z-50 md:hidden flex flex-col justify-end bg-black/35 backdrop-blur-[2px]"
            role="dialog"
            aria-modal="true"
            aria-label="Navigation menu"
            onMouseDown={(e) => {
              if (e.target === e.currentTarget) setMobileOpen(false);
            }}
          >
            <div className="drawer-panel-bottom w-full max-h-[85dvh] bg-[var(--surface-rail)] text-[var(--ink)] rounded-t-[20px] border-t border-[var(--border)] shadow-[var(--shadow-elevated)] flex flex-col overflow-hidden pb-[env(safe-area-inset-bottom)]">
              <div className="pt-2.5 pb-1 flex justify-center shrink-0" aria-hidden="true">
                <span className="w-9 h-1 rounded-full bg-[var(--border-strong)]" />
              </div>
              <div className="px-4 py-2.5 border-b border-[var(--border)] flex items-center justify-between shrink-0">
                <div className="flex items-center gap-2.5">
                  <span className="w-7 h-7 rounded-[var(--radius-sm)] bg-[var(--signal)] text-white flex items-center justify-center shadow-[var(--shadow-xs)]">
                    <Radio className="w-3.5 h-3.5" />
                  </span>
                  <div className="leading-tight">
                    <span className="font-semibold text-[var(--ink)] text-sm block">AutoJobs</span>
                    <span className="text-[11px] text-[var(--ink-muted)] block">
                      Career signal monitor
                    </span>
                  </div>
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
              <nav aria-label="Mobile navigation" className="flex-1 px-3 py-3.5 overflow-y-auto">
                {renderNavLinks(() => setMobileOpen(false))}
              </nav>
              <div className="px-4 py-3 border-t border-[var(--border)] bg-[var(--surface)]/65 flex items-center justify-between gap-2 text-xs text-[var(--ink-secondary)] shrink-0">
                <div className="flex items-center gap-2 min-w-0">
                  <span
                    className="w-6 h-6 rounded-full bg-[var(--surface)] border border-[var(--border-strong)] text-[var(--ink)] font-semibold flex items-center justify-center uppercase shrink-0"
                    aria-hidden="true"
                  >
                    {(user?.username || "U").slice(0, 1)}
                  </span>
                  <span className="font-medium truncate">
                    {displayName}
                    {roleLabel ? ` · ${roleLabel}` : ""}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1.5 min-h-[34px] px-2.5 rounded-[var(--radius-sm)] text-[var(--ink)] hover:bg-[var(--surface-rail-hover)] cursor-pointer shrink-0"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  Sign out
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Main Content */}
        <div className="flex-1 flex flex-col min-w-0">
          <header
            className={`sticky top-0 z-30 bg-[var(--canvas)]/90 backdrop-blur-md border-b border-[var(--border)] px-4 sm:px-8 ${
              tabs ? "pt-3.5 pb-0" : "py-3.5"
            }`}
          >
            <div className="max-w-7xl w-full mx-auto flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3 flex-1 min-w-0">
                <button
                  type="button"
                  onClick={() => setMobileOpen(true)}
                  aria-expanded={mobileOpen}
                  aria-label="Open navigation menu"
                  className="md:hidden min-w-[40px] min-h-[40px] flex items-center justify-center -ml-1.5 rounded-[var(--radius-md)] text-[var(--ink-secondary)] hover:bg-[var(--surface-subtle)] cursor-pointer"
                >
                  <Menu className="w-5 h-5" />
                </button>
                <div className="flex-1 min-w-0 w-full">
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
            {tabs && (
              <div className="max-w-7xl w-full mx-auto mt-3">{tabs}</div>
            )}
          </header>

          <main className="flex-1 p-4 pb-24 sm:p-8 md:pb-8 max-w-7xl w-full mx-auto min-w-0">
            {children}
          </main>

          {/* Mobile Bottom Navbar */}
          <nav
            aria-label="Mobile bottom navigation"
            className="md:hidden fixed bottom-0 inset-x-0 z-40 bg-[var(--surface)]/95 backdrop-blur-md border-t border-[var(--border)] shadow-[0_-4px_16px_rgba(20,22,25,0.06)] pb-[env(safe-area-inset-bottom)]"
          >
            <div className="grid grid-cols-5 h-15 px-1">
              {MOBILE_BAR_ITEMS.map(({ href, label, icon: Icon }) => {
                const active =
                  href === "/"
                    ? pathname === "/"
                    : pathname === href || pathname.startsWith(href + "/");
                return (
                  <Link
                    key={href}
                    href={href}
                    aria-current={active ? "page" : undefined}
                    className={`relative flex flex-col items-center justify-center gap-1 rounded-[var(--radius-md)] text-[11px] font-medium transition-colors duration-150 ${
                      active
                        ? "text-[var(--signal)] font-semibold"
                        : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
                    }`}
                  >
                    {active && (
                      <span
                        className="absolute top-0 inset-x-4 h-[2.5px] rounded-b-full bg-[var(--signal)]"
                        aria-hidden="true"
                      />
                    )}
                    <Icon className="w-4 h-4 shrink-0" aria-hidden="true" />
                    <span className="truncate max-w-full px-1">{label}</span>
                  </Link>
                );
              })}
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                aria-expanded={mobileOpen}
                aria-label="More navigation options"
                className={`relative flex flex-col items-center justify-center gap-1 rounded-[var(--radius-md)] text-[11px] font-medium cursor-pointer transition-colors duration-150 ${
                  mobileOpen || !isMobilePrimaryRoute
                    ? "text-[var(--signal)] font-semibold"
                    : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
                }`}
              >
                {!isMobilePrimaryRoute && (
                  <span
                    className="absolute top-2 right-4 w-1.5 h-1.5 rounded-full bg-[var(--signal)]"
                    aria-hidden="true"
                  />
                )}
                <Menu className="w-4 h-4 shrink-0" aria-hidden="true" />
                <span>More</span>
              </button>
            </div>
          </nav>
        </div>
      </div>
    </AuthContext.Provider>
  );
}
