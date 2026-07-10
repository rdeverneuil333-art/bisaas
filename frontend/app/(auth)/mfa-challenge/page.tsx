"use client";

import { FormEvent, useEffect, useState, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ShieldCheck } from "lucide-react";
import { AuthError, AuthLoading, AuthShell } from "@/components/auth/AuthShell";
import { Button } from "@/components/ui/Button";
import { apiClient } from "@/services/apiClient";
import { useAuthStore } from "@/stores/authStore";

function MfaChallengeContent() {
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
    <AuthShell
      title="Two-factor authentication"
      subtitle="Enter the 6-digit code from your authenticator app"
      backHref="/login"
      backLabel="Back to sign in"
      heroTitle="Verify it's really you."
      heroDescription="Multi-factor authentication adds an extra layer of protection to your contact centre data."
      heroBadge="TOTP codes refresh every 30 seconds"
      heroIcon={<ShieldCheck className="h-6 w-6 text-white" />}
    >
      <form onSubmit={onVerify} className="space-y-4">
        <div>
          <label htmlFor="mfa-challenge-code" className="text-sm font-medium text-slate-700 dark:text-slate-300">
            6-digit code
          </label>
          <input
            id="mfa-challenge-code"
            inputMode="numeric"
            pattern="[0-9]{6}"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
            className="input-field mt-1.5 text-center font-mono text-2xl tracking-[0.4em]"
            placeholder="000000"
            required
            autoComplete="one-time-code"
          />
        </div>
        {error && <AuthError message={error} />}
        <Button type="submit" disabled={loading || code.length !== 6 || !preAuthToken} className="w-full">
          {loading ? "Verifying…" : "Verify and continue"}
        </Button>
      </form>
    </AuthShell>
  );
}

export default function MfaChallengePage() {
  return (
    <Suspense fallback={<AuthLoading />}>
      <MfaChallengeContent />
    </Suspense>
  );
}
