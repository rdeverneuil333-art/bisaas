"use client";

import { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Settings } from "lucide-react";
import { Sidebar } from "@/components/layout/Sidebar";
import { TopBar } from "@/components/layout/TopBar";
import { useAuthStore } from "@/stores/authStore";
import { useTenantStore } from "@/stores/tenantStore";
import { apiClient } from "@/services/apiClient";
import { cn } from "@/lib/utils";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const accessToken = useAuthStore((s) => s.accessToken);
  const role = useAuthStore((s) => s.user?.role);
  const setTenant = useTenantStore((s) => s.setTenant);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login");
      return;
    }
    if (role && role !== "admin") {
      router.replace("/dashboard");
    }
  }, [accessToken, role, router]);

  useEffect(() => {
    if (!accessToken) return;
    void apiClient.get("/auth/me").then(({ data }) => {
      if (data.user) {
        setTenant({
          tenant_id: data.user.tenant_id,
          name: data.tenant?.name ?? "Contact Centre",
          timezone: data.tenant?.timezone ?? "UTC",
        });
      }
    });
  }, [accessToken, setTenant]);

  if (!accessToken) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <p>Loading…</p>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <div className="border-b px-4 py-2 md:px-6">
          <Link
            href="/admin/settings"
            className={cn(
              "inline-flex items-center gap-2 text-sm focus-visible:ring-2 focus-visible:ring-brand-500",
              pathname === "/admin/settings" ? "font-semibold text-brand-600" : "text-slate-600 hover:text-brand-600"
            )}
          >
            <Settings className="h-4 w-4" aria-hidden />
            Platform Settings
          </Link>
        </div>
        <main className="flex-1 overflow-auto p-4 md:p-6">{children}</main>
      </div>
    </div>
  );
}
