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
];

export function Sidebar() {
  const pathname = usePathname();
  const user = useAuthStore((s) => s.user);
  const tenant = useTenantStore((s) => s.tenant);
  const sidebarOpen = useUiStore((s) => s.sidebarOpen);
  const toggleSidebar = useUiStore((s) => s.toggleSidebar);
  const logout = useAuthStore((s) => s.logout);
  const isAdmin = user?.role === "admin";

  return (
    <aside
      className={cn(
        "flex h-screen flex-col border-r bg-white transition-all dark:bg-slate-900",
        sidebarOpen ? "w-56" : "w-16"
      )}
      aria-label="Main navigation"
    >
      <div className="flex items-center justify-between border-b p-3">
        {sidebarOpen && (
          <div>
            <p className="text-xs font-semibold uppercase text-brand-600">CCaaS Analytics</p>
            <p className="truncate text-sm font-medium">{tenant?.name ?? "Your Centre"}</p>
          </div>
        )}
        <button
          type="button"
          onClick={toggleSidebar}
          className="rounded p-1 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-brand-500 dark:hover:bg-slate-800"
          aria-label={sidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
        >
          <ChevronLeft className={cn("h-5 w-5 transition", !sidebarOpen && "rotate-180")} />
        </button>
      </div>
      <nav className="flex-1 space-y-1 p-2">
        {user?.role === "agent" && (
          <Link
            href="/dashboard/my-performance"
            className={cn(
              "flex items-center gap-2 rounded-md px-2 py-2 text-sm focus-visible:ring-2 focus-visible:ring-brand-500",
              pathname === "/dashboard/my-performance"
                ? "bg-brand-50 text-brand-700 dark:bg-brand-900/30"
                : "text-slate-600 hover:bg-slate-50 dark:text-slate-300"
            )}
            aria-current={pathname === "/dashboard/my-performance" ? "page" : undefined}
            aria-label="My Performance"
          >
            <User className="h-5 w-5 shrink-0" aria-hidden />
            {sidebarOpen && <span>My Performance</span>}
          </Link>
        )}
        {NAV.map(({ href, label, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            className={cn(
              "flex items-center gap-2 rounded-md px-2 py-2 text-sm focus-visible:ring-2 focus-visible:ring-brand-500",
              pathname === href
                ? "bg-brand-50 text-brand-700 dark:bg-brand-900/30"
                : "text-slate-600 hover:bg-slate-50 dark:text-slate-300"
            )}
            aria-current={pathname === href ? "page" : undefined}
            aria-label={label}
          >
            <Icon className="h-5 w-5 shrink-0" aria-hidden />
            {sidebarOpen && <span>{label}</span>}
          </Link>
        ))}
        <Link
          href="/wallboard"
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center gap-2 rounded-md px-2 py-2 text-sm text-slate-600 hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-brand-500 dark:text-slate-300"
          aria-label="Wallboard"
        >
          <Monitor className="h-5 w-5 shrink-0" aria-hidden />
          {sidebarOpen && <span>Wallboard</span>}
        </Link>
        {isAdmin && (
          <div className="mt-4 border-t pt-2">
            {sidebarOpen && (
              <p className="mb-1 px-2 text-xs font-semibold uppercase text-slate-400">Admin</p>
            )}
            {ADMIN_LINKS.map(({ href, label, icon: Icon }) => (
              <Link
                key={href}
                href={href}
                className={cn(
                  "flex items-center gap-2 rounded-md px-2 py-2 text-sm focus-visible:ring-2 focus-visible:ring-brand-500",
                  pathname === href
                    ? "bg-brand-50 text-brand-700 dark:bg-brand-900/30"
                    : "text-slate-600 hover:bg-slate-50 dark:text-slate-300"
                )}
                aria-label={label}
              >
                <Icon className="h-5 w-5 shrink-0" aria-hidden />
                {sidebarOpen && <span>{label}</span>}
              </Link>
            ))}
          </div>
        )}
      </nav>
      <div className="px-2 pb-2">
        <Link
          href="/dashboard/settings"
          className={cn(
            "flex items-center gap-2 rounded-md px-2 py-2 text-sm focus-visible:ring-2 focus-visible:ring-brand-500",
            pathname === "/dashboard/settings"
              ? "bg-brand-50 text-brand-700 dark:bg-brand-900/30"
              : "text-slate-600 hover:bg-slate-50 dark:text-slate-300"
          )}
          aria-label="Settings"
        >
          <Settings className="h-5 w-5 shrink-0" aria-hidden />
          {sidebarOpen && <span>Settings</span>}
        </Link>
      </div>
      <div className="border-t p-3">
        <div className="flex items-center gap-2">
          <div
            className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-600 text-xs text-white"
            aria-hidden
          >
            {(user?.full_name ?? user?.email ?? "?").slice(0, 2).toUpperCase()}
          </div>
          {sidebarOpen && (
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{user?.full_name ?? user?.email}</p>
              <button
                type="button"
                onClick={() => void logout()}
                className="text-xs text-slate-500 hover:text-critical focus-visible:ring-2 focus-visible:ring-brand-500"
                aria-label="Log out"
              >
                Log out
              </button>
            </div>
          )}
        </div>
      </div>
    </aside>
  );
}
