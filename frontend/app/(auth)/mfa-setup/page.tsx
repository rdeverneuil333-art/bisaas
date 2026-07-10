"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { QrCode, ShieldCheck } from "lucide-react";
import { AuthError, AuthLoading, AuthShell } from "@/components/auth/AuthShell";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { apiClient } from "@/services/apiClient";
import { useAuthStore } from "@/stores/authStore";

export default function MfaSetupPage() {
  const router = useRouter();
  const accessToken = useAuthStore((s) => s.accessToken);
  const [secret, setSecret] = useState<string | null>(null);
  const [qrUri, setQrUri] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [setupError, setSetupError] = useState<string | null>(null);
  const [initializing, setInitializing] = useState(true);

  useEffect(() => {
    if (!accessToken) {
      router.replace("/login?next=/mfa-setup");
      return;
    }
    void (async () => {
      try {
        const { data } = await apiClient.post("/auth/mfa/setup");
        setSecret(data.secret);
        setQrUri(data.qr_uri);
      } catch {
        setSetupError("Could not start MFA setup. Please try again.");
      } finally {
        setInitializing(false);
      }
    })();
  }, [accessToken, router]);

  const onVerify = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await apiClient.post("/auth/mfa/verify", { code });
      router.push("/dashboard");
    } catch {
      setError("Invalid code. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  if (!accessToken || initializing) {
    return <AuthLoading />;
  }

  if (setupError) {
    return (
      <AuthShell
        title="Setup unavailable"
        subtitle="We couldn't start MFA enrollment"
        backHref="/dashboard"
        backLabel="Return to dashboard"
        heroIcon={<ShieldCheck className="h-6 w-6 text-white" />}
      >
        <AuthError message={setupError} />
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title="Set up two-factor authentication"
      subtitle="Scan the QR code with Google Authenticator or Microsoft Authenticator"
      backHref="/dashboard"
      backLabel="Skip for now"
      heroTitle="Protect your workspace."
      heroDescription="Enable authenticator-based MFA to secure access to live operations and sensitive reports."
      heroBadge="Required for admin accounts in production"
      heroIcon={<QrCode className="h-6 w-6 text-white" />}
    >
      {qrUri ? (
        <div className="mb-6 flex flex-col items-center gap-4 rounded-2xl border border-slate-200/80 bg-slate-50/80 p-5 dark:border-slate-600 dark:bg-brand-900/40">
          <img
            src={`https://api.qrserver.com/v1/create-qr-code/?size=200x200&data=${encodeURIComponent(qrUri)}`}
            alt="MFA QR code"
            width={200}
            height={200}
            className="rounded-xl border border-white shadow-soft"
          />
          {secret && (
            <div className="w-full rounded-xl bg-white px-3 py-2 text-center dark:bg-brand-950/60">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">Manual entry key</p>
              <p className="mt-1 break-all font-mono text-xs text-slate-700 dark:text-slate-300">{secret}</p>
            </div>
          )}
        </div>
      ) : (
        <div className="mb-6 flex flex-col items-center gap-3">
          <Skeleton className="h-[200px] w-[200px] rounded-xl" />
          <Skeleton className="h-4 w-48" />
        </div>
      )}

      <form onSubmit={onVerify} className="space-y-4">
        <div>
          <label htmlFor="mfa-code" className="text-sm font-medium text-slate-700 dark:text-slate-300">
            Enter code to confirm
          </label>
          <input
            id="mfa-code"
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
        <Button type="submit" disabled={loading || code.length !== 6} className="w-full">
          {loading ? "Verifying…" : "Enable MFA"}
        </Button>
      </form>
    </AuthShell>
  );
}
