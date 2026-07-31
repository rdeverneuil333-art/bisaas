"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Sidebar } from "@/components/layout/Sidebar";
import { TopBar } from "@/components/layout/TopBar";
import { DashboardLayoutSkeleton } from "@/components/layout/DashboardLayoutSkeleton";
import { OnboardingScreen } from "@/components/onboarding/OnboardingScreen";
import { useAuthReady } from "@/hooks/useAuthReady";
import { useAuthStore } from "@/stores/authStore";
import { useTenantStore } from "@/stores/tenantStore";
import { useUiStore } from "@/stores/uiStore";
import { apiClient } from "@/services/apiClient";
import { cn } from "@/lib/utils";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const authReady = useAuthReady();
  const accessToken = useAuthStore((s) => s.accessToken);
  const sidebarOpen = useUiStore((s) => s.sidebarOpen);
  const setSidebarOpen = useUiStore((s) => s.setSidebarOpen);
  const { tenant, connectors, setTenant, setConnectors, setAgents, setQueues, hasActiveConnectors } = useTenantStore();
  const [connectorsLoaded, setConnectorsLoaded] = useState(false);

  useEffect(() => {
    document.documentElement.style.overflow = "hidden";
    document.body.style.overflow = "hidden";
    return () => {
      document.documentElement.style.overflow = "";
      document.body.style.overflow = "";
    };
  }, []);

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 1023px)");
    const syncSidebar = () => {
      if (mq.matches) setSidebarOpen(false);
    };
    syncSidebar();
    mq.addEventListener("change", syncSidebar);
    return () => mq.removeEventListener("change", syncSidebar);
  }, [setSidebarOpen]);

  useEffect(() => {
    if (!authReady) return;
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    void (async () => {
      try {
        const me = await apiClient.get("/auth/me");
        if (me.data.user) {
          setTenant({
            tenant_id: me.data.user.tenant_id,
            name: me.data.tenant?.name ?? "Contact Centre",
            timezone: me.data.tenant?.timezone ?? "UTC",
          });
        }
        const conn = await apiClient.get("/connectors");
        setConnectors(conn.data.items ?? []);
        const [agentsRes, queuesRes] = await Promise.all([
          apiClient.get("/agents"),
          apiClient.get("/queues"),
        ]);
        setAgents(
          (agentsRes.data.items ?? []).map(
            (a: { agent_id: string; name?: string; team_name?: string }) => ({
              agent_id: a.agent_id,
              name: a.name,
              team_name: a.team_name,
            })
          )
        );
        setQueues(
          (queuesRes.data.items ?? []).map(
            (q: {
              queue_id: string;
              name?: string;
              channel: string;
              sla_target_seconds?: number;
              sla_target_percent?: number;
              short_abandon_seconds?: number;
            }) => ({
              queue_id: q.queue_id,
              name: q.name,
              channel: q.channel,
              sla_target_seconds: q.sla_target_seconds,
              sla_target_percent: q.sla_target_percent,
              short_abandon_seconds: q.short_abandon_seconds,
            })
          )
        );
      } catch {
        setConnectors([]);
        setAgents([]);
        setQueues([]);
      } finally {
        setConnectorsLoaded(true);
      }
    })();
  }, [authReady, accessToken, router, setTenant, setConnectors, setAgents, setQueues]);

  if (!authReady || !accessToken) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-mesh-light dark:bg-mesh-dark">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-brand-600 border-t-transparent" />
      </div>
    );
  }

  const showOnboarding = connectorsLoaded && (connectors.length === 0 || !hasActiveConnectors());

  return (
    <div className="h-screen overflow-hidden bg-slate-100 dark:bg-brand-950">
      <Sidebar />
      <div
        className={cn(
          "relative z-0 flex h-screen min-h-0 min-w-0 flex-col overflow-hidden transition-[padding] duration-300",
          "pl-0",
          sidebarOpen ? "lg:pl-64" : "lg:pl-[72px]"
        )}
      >
        <TopBar />
        <main className="page-shell min-h-0 flex-1 overflow-y-auto overscroll-y-contain px-5 py-6 md:px-8 md:py-8">
          <div className="animate-slide-up mx-auto max-w-[1600px]">
            {showOnboarding ? (
              <OnboardingScreen tenantName={tenant?.name ?? "CCPulse"} />
            ) : (
              <Suspense fallback={<DashboardLayoutSkeleton />}>
                {children}
              </Suspense>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
