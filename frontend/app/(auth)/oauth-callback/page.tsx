"use client";

import { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { AuthLoading } from "@/components/auth/AuthShell";
import { useAuthStore } from "@/stores/authStore";

function OAuthCallbackInner() {
  const router = useRouter();
  const params = useSearchParams();
  const setTokens = useAuthStore((s) => s.setTokens);

  useEffect(() => {
    const access = params.get("access_token");
    const refresh = params.get("refresh_token");
    const userRaw = params.get("user");
    if (access && refresh && userRaw) {
      try {
        const user = JSON.parse(decodeURIComponent(userRaw));
        setTokens(access, refresh, user);
        router.replace("/dashboard");
        return;
      } catch {
        /* fall through */
      }
    }
    router.replace("/login?error=oauth");
  }, [params, router, setTokens]);

  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-mesh-light dark:bg-brand-950">
      <div className="h-10 w-10 animate-spin rounded-full border-2 border-brand-600 border-t-transparent" />
      <p className="text-sm text-slate-600 dark:text-slate-400">Completing sign-in…</p>
    </div>
  );
}

export default function OAuthCallbackPage() {
  return (
    <Suspense fallback={<AuthLoading />}>
      <OAuthCallbackInner />
    </Suspense>
  );
}
