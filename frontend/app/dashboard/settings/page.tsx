"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { useUiStore } from "@/stores/uiStore";
import { Card } from "@/components/ui/Card";
import { apiClient } from "@/services/apiClient";

type MeResponse = {
  user: {
    mfa_enabled: boolean;
    mfa_verified_at: string | null;
  };
};

export default function SettingsPage() {
  const router = useRouter();
  const setPageTitle = useUiStore((s) => s.setPageTitle);
  const [disableOpen, setDisableOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const { data, refetch } = useQuery({
    queryKey: ["auth-me-settings"],
    queryFn: async () => {
      const { data: res } = await apiClient.get<MeResponse>("/auth/me");
      return res;
    },
  });

  const { data: appVersion } = useQuery({
    queryKey: ["app-version"],
    queryFn: async () => {
      const { data: res } = await apiClient.get<{ version: string; name: string }>("/version");
      return res;
    },
  });

  useEffect(() => setPageTitle("Account Settings"), [setPageTitle]);

  const mfaEnabled = data?.user.mfa_enabled ?? false;
  const verifiedAt = data?.user.mfa_verified_at
    ? new Date(data.user.mfa_verified_at).toLocaleString()
    : null;

  const disableMfa = async () => {
    setSubmitting(true);
    try {
      await apiClient.post("/auth/mfa/disable", { password, code });
      toast.success("MFA disabled");
      setDisableOpen(false);
      setPassword("");
      setCode("");
      void refetch();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not disable MFA.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Account Settings</h1>
      </div>

      <Card>
        <h2 className="text-lg font-semibold">Two-Factor Authentication</h2>
        {!mfaEnabled ? (
          <div className="mt-4 space-y-4">
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Two-factor authentication is not enabled on your account.
            </p>
            <button
              type="button"
              onClick={() => router.push("/mfa-setup")}
              className="rounded-lg bg-brand-600 px-4 py-2 text-sm text-white hover:bg-brand-700"
            >
              Enable Two-Factor Authentication
            </button>
          </div>
        ) : (
          <div className="mt-4 space-y-4">
            <p className="text-sm text-slate-600 dark:text-slate-400">Two-factor authentication is enabled.</p>
            {verifiedAt && (
              <p className="text-sm text-slate-500">Verified on {verifiedAt}</p>
            )}
            <button
              type="button"
              onClick={() => setDisableOpen(true)}
              className="rounded-lg bg-critical px-4 py-2 text-sm text-white hover:opacity-90"
            >
              Disable Two-Factor Authentication
            </button>
          </div>
        )}
      </Card>

      <Card>
        <h2 className="text-lg font-semibold">Application</h2>
        <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
          {appVersion?.name ?? "CCPulse"} version{" "}
          <span className="font-medium text-slate-900 dark:text-white">{appVersion?.version ?? "…"}</span>
        </p>
      </Card>

      {disableOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-xl bg-white p-6 dark:bg-slate-900" role="dialog">
            <h3 className="text-lg font-semibold">Disable Two-Factor Authentication</h3>
            <p className="mt-1 text-sm text-slate-500">Enter your password and current authenticator code.</p>
            <div className="mt-4 space-y-3">
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Password"
                className="w-full rounded border px-3 py-2 dark:bg-slate-800"
                aria-label="Password"
              />
              <input
                inputMode="numeric"
                maxLength={6}
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                placeholder="6-digit code"
                className="w-full rounded border px-3 py-2 tracking-widest dark:bg-slate-800"
                aria-label="Authenticator code"
              />
            </div>
            <div className="mt-6 flex justify-end gap-2">
              <button type="button" onClick={() => setDisableOpen(false)} className="rounded border px-4 py-2 text-sm">
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void disableMfa()}
                disabled={submitting || !password || code.length !== 6}
                className="rounded bg-critical px-4 py-2 text-sm text-white disabled:opacity-60"
              >
                Confirm
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
