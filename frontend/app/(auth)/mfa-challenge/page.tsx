"use client";

import { FormEvent, Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { apiClient } from "@/services/apiClient";
import { useAuthStore } from "@/stores/authStore";

function MfaChallengeForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const setTokens = useAuthStore((s) => s.setTokens);
  const [preAuthToken, setPreAuthToken] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const token = searchParams.get("pre_auth_token");
    if (token) setPreAuthToken(token);
    else router.replace("/login");
  }, [searchParams, router]);

  const onVerify = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const { data } = await apiClient.post("/auth/mfa/challenge", {
        pre_auth_token: preAuthToken,
        code,
      });
      setTokens(data.access_token, data.refresh_token, data.user);
      const me = await apiClient.get("/auth/me");
      if (me.data.mfa_setup_required) {
        router.push("/mfa-setup");
      } else {
        router.push("/dashboard");
      }
    } catch {
      setError("Invalid code. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4 dark:bg-slate-950">
      <div className="w-full max-w-md rounded-xl border bg-white p-8 shadow-lg dark:bg-slate-900">
        <h1 className="text-xl font-bold">Two-Factor Authentication</h1>
        <p className="mt-2 text-sm text-slate-500">Enter the 6-digit code from your authenticator app.</p>

        <form onSubmit={onVerify} className="mt-6 space-y-4">
          <div>
            <label htmlFor="mfa-challenge-code" className="text-sm font-medium">
              6-digit code
            </label>
            <input
              id="mfa-challenge-code"
              inputMode="numeric"
              pattern="[0-9]{6}"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
              className="mt-1 w-full rounded-md border px-3 py-2 tracking-widest dark:bg-slate-800"
              required
              aria-label="Authenticator code"
            />
          </div>
          {error && (
            <p className="text-sm text-critical" role="alert">
              {error}
            </p>
          )}
          <button
            type="submit"
            disabled={loading || code.length !== 6 || !preAuthToken}
            className="w-full rounded-md bg-brand-600 py-2 text-white hover:bg-brand-700 disabled:opacity-60"
          >
            {loading ? "Verifying…" : "Verify"}
          </button>
        </form>
      </div>
    </div>
  );
}

// useSearchParams() requires a Suspense boundary for static prerendering.
export default function MfaChallengePage() {
  return (
    <Suspense fallback={null}>
      <MfaChallengeForm />
    </Suspense>
  );
}
