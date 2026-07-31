"use client";

import { useEffect } from "react";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  Radio,
  User,
  Users,
  ListOrdered,
  PhoneOutgoing,
  Tag,
  Heart,
  FileText,
  LayoutPanelTop,
  Target,
  Trophy,
  BarChart2,
  TrendingUp,
  Bot,
  Monitor,
  Settings,
  ChevronLeft,
  ChevronDown,
  Plug,
  Building2,
  BookOpen,
  UserCog,
  Activity,
  LogOut,
  LineChart,
  Shield,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { BrandLogo } from "@/components/brand/BrandLogo";
import { useAuthStore } from "@/stores/authStore";
import { useTenantStore } from "@/stores/tenantStore";
import { useUiStore } from "@/stores/uiStore";
import { useLocalStorage } from "@/hooks/useLocalStorage";
import { isSimulationEnabled } from "@/lib/featureFlags";

const OVERVIEW_LINK = { href: "/dashboard", label: "Overview", icon: LayoutDashboard };

const ANALYTICS_NAV = [
  { href: "/dashboard/realtime", label: "Live Operations", icon: Radio },
  { href: "/dashboard/agents", label: "Agents", icon: Users },
  { href: "/dashboard/queues", label: "Queues", icon: ListOrdered },
  { href: "/dashboard/outbound", label: "Outbound", icon: PhoneOutgoing },
  { href: "/dashboard/dispositions", label: "Dispositions", icon: Tag },
  { href: "/dashboard/customer-experience", label: "Customer Experience", icon: Heart },
  { href: "/dashboard/reports", label: "Report Builder", icon: FileText },
  { href: "/dashboard/dashboard-builder", label: "Dashboard Builder", icon: LayoutPanelTop },
  { href: "/dashboard/ai-query", label: "AI Assistant", icon: Bot },
];

const DASHBOARD_LINKS = [
  { href: "/dashboards/queue-health", label: "Queue Health Monitor", icon: Activity },
  { href: "/dashboards/agent-state", label: "Agent State Board", icon: Users },
  { href: "/dashboards/service-level", label: "Service Level", icon: Target },
  { href: "/dashboards/leaderboard", label: "Team Leaderboard", icon: Trophy },
  { href: "/dashboards/volume-capacity", label: "Volume and Capacity", icon: BarChart2 },
  { href: "/dashboards/campaign-dialler", label: "Campaign Dialler", icon: PhoneOutgoing },
  { href: "/dashboards/outbound-performance", label: "Outbound Performance", icon: TrendingUp },
];

const WALLBOARD_LINK = { href: "/wallboard", label: "Wallboard", icon: Monitor };

const SUPERVISOR_ROLES = new Set(["admin", "supervisor", "analyst"]);

const ADMIN_LINKS = [
  { href: "/admin/connectors", label: "Connectors", icon: Plug },
  { href: "/admin/dispositions", label: "Disposition Codes", icon: Tag },
  { href: "/admin/users", label: "Users", icon: UserCog },
  { href: "/admin/business-units", label: "Business Units", icon: Building2 },
  { href: "/admin/settings", label: "Platform Settings", icon: Settings },
  ...(isSimulationEnabled()
    ? [{ href: "/admin/simulation", label: "Simulation", icon: Activity }]
    : []),
];

type NavItem = {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
};

function isActivePath(pathname: string, href: string): boolean {
  return pathname === href || (href !== "/dashboard" && pathname.startsWith(href));
}

function sectionHasActivePath(pathname: string, items: NavItem[], extraHrefs: string[] = []): boolean {
  return (
    items.some((item) => isActivePath(pathname, item.href)) ||
    extraHrefs.some((href) => isActivePath(pathname, href))
  );
}

