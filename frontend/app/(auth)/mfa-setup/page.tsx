"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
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

  if (setupError) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4 dark:bg-slate-950">
        <p className="text-critical">{setupError}</p>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4 dark:bg-slate-950">
      <div className="w-full max-w-md rounded-xl border bg-white p-8 shadow-lg dark:bg-slate-900">
        <h1 className="text-xl font-bold">Set Up Two-Factor Authentication</h1>
        <p className="mt-2 text-sm text-slate-500">
          Scan this QR code with Google Authenticator or Microsoft Authenticator. Then enter the 6-digit code below.
        </p>

        {qrUri && (
          <div className="mt-6 flex flex-col items-center gap-3">
            <img
              src={`https://api.qrserver.com/v1/create-qr-code/?size=200x200&data=${encodeURIComponent(qrUri)}`}
              alt="MFA QR code"
              width={200}
              height={200}
              className="rounded border"
            />
            {secret && (
              <p className="break-all text-center font-mono text-xs text-slate-600 dark:text-slate-400">
                Manual entry: {secret}
              </p>
            )}
          </div>
        )}

        <form onSubmit={onVerify} className="mt-6 space-y-4">
          <div>
            <label htmlFor="mfa-code" className="text-sm font-medium">
              6-digit code
            </label>
            <input
              id="mfa-code"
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
            disabled={loading || code.length !== 6}
            className="w-full rounded-md bg-brand-600 py-2 text-white hover:bg-brand-700 disabled:opacity-60"
          >
            {loading ? "Verifying…" : "Verify"}
          </button>
        </form>
      </div>
    </div>
  );
}
