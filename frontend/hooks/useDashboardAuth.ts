"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { getAccessTokenFromCookie } from "@/lib/authCookies";
import { isTokenValid } from "@/lib/dashboardUtils";
import { useAuthStore } from "@/stores/authStore";
import { useTenantStore } from "@/stores/tenantStore";
import { apiClient } from "@/services/apiClient";

export function useDashboardAuth(loginPath: string) {
  const router = useRouter();
  const setTenant = useTenantStore((s) => s.setTenant);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const token = getAccessTokenFromCookie();
    if (!isTokenValid(token)) {
      router.replace(`/login?next=${encodeURIComponent(loginPath)}`);
      return;
    }

    if (token && useAuthStore.getState().accessToken !== token) {
      useAuthStore.setState({ accessToken: token });
    }

    void (async () => {
      try {
        const { data } = await apiClient.get("/auth/me");
        if (data.tenant?.name || data.user?.tenant_id) {
          setTenant({
            tenant_id: data.user.tenant_id,
            name: data.tenant?.name ?? "Contact Centre",
            timezone: data.tenant?.timezone ?? "UTC",
          });
        }
        if (data.user) {
          useAuthStore.setState({ user: data.user });
        }
        setReady(true);
      } catch {
        router.replace(`/login?next=${encodeURIComponent(loginPath)}`);
      }
    })();
  }, [router, setTenant, loginPath]);

  return ready;
}
