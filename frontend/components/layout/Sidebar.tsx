"use client";

import Link from "next/link";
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
  Bot,
  Monitor,
  Settings,
  ChevronLeft,
  Plug,
  Building2,
  UserCog,
  Activity,
  LogOut,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/authStore";
import { useTenantStore } from "@/stores/tenantStore";
import { useUiStore } from "@/stores/uiStore";

const NAV = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/dashboard/realtime", label: "Live Operations", icon: Radio },
  { href: "/dashboard/agents", label: "Agents", icon: Users },
  { href: "/dashboard/queues", label: "Queues", icon: ListOrdered },
  { href: "/dashboard/outbound", label: "Outbound", icon: PhoneOutgoing },
  { href: "/dashboard/dispositions", label: "Dispositions", icon: Tag },
  { href: "/dashboard/customer-experience", label: "Customer Experience", icon: Heart },
  { href: "/dashboard/reports", label: "Reports", icon: FileText },
  { href: "/dashboard/ai-query", label: "AI Assistant", icon: Bot },
];

const ADMIN_LINKS = [
  { href: "/admin/connectors", label: "Connectors", icon: Plug },
  { href: "/admin/dispositions", label: "Disposition Codes", icon: Tag },
  { href: "/admin/users", label: "Users", icon: UserCog },
  { href: "/admin/business-units", label: "Business Units", icon: Building2 },
  { href: "/admin/simulation", label: "Simulation", icon: Activity },
];

function NavLink({
  href,
  label,
  icon: Icon,
  collapsed,
  external,
}: {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  collapsed: boolean;
  external?: boolean;
}) {
  const pathname = usePathname();
  const active = pathname === href || (href !== "/dashboard" && pathname.startsWith(href));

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
      <Link href={href} target="_blank" rel="noopener noreferrer" className={className} aria-label={label}>
        {content}
      </Link>
    );
  }

  return (
    <Link href={href} className={className} aria-current={active ? "page" : undefined} aria-label={label}>
      {content}
    </Link>
  );
}

export function Sidebar() {
  const user = useAuthStore((s) => s.user);
  const tenant = useTenantStore((s) => s.tenant);
  const sidebarOpen = useUiStore((s) => s.sidebarOpen);
  const toggleSidebar = useUiStore((s) => s.toggleSidebar);
  const logout = useAuthStore((s) => s.logout);
  const isAdmin = user?.role === "admin";

  return (
    <aside
      className={cn(
        "flex h-screen flex-col bg-sidebar-gradient text-slate-200 shadow-nav transition-all duration-300",
        sidebarOpen ? "w-64" : "w-[72px]"
      )}
      aria-label="Main navigation"
    >
      <div className="flex items-center justify-between border-b border-white/10 px-4 py-4">
        {sidebarOpen ? (
          <div className="min-w-0">
            <p className="font-display text-sm font-semibold tracking-tight text-white">CCaaS Analytics</p>
            <p className="truncate text-xs text-slate-400">{tenant?.name ?? "Your Centre"}</p>
          </div>
        ) : (
          <div className="mx-auto flex h-9 w-9 items-center justify-center rounded-xl bg-white/10 font-display text-xs font-bold text-white">
            CC
          </div>
        )}
        <button
          type="button"
          onClick={toggleSidebar}
          className="rounded-lg p-1.5 text-slate-400 transition hover:bg-white/10 hover:text-white"
          aria-label={sidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
        >
          <ChevronLeft className={cn("h-4 w-4 transition-transform duration-300", !sidebarOpen && "rotate-180")} />
        </button>
      </div>

      <nav className="scrollbar-thin flex-1 space-y-1 overflow-y-auto p-3">
        {user?.role === "agent" && (
          <NavLink href="/dashboard/my-performance" label="My Performance" icon={User} collapsed={!sidebarOpen} />
        )}
        {NAV.map((item) => (
          <NavLink key={item.href} {...item} collapsed={!sidebarOpen} />
        ))}
        <NavLink href="/wallboard" label="Wallboard" icon={Monitor} collapsed={!sidebarOpen} external />

        {isAdmin && (
          <div className="mt-4 border-t border-white/10 pt-4">
            {sidebarOpen && (
              <p className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-widest text-slate-500">Admin</p>
            )}
            {ADMIN_LINKS.map((item) => (
              <NavLink key={item.href} {...item} collapsed={!sidebarOpen} />
            ))}
          </div>
        )}
      </nav>

      <div className="space-y-1 border-t border-white/10 p-3">
        <NavLink
          href="/dashboard/settings"
          label="Settings"
          icon={Settings}
          collapsed={!sidebarOpen}
        />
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
  );
}