function NavLink({
  href,
  label,
  icon: Icon,
  collapsed,
  external,
  onNavigate,
}: {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  collapsed: boolean;
  external?: boolean;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  const active = isActivePath(pathname, href);

  const className = cn(active ? "nav-item-active" : "nav-item-inactive", collapsed && "justify-center px-2");

  const content = (
    <>
      <Icon className={cn("h-[18px] w-[18px] shrink-0", active && "text-accent")} aria-hidden />
      {!collapsed && <span className="truncate">{label}</span>}
      {active && !collapsed && <span className="ml-auto h-1.5 w-1.5 rounded-full bg-accent" aria-hidden />}
    </>
  );

  if (external) {
    return (
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        className={className}
        aria-label={label}
        onClick={onNavigate}
      >
        {content}
      </a>
    );
  }

  // Native anchors bypass Next.js Link interception so navigation still works
  // if the client router is busy (e.g. slicer URL sync via router.replace).
  return (
    <a
      href={href}
      className={className}
      aria-current={active ? "page" : undefined}
      aria-label={label}
      onClick={onNavigate}
    >
      {content}
    </a>
  );
}

function CollapsibleNavSection({
  id,
  title,
  icon: Icon,
  sidebarCollapsed,
  expanded,
  onToggle,
  children,
}: {
  id: string;
  title: string;
  icon: React.ComponentType<{ className?: string }>;
  sidebarCollapsed: boolean;
  expanded: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}) {
  if (sidebarCollapsed) {
    return <div className="space-y-1">{children}</div>;
  }

  return (
    <div className="mt-4 border-t border-white/10 pt-4">
      <button
        type="button"
        onClick={onToggle}
        className="mb-1 flex w-full items-center gap-2 rounded-lg px-3 py-1.5 text-[10px] font-semibold uppercase tracking-widest text-slate-500 transition hover:bg-white/5 hover:text-slate-300"
        aria-expanded={expanded}
        aria-controls={`nav-section-${id}`}
      >
        <Icon className="h-3 w-3 shrink-0" aria-hidden />
        <span className="flex-1 text-left">{title}</span>
        <ChevronDown
          className={cn("h-3.5 w-3.5 shrink-0 transition-transform duration-200", expanded && "rotate-180")}
          aria-hidden
        />
      </button>
      {expanded ? (
        <div id={`nav-section-${id}`} className="space-y-1">
          {children}
        </div>
      ) : null}
    </div>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const user = useAuthStore((s) => s.user);
  const tenant = useTenantStore((s) => s.tenant);
  const sidebarOpen = useUiStore((s) => s.sidebarOpen);
  const toggleSidebar = useUiStore((s) => s.toggleSidebar);
  const setSidebarOpen = useUiStore((s) => s.setSidebarOpen);
  const logout = useAuthStore((s) => s.logout);
  const isAdmin = user?.role === "admin";
  const showDashboards = Boolean(user?.role && SUPERVISOR_ROLES.has(user.role));

  const closeMobileNav = () => {
    if (typeof window !== "undefined" && window.matchMedia("(max-width: 1023px)").matches) {
      setSidebarOpen(false);
    }
  };

  const [analyticsExpanded, setAnalyticsExpanded] = useLocalStorage("ccpulse_nav_analytics_expanded", true);
  const [dashboardsExpanded, setDashboardsExpanded] = useLocalStorage("ccpulse_nav_dashboards_expanded", true);
  const [adminExpanded, setAdminExpanded] = useLocalStorage("ccpulse_nav_admin_expanded", true);

  useEffect(() => {
    if (sectionHasActivePath(pathname, ANALYTICS_NAV)) {
      setAnalyticsExpanded(true);
    }
    if (sectionHasActivePath(pathname, DASHBOARD_LINKS, [WALLBOARD_LINK.href])) {
      setDashboardsExpanded(true);
    }
    if (sectionHasActivePath(pathname, ADMIN_LINKS)) {
      setAdminExpanded(true);
    }
  }, [pathname, setAnalyticsExpanded, setDashboardsExpanded, setAdminExpanded]);

  return (
    <>
      {sidebarOpen ? (
        <button
          type="button"
          className="fixed inset-0 z-[90] bg-black/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-label="Close navigation menu"
        />
      ) : null}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-[100] flex h-screen max-h-screen flex-col overflow-hidden bg-sidebar-gradient text-slate-200 shadow-nav transition-[transform,width] duration-300",
          "w-64",
          sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
          sidebarOpen ? "lg:w-64" : "lg:w-[72px]"
        )}
        aria-label="Main navigation"
      >
      <div className="border-b border-white/10 p-3">
        <div className={cn("flex gap-2", sidebarOpen ? "items-start" : "flex-col items-center")}>
          <div className={cn("min-w-0", sidebarOpen ? "flex-1 space-y-2" : "w-full")}>
            <BrandLogo
              href="/dashboard"
              variant={sidebarOpen ? "full" : "mark"}
              className={sidebarOpen ? undefined : "mx-auto"}
              priority
            />
            {sidebarOpen && (
              <p className="truncate text-xs text-slate-400">{tenant?.name ?? "Your Centre"}</p>
            )}
          </div>
          <button
            type="button"
            onClick={toggleSidebar}
            className={cn(
              "shrink-0 rounded-lg p-1.5 text-slate-400 transition hover:bg-white/10 hover:text-white",
              !sidebarOpen && "w-full flex justify-center"
            )}
            aria-label={sidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
          >
            <ChevronLeft className={cn("h-4 w-4 transition-transform duration-300", !sidebarOpen && "rotate-180")} />
          </button>
        </div>
      </div>

      <nav className="scrollbar-thin flex-1 space-y-1 overflow-y-auto overscroll-y-contain p-3">
        {user?.role === "agent" && (
          <NavLink
            href="/dashboard/my-performance"
            label="My Performance"
            icon={User}
            collapsed={!sidebarOpen}
            onNavigate={closeMobileNav}
          />
        )}
        <NavLink {...OVERVIEW_LINK} collapsed={!sidebarOpen} onNavigate={closeMobileNav} />

        <CollapsibleNavSection
          id="analytics"
          title="Analytics"
          icon={LineChart}
          sidebarCollapsed={!sidebarOpen}
          expanded={analyticsExpanded}
          onToggle={() => setAnalyticsExpanded((prev) => !prev)}
        >
          {ANALYTICS_NAV.map((item) => (
            <NavLink key={item.href} {...item} collapsed={!sidebarOpen} onNavigate={closeMobileNav} />
          ))}
        </CollapsibleNavSection>

        {showDashboards && (
          <CollapsibleNavSection
            id="dashboards"
            title="Dashboards"
            icon={LayoutDashboard}
            sidebarCollapsed={!sidebarOpen}
            expanded={dashboardsExpanded}
            onToggle={() => setDashboardsExpanded((prev) => !prev)}
          >
            {DASHBOARD_LINKS.map((item) => (
              <NavLink key={item.href} {...item} external collapsed={!sidebarOpen} onNavigate={closeMobileNav} />
            ))}
            <NavLink {...WALLBOARD_LINK} external collapsed={!sidebarOpen} onNavigate={closeMobileNav} />
          </CollapsibleNavSection>
        )}

        {isAdmin && (
          <CollapsibleNavSection
            id="admin"
            title="Admin"
            icon={Shield}
            sidebarCollapsed={!sidebarOpen}
            expanded={adminExpanded}
            onToggle={() => setAdminExpanded((prev) => !prev)}
          >
            {ADMIN_LINKS.map((item) => (
              <NavLink key={item.href} {...item} collapsed={!sidebarOpen} onNavigate={closeMobileNav} />
            ))}
          </CollapsibleNavSection>
        )}
      </nav>

      <div className="space-y-1 border-t border-white/10 p-3">
        <NavLink href="/dashboard/help" label="Help" icon={BookOpen} collapsed={!sidebarOpen} onNavigate={closeMobileNav} />
        <NavLink href="/dashboard/settings" label="Settings" icon={Settings} collapsed={!sidebarOpen} onNavigate={closeMobileNav} />
        <div className="flex items-center gap-3 rounded-xl bg-white/5 px-3 py-2.5">
          <div
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-accent text-xs font-semibold text-white"
            aria-hidden
          >
            {(user?.full_name ?? user?.email ?? "?").slice(0, 2).toUpperCase()}
          </div>
          {sidebarOpen && (
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-white">{user?.full_name ?? user?.email}</p>
              <button
                type="button"
                onClick={() => void logout()}
                className="mt-0.5 inline-flex items-center gap-1 text-xs text-slate-400 transition hover:text-white"
                aria-label="Log out"
              >
                <LogOut className="h-3 w-3" />
                Sign out
              </button>
            </div>
          )}
        </div>
      </div>
    </aside>
    </>
  );
}
