"use client";

import { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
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
    <div className="flex min-h-screen items-center justify-center">
      <p className="text-slate-600">Completing sign-in…</p>
    </div>
  );
}

export default function OAuthCallbackPage() {
  return (
    <Suspense fallback={<p className="p-8 text-center">Loading…</p>}>
      <OAuthCallbackInner />
    </Suspense>
  );
}
