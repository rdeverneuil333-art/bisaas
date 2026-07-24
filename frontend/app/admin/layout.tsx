"use client";

import { Suspense, useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { Settings } from "lucide-react";
import { Sidebar } from "@/components/layout/Sidebar";
import { TopBar } from "@/components/layout/TopBar";
import { useAuthReady } from "@/hooks/useAuthReady";
import { useAuthStore } from "@/stores/authStore";
import { useTenantStore } from "@/stores/tenantStore";
import { useUiStore } from "@/stores/uiStore";
import { apiClient } from "@/services/apiClient";
import { cn } from "@/lib/utils";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const authReady = useAuthReady();
  const accessToken = useAuthStore((s) => s.accessToken);
  const role = useAuthStore((s) => s.user?.role);
  const sidebarOpen = useUiStore((s) => s.sidebarOpen);
  const setTenant = useTenantStore((s) => s.setTenant);

  useEffect(() => {
    document.documentElement.style.overflow = "hidden";
    document.body.style.overflow = "hidden";
    return () => {
      document.documentElement.style.overflow = "";
      document.body.style.overflow = "";
    };
  }, []);

  useEffect(() => {
    if (!authReady) return;
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    if (role && role !== "admin") {
      router.replace("/dashboard");
    }
  }, [authReady, accessToken, role, router]);

  useEffect(() => {
    if (!authReady || !accessToken) return;
    void apiClient.get("/auth/me").then(({ data }) => {
      if (data.user) {
        setTenant({
          tenant_id: data.user.tenant_id,
          name: data.tenant?.name ?? "Contact Centre",
          timezone: data.tenant?.timezone ?? "UTC",
        });
      }
    });
  }, [authReady, accessToken, setTenant]);

  if (!authReady || !accessToken) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-mesh-light dark:bg-mesh-dark">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-brand-600 border-t-transparent" />
      </div>
    );
  }

  return (
    <div className="h-screen overflow-hidden bg-slate-100 dark:bg-brand-950">
      <Sidebar />
      <div
        className={cn(
          "relative z-0 flex h-screen min-h-0 min-w-0 flex-col overflow-hidden transition-[padding] duration-300",
          sidebarOpen ? "pl-64" : "pl-[72px]"
        )}
      >
        <TopBar />
        <div className="shrink-0 border-b border-slate-200/80 bg-white/60 px-5 py-2 backdrop-blur dark:border-slate-700/60 dark:bg-brand-950/60 md:px-8">
          <a
            href="/admin/settings"
            className={cn(
              "inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm transition",
              pathname === "/admin/settings"
                ? "bg-brand-50 font-semibold text-brand-700 dark:bg-brand-800/60 dark:text-white"
                : "text-slate-600 hover:bg-slate-100 hover:text-brand-600 dark:text-slate-400 dark:hover:bg-brand-900/60"
            )}
          >
            <Settings className="h-4 w-4" aria-hidden />
            Platform Settings
          </a>
        </div>
        <main className="page-shell min-h-0 flex-1 overflow-y-auto overscroll-y-contain px-5 py-6 md:px-8 md:py-8">
          <div className="animate-slide-up mx-auto max-w-[1600px]">
            <Suspense
              fallback={
                <div className="flex min-h-[240px] items-center justify-center">
                  <div className="h-8 w-8 animate-spin rounded-full border-2 border-brand-600 border-t-transparent" />
                </div>
              }
            >
              {children}
            </Suspense>
          </div>
        </main>
      </div>
    </div>
  );
}
